"""Start the operator agent: python run.py   (settings come from .env; run one copy at a time)"""
import asyncio, logging, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
for line in open(".env") if os.path.exists(".env") else []:
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
if not os.environ.get("SIMHOURS_RELAY_KEY"):
    sys.exit("SIMHOURS_RELAY_KEY is empty in .env")
if sys.platform == "darwin" and shutil.which("caffeinate"):
    subprocess.Popen(["caffeinate", "-ims", "-w", str(os.getpid())])   # an asleep Mac answers nothing

from opagent.operator import Operator
from opagent.relay import Relay



async def main():
    op = Operator(os.path.join(ROOT, "run-data"), owner="sim-hours-market")
    op.resume_all()
    beat = asyncio.create_task(op.heartbeat())
    await Relay(op, os.environ["SIMHOURS_RELAY_URL"], os.environ["SIMHOURS_RELAY_KEY"]).run_forever()

asyncio.run(main())
