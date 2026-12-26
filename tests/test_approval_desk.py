"""Practice run 11: a model asked for approval in a channel that does not exist, and the request was lost."""
import pytest

from opagent.world import WorldError
from tests.test_operator import RealMarket, _start, build, go


class Picky(RealMarket):
    """Accepts one exact channel name, as Sim Hours does."""
    name = "#approvals-desk"

    async def call(self, tool, attempts=1, **args):
        if tool == "teamchat_request_approval" and args["channel"] != self.name:
            raise WorldError(tool, {"status": "error", "error": "channel_unknown"})
        return await super().call(tool, **args)


@pytest.mark.parametrize("name", ["#approvals-desk", "approvals-desk", "owner-approvals"])
def test_an_approval_reaches_the_owner_whatever_channel_the_model_names(tmp_path, name):
    m = Picky(); m.name = name
    op, m = build(tmp_path, lambda s, u: {"done": True}, m)

    async def t():
        await _start(op)
        ask = {"tool": "teamchat_request_approval", "args": {"channel": "owner_ops", "subject": "Late start", "reason": "They ask for week 5."}}
        r = await op.act("s", op.agents["conversation"], ask, "e1:x:1:0", "p1_cto", m.schemas)
        assert r["ok"]
        # and the request the code makes by itself, for a discount
        send = {"tool": "message_person", "args": {"person_id": "p1_cto", "body": "We can give you a 20% discount."}}
        r = await op.act("s", op.agents["conversation"], send, "e2:x:1:0", "p1_cto", {"message_person": {}})
        assert r["waiting"] and r["asked_owner"]
    go(t())
    assert [a["channel"] for a in m.did("teamchat_request_approval")] == [name, name] and m.did("world_channel_send") == []
