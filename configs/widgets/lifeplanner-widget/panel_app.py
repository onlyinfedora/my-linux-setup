#!/usr/bin/env python3
"""
Native KDE Wayland (xdg-shell) Companion Panel Host for LifePlanner Desktop Widget.
Hosts WeeklyPlansWindow and ephemeral ProNotesWindow and listens on a QLocalServer IPC socket
so the LayerShellQt desktop dock can toggle/raise them instantaneously.
"""

import argparse
import os
import signal
import sys
from pathlib import Path

# CRITICAL: Ensure normal Wayland xdg-shell (NOT layer-shell) so native Minimize, Close,
# Move/Resize, Ctrl+V, and Dolphin File/Folder dialogs work 100% natively on KDE Plasma 6.
os.environ.pop("QT_WAYLAND_SHELL_INTEGRATION", None)

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog

from notes_window import ProNotesWindow
from plans_window import WeeklyPlansWindow, WeeklyRolloverDialog
from store import APP_DIR, WeeklyPlanStore, read_runtime_state, write_runtime_state

IPC_SERVER_NAME = "lifeplanner_desktop_panel_v1"
PANEL_LOCK_PATH = APP_DIR / "panel.lock"


def send_ipc_command(cmd: str) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(IPC_SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(cmd.encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", choices=["plans", "notes", "none"], default="none")
    args = parser.parse_args()

    APP_DIR.mkdir(parents=True, exist_ok=True)

    # If panel host is already running, simply forward the open/toggle command and exit!
    if args.open in ("plans", "notes") and send_ipc_command(f"toggle_{args.open}"):
        sys.exit(0)

    lock = QLockFile(str(PANEL_LOCK_PATH))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        if args.open in ("plans", "notes"):
            send_ipc_command(f"toggle_{args.open}")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setApplicationName("LifePlanner Desktop")
    app.setDesktopFileName("lifeplanner-desktop-widget")
    app.setQuitOnLastWindowClosed(False)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    sig_timer = QTimer()
    sig_timer.start(500)
    sig_timer.timeout.connect(lambda: None)

    store = WeeklyPlanStore()
    plans_win = WeeklyPlansWindow(store)
    notes_win = ProNotesWindow(store)

    def update_draft_state(has_draft: bool):
        st = read_runtime_state()
        st["notes_has_draft"] = bool(has_draft)
        write_runtime_state(st)

    notes_win.draftStateChanged.connect(update_draft_state)
    update_draft_state(False)

    def show_and_focus(win):
        if win.isMinimized():
            win.showNormal()
        else:
            win.show()
        win.raise_()
        win.activateWindow()

    rollover_state = {"open": False}

    def check_weekly_rollover_prompt():
        """
        Check if any unfinished tasks remain from previous week(s) — whether the PC was booted
        on Monday, Tuesday, Wednesday, etc. If yes, prompt user immediately to carry over (OK) or reset (Không).
        """
        if rollover_state["open"]:
            return
        if store.check_weekly_reset() and plans_win.isVisible():
            plans_win.refresh_list()
        unfinished = store.get_previous_week_unfinished_tasks()
        if not unfinished:
            return
        rollover_state["open"] = True
        try:
            dlg = WeeklyRolloverDialog(unfinished)
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            accepted = dlg.exec() == QDialog.DialogCode.Accepted
            store.resolve_previous_week_tasks(carry_over=accepted)
            plans_win.refresh_list()
            if accepted:
                show_and_focus(plans_win)
        finally:
            rollover_state["open"] = False

    def handle_command(cmd: str):
        cmd = cmd.strip()
        if cmd == "toggle_plans" or cmd == "open_plans":
            check_weekly_rollover_prompt()
            plans_win.refresh_list()
            if cmd == "toggle_plans" and plans_win.isVisible() and not plans_win.isMinimized():
                plans_win.hide()
            else:
                show_and_focus(plans_win)
        elif cmd == "toggle_notes" or cmd == "open_notes":
            if cmd == "toggle_notes" and notes_win.isVisible() and not notes_win.isMinimized():
                notes_win.minimize_keep_draft()
            else:
                notes_win.prepare_on_open()
                show_and_focus(notes_win)
        elif cmd == "reload_notes":
            notes_win.reload_from_external_update()
        elif cmd == "quit":
            app.quit()

    # Check right after boot/startup (1.2s delay so Plasma desktop is ready) & every 60s
    QTimer.singleShot(1200, check_weekly_rollover_prompt)

    week_timer = QTimer()
    week_timer.setInterval(60_000)
    week_timer.timeout.connect(check_weekly_rollover_prompt)
    week_timer.start()

    # Local IPC server
    QLocalServer.removeServer(IPC_SERVER_NAME)
    server = QLocalServer()
    server.listen(IPC_SERVER_NAME)

    def on_new_conn():
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            if client:
                client.waitForReadyRead(300)
                data = bytes(client.readAll()).decode("utf-8", errors="ignore")
                client.disconnectFromServer()
                client.deleteLater()
                if data:
                    handle_command(data)

    server.newConnection.connect(on_new_conn)

    if args.open in ("plans", "notes"):
        QTimer.singleShot(50, lambda: handle_command(f"open_{args.open}"))

    rc = app.exec()
    server.close()
    lock.unlock()
    sys.exit(rc)


if __name__ == "__main__":
    main()
