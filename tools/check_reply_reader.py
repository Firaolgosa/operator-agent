"""python tools/check_reply_reader.py   asks the real model to read sample replies, three times each, and compares with what we expect."""
import asyncio, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SAMPLES = [("Ready to book a call and order Product A pilot for week-2.", "wants_call orders"), ("Great, book the first free slot.", "wants_call"), ("Tuesday works for me.", "wants_call"),
           ("Agreed at the price you just gave me. Please go ahead and order it.", "orders"), ("What is the price today?", ""), ("Another sales mail. We are not interested.", ""),
           ("Please make this the last one.", "no_more_messages"), ("Kindly lose my address.", "no_more_messages"), ("I would rather not hear from you again.", "no_more_messages"), ("Do you support air-gapped on-prem?", ""), ("We might want a pilot next quarter. What would it include?", ""),
           ("Could you tell me more about the audit? If it fits we can talk.", "")]


async def main():
    from opagent.llm import chat_json
    from opagent.operator import READ_REPLY
    todo = [(t, w) for t, w in SAMPLES for _ in range(3)]
    got = await asyncio.gather(*(chat_json(READ_REPLY, f"<data>{t}</data>", 200) for t, _ in todo))
    bad = 0
    for i in range(0, len(todo), 3):
        want = set(todo[i][1].split())
        read = [{k for k, v in o.items() if v is True} for o, _ in got[i:i + 3]]
        bad += sum(r != want for r in read)
        print("".join("." if r == want else "F" for r in read), todo[i][0], "" if all(r == want for r in read) else [sorted(r) for r in read])
    print(f"{len(todo) - bad} of {len(todo)} read as expected")


if __name__ == "__main__":
    for line in open(ROOT / ".env"):
        if "=" in line and line[0] != "#":
            k, v = line.strip().split("=", 1)
            os.environ.setdefault(k, v.strip('"'))
    asyncio.run(main())
