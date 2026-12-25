#!/usr/bin/env python3
"""Detached launcher for desktop-quote-widget that verifies Wayland startup cleanly."""
import os
import subprocess
import sys
import time
from pathlib import Path

APP_DIR = Path.home() / ".local/share/desktop-quote-widget"
WIDGET = APP_DIR / "widget.py"
LOG = APP_DIR / "widget.log"

# Stop any previous instance cleanly before starting fresh
subprocess.run(["pkill", "-f", str(WIDGET)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.3)

env = os.environ.copy()
uid = os.getuid()
env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
if not env.get("WAYLAND_DISPLAY"):
    for cand in ("wayland-0", "wayland-1"):
        if Path(env["XDG_RUNTIME_DIR"], cand).exists():
            env["WAYLAND_DISPLAY"] = cand
            break

log_f = open(LOG, "w", encoding="utf-8")
proc = subprocess.Popen(
    ["/usr/bin/python3", str(WIDGET)],
    env=env,
    stdin=subprocess.DEVNULL,
    stdout=log_f,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
log_f.close()

# Wait briefly to verify it initialized on Wayland without crashing
time.sleep(1.5)
rc = proc.poll()
log_content = LOG.read_text(encoding="utf-8", errors="replace").strip()

if rc is not None:
    print(f"[FAIL] Widget exited early with code {rc}")
    if log_content:
        print(log_content)
    sys.exit(rc or 1)

print(f"[OK] Desktop Quote Widget running in background (PID={proc.pid})")
if log_content:
    print(f"[LOG]\n{log_content}")
