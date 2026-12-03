"""Start the server and the web page together. Run: make dev   (Ctrl+C stops both)"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import config, pipeline  # noqa: E402

back, front = config.get("BACKEND_PORT", "8000"), config.get("FRONTEND_PORT", "5173")
for port in (back, front):
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", int(port))) == 0:
            sys.exit(f"Port {port} is already in use. Close the other program or change the port in .env.")
if len(pipeline.available(pipeline.PARTICIPANT)) < 2:
    sys.exit("The demo is not prepared yet. Run: make precompute")
vite = ROOT / "frontend/node_modules/vite/bin/vite.js"
if not vite.exists():
    sys.exit("The web page libraries are missing. Run: make setup")

env = {**os.environ, "BACKEND_PORT": back, "FRONTEND_PORT": front}
procs = [
    subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", back], cwd=ROOT, env=env),
    subprocess.Popen(["node", str(vite)], cwd=ROOT / "frontend", env=env),
]
print(f"\nOpen http://localhost:{front}\n", flush=True)
try:
    while all(p.poll() is None for p in procs):
        time.sleep(0.5)
    print("One of the two parts stopped, so the other is being closed.")
except KeyboardInterrupt:
    pass
finally:
    for p in procs:
        p.terminate()
