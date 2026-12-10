"""One-command launcher for Below Eight (ColdTwin) backend + frontend."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"


def main() -> None:
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{BACKEND_DIR}{os.pathsep}{existing_pp}" if existing_pp else str(BACKEND_DIR)
    )

    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "coldtwin.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]
    frontend_cmd = "npm run dev"

    print("Starting Below Eight (ColdTwin)...")
    print("  Backend : http://127.0.0.1:8000  (API docs: /docs)")
    print("  Frontend: http://127.0.0.1:5173")
    print("  Note    : Prototype uses simulated sensor data. Press Ctrl+C to stop.")

    backend_proc = subprocess.Popen(backend_cmd, cwd=str(ROOT), env=env)
    frontend_proc = subprocess.Popen(
        frontend_cmd,
        cwd=str(FRONTEND_DIR),
        env=env,
        shell=True,
    )

    def _shutdown(*_args: object) -> None:
        for proc in (frontend_proc, backend_proc):
            if proc.poll() is None:
                proc.terminate()
        time.sleep(0.5)
        for proc in (frontend_proc, backend_proc):
            if proc.poll() is None:
                proc.kill()

    signal.signal(signal.SIGINT, lambda *a: (_shutdown(), sys.exit(0)))
    signal.signal(signal.SIGTERM, lambda *a: (_shutdown(), sys.exit(0)))

    try:
        while True:
            if backend_proc.poll() is not None or frontend_proc.poll() is not None:
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown()


if __name__ == "__main__":
    main()
