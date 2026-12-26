"""Durable state in one SQLite file: inbox, action ledger, scoped memory, approvals, checkpoints, kill switch.

Every write commits before the caller continues, so a crash leaves either "never started" or a
recorded intent that recover() can finish with the same idempotency key.
"""
import hashlib, json, sqlite3, threading, time

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(session TEXT, event_id TEXT, body TEXT, state TEXT, result TEXT, at REAL,
  PRIMARY KEY(session, event_id));
CREATE TABLE IF NOT EXISTS actions(key TEXT PRIMARY KEY, session TEXT, agent TEXT, tool TEXT, args TEXT, subject TEXT,
  tier TEXT, state TEXT, result TEXT, at REAL);
CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, session TEXT, scope TEXT, subject TEXT, field TEXT, value TEXT,
  source TEXT, at TEXT, replaced_by INTEGER, forgotten INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS approvals(session TEXT, fingerprint TEXT, ref TEXT, state TEXT, detail TEXT,
  PRIMARY KEY(session, fingerprint));
CREATE TABLE IF NOT EXISTS checkpoints(session TEXT, thread TEXT, step INTEGER, state TEXT, PRIMARY KEY(session, thread));
CREATE TABLE IF NOT EXISTS sessions(session TEXT PRIMARY KEY, body TEXT, stopped INTEGER DEFAULT 0);
"""
SCOPES = ("prospect", "work", "business")


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:32]


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a).fetchall()]

    # sessions and the kill switch (survives a restart; only resume() clears it)
    def open_session(self, session, body):
        self.q("INSERT OR IGNORE INTO sessions(session, body) VALUES(?,?)", session, json.dumps(body))

    def stop(self, session):
        self.q("INSERT INTO sessions(session, body, stopped) VALUES(?,'{}',1) "
               "ON CONFLICT(session) DO UPDATE SET stopped=1", session)

    def resume(self, session):
        self.q("UPDATE sessions SET stopped=0 WHERE session=?", session)

    def stopped(self, session):
        r = self.q("SELECT stopped FROM sessions WHERE session=?", session)
        return bool(r and r[0]["stopped"])

    # inbox: an event is worked once however often it arrives
    def receive(self, session, event_id, body):
        with self.lock:
            cur = self.db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,'new',NULL,?)",
                                  (session, event_id, json.dumps(body), time.time()))
            return cur.rowcount == 1

    def finish_event(self, session, event_id, result):
        self.q("UPDATE events SET state='done', result=? WHERE session=? AND event_id=?",
               json.dumps(result, default=str), session, event_id)

    def open_events(self, session):
        return self.q("SELECT * FROM events WHERE session=? AND state!='done' ORDER BY at, rowid", session)

    # action ledger: intent first, then the call, then the outcome
    def intend(self, key, session, agent, tool, args, subject, tier):
        """True if this caller owns the action; False if it was already recorded."""
        with self.lock:
            cur = self.db.execute("INSERT OR IGNORE INTO actions VALUES(?,?,?,?,?,?,?,'intent',NULL,?)",
                                  (key, session, agent, tool, json.dumps(args), subject, tier, time.time()))
            return cur.rowcount == 1

    def settle(self, key, state, result):
        self.q("UPDATE actions SET state=?, result=? WHERE key=?", state, json.dumps(result, default=str), key)

    def action(self, key):
        r = self.q("SELECT * FROM actions WHERE key=?", key)
        return r[0] if r else None

    def in_flight(self, session):
        return self.q("SELECT * FROM actions WHERE session=? AND state='intent' ORDER BY at", session)

    # memory: one current entry per (scope, subject, field); older ones stay, marked replaced
    def remember(self, session, scope, subject, field, value, source, at):
        if scope not in SCOPES:
            raise ValueError(f"unknown scope {scope}")
        if not source or not at:
            raise ValueError("a memory entry needs its source and time")
        with self.lock:
            cur = self.db.execute("INSERT INTO memory(session,scope,subject,field,value,source,at) VALUES(?,?,?,?,?,?,?)",
                                  (session, scope, subject, field, json.dumps(value), source, at))
            self.db.execute("UPDATE memory SET replaced_by=? WHERE session=? AND scope=? AND subject=? AND field=? "
                            "AND replaced_by IS NULL AND id!=?", (cur.lastrowid, session, scope, subject, field, cur.lastrowid))
            return cur.lastrowid

    def recall(self, session, scope, subject=None):
        sql, a = "SELECT * FROM memory WHERE session=? AND scope=? AND replaced_by IS NULL AND forgotten=0", [session, scope]
        if subject is not None:
            sql, a = sql + " AND subject=?", a + [subject]
        return [{**r, "value": json.loads(r["value"])} for r in self.q(sql + " ORDER BY id", *a)]

    def value(self, session, scope, subject, field, default=None):
        return next((r["value"] for r in self.recall(session, scope, subject) if r["field"] == field), default)

    def forget(self, session, scope, subject):
        """Erase the content on request. An opt-out is kept: forgetting it would allow contact again."""
        self.q("UPDATE memory SET value='null', source='forgotten on request', forgotten=1 "
               "WHERE session=? AND scope=? AND subject=? AND field!='opted_out'", session, scope, subject)

    # approvals: tied to the exact content that was shown to the owner
    def ask(self, session, fingerprint, detail, ref=None):
        self.q("INSERT OR IGNORE INTO approvals VALUES(?,?,?,'waiting',?)", session, fingerprint, ref, json.dumps(detail))

    def set_ref(self, session, fingerprint, ref):
        self.q("UPDATE approvals SET ref=? WHERE session=? AND fingerprint=?", ref, session, fingerprint)

    def decide(self, session, ref, state):
        if state not in ("approved", "refused"):
            raise ValueError(state)
        self.q("UPDATE approvals SET state=? WHERE session=? AND ref=? AND state='waiting'", state, session, ref)

    def approval(self, session, fingerprint):
        r = self.q("SELECT * FROM approvals WHERE session=? AND fingerprint=?", session, fingerprint)
        return r[0] if r else None

    def withdraw_approvals(self, session):
        """The owner changed a price or rule: nothing approved or waiting under the old one may be used."""
        self.q("UPDATE approvals SET state='stale' WHERE session=? AND state IN ('waiting','approved') AND fingerprint NOT LIKE 'question:%'", session)

    # checkpoints
    def checkpoint(self, session, thread, step, state):
        self.q("INSERT INTO checkpoints VALUES(?,?,?,?) ON CONFLICT(session,thread) DO UPDATE SET step=excluded.step, state=excluded.state",
               session, thread, step, json.dumps(state, default=str))

    def load(self, session, thread):
        r = self.q("SELECT * FROM checkpoints WHERE session=? AND thread=?", session, thread)
        return (r[0]["step"], json.loads(r[0]["state"])) if r else (0, None)
