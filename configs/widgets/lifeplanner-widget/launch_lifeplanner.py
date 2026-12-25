#!/usr/bin/env python3
"""Detached launcher for LifePlanner Desktop Widget (Dock + pre-warmed Panel IPC Host)."""
import os
import subprocess
import sys
import time
from pathlib import Path

APP_DIR = Path.home() / ".local/share/lifeplanner-widget"
DOCK = APP_DIR / "dock.py"
PANEL = APP_DIR / "panel_app.py"
DOCK_LOG = APP_DIR / "dock.log"
PANEL_LOG = APP_DIR / "panel.log"

# Stop existing instances cleanly
for script in (DOCK, PANEL):
    subprocess.run(["pkill", "-f", str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.35)

env = os.environ.copy()
uid = os.getuid()
env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
if not env.get("WAYLAND_DISPLAY"):
    for cand in ("wayland-0", "wayland-1"):
        if Path(env["XDG_RUNTIME_DIR"], cand).exists():
            env["WAYLAND_DISPLAY"] = cand
            break

# 1. Start Panel IPC host in normal xdg-shell mode (hidden until button clicked -> <20ms open!)
panel_env = env.copy()
panel_env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
plog = open(PANEL_LOG, "w", encoding="utf-8")
panel_proc = subprocess.Popen(
    ["/usr/bin/python3", str(PANEL), "--open", "none"],
    env=panel_env,
    stdin=subprocess.DEVNULL,
    stdout=plog,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
plog.close()

# 2. Start Desktop Wallpaper Dock in LayerShellQt mode
dlog = open(DOCK_LOG, "w", encoding="utf-8")
dock_proc = subprocess.Popen(
    ["/usr/bin/python3", str(DOCK)],
    env=env,
    stdin=subprocess.DEVNULL,
    stdout=dlog,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
dlog.close()

time.sleep(1.6)
rc_dock = dock_proc.poll()
rc_panel = panel_proc.poll()

if rc_dock is not None or rc_panel is not None:
    print(f"[FAIL] Startup failed: dock_rc={rc_dock}, panel_rc={rc_panel}")
    print("--- dock.log ---\n" + DOCK_LOG.read_text(encoding="utf-8", errors="replace"))
    print("--- panel.log ---\n" + PANEL_LOG.read_text(encoding="utf-8", errors="replace"))
    sys.exit(1)

print(f"[OK] LifePlanner Desktop Dock running (PID={dock_proc.pid}) + Panel Host running (PID={panel_proc.pid})")
dock_out = DOCK_LOG.read_text(encoding="utf-8", errors="replace").strip()
if dock_out:
    print(f"[DOCK LOG]\n{dock_out}")
