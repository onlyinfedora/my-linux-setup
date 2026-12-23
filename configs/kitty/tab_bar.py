# ~/.config/kitty/tab_bar.py
# Adds refresh and command-table buttons on the right edge of the bottom tab bar
# and ensures split header bar hooks (window_title_bar.py) are active immediately.

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from kitty.fast_data_types import (
    GLFW_MOUSE_BUTTON_LEFT,
    GLFW_PRESS,
    GLFW_RELEASE,
    get_boss,
    update_tab_bar_edge_colors,
)
try:
    from kitty.fast_data_types import set_tab_being_dragged
except ImportError:
    def set_tab_being_dragged() -> None:
        pass

from kitty.tab_bar import TabBar, TabBarData, draw_attributed_string
from kitty.tabs import TabManager

try:
    import kitty.window_title_bar as _wtb
except ImportError:
    _wtb = None

# Rightmost first, so the existing help button keeps its position.
TAB_BUTTONS = (
    ("help", " [? cmds] ", "137;180;250"),
    ("refresh", " [↻ F5] ", "148;226;213"),
)
CHILL_CMDS_PATH = str(Path.home() / ".local/bin/chill-cmds")


def _toggle_popup_for_tm(tm: TabManager) -> None:
    if _wtb is not None and hasattr(_wtb, "load_custom_window_title_bar_module"):
        m = _wtb.load_custom_window_title_bar_module()
        fn = m.get("toggle_command_table_popup")
        if callable(fn):
            fn(tm.active_window)
            return
    boss = get_boss()
    if boss is not None:
        boss.launch(
            "--type=overlay",
            "--title=⟡ Command & Shortcut Table",
            CHILL_CMDS_PATH,
            "--popup",
        )


def _visible_buttons(tb: TabBar) -> Iterator[tuple[int, int, str, str, str]]:
    if not tb.laid_out_once or tb.cell_width <= 0:
        return
    reserved = (tb.tab_extents[-1].cell_range.end if tb.tab_extents else 0) + 2
    end = tb.screen.columns
    for name, label, color in TAB_BUTTONS:
        start = end - len(label)
        if start < reserved:
            break
        yield start, end, name, label, color
        end = start


def _install_tab_bar_hooks() -> None:
    # Ensure window_title_bar.py hooks are installed if available
    if _wtb is not None and hasattr(_wtb, "load_custom_window_title_bar_module"):
        _wtb.load_custom_window_title_bar_module()

    if not hasattr(TabBar, "_orig_update"):
        TabBar._orig_update = TabBar.update  # type: ignore[attr-defined]

    orig_update = TabBar._orig_update  # type: ignore[attr-defined]

    def _update_with_buttons(self: TabBar, data: Sequence[TabBarData]) -> None:
        orig_update(self, data)
        drawn = False
        for start, _, _, label, color in _visible_buttons(self):
            self.screen.cursor.x = start
            draw_attributed_string(
                f"\x1b[48;2;33;50;68m\x1b[1;38;2;{color}m{label}\x1b[0m", self.screen
            )
            drawn = True
        if drawn:
            update_tab_bar_edge_colors(self.os_window_id)

    TabBar.update = _update_with_buttons  # type: ignore[method-assign]

    if hasattr(TabManager, "handle_tab_bar_mouse"):
        if not hasattr(TabManager, "_orig_handle_tab_bar_mouse"):
            TabManager._orig_handle_tab_bar_mouse = TabManager.handle_tab_bar_mouse  # type: ignore[attr-defined]

        orig_tab_mouse = TabManager._orig_handle_tab_bar_mouse  # type: ignore[attr-defined]

        def _handle_tab_bar_mouse(
            self: TabManager,
            x: float,
            y: float,
            button: int,
            modifiers: int,
            action: int,
        ) -> None:
            if button == GLFW_MOUSE_BUTTON_LEFT and action in (GLFW_PRESS, GLFW_RELEASE):
                tb = self.tab_bar
                hit = next((name for start, end, name, _, _ in _visible_buttons(tb)
                            if start * tb.cell_width <= x - tb.window_geometry.left < end * tb.cell_width), None)
                if action == GLFW_PRESS and hit:
                    self._chill_button_down = hit
                    set_tab_being_dragged()
                    return
                if action == GLFW_RELEASE:
                    pressed = getattr(self, "_chill_button_down", None)
                    self._chill_button_down = None
                    if pressed or hit:
                        set_tab_being_dragged()
                        self.recent_tab_bar_mouse_events.clear()
                        if pressed == hit == "help":
                            _toggle_popup_for_tm(self)
                        elif pressed == hit == "refresh":
                            w = self.active_window
                            if w and w.at_prompt and w.user_vars.get("chill_editing") == "1":
                                w.send_key("f5")
                        return

            orig_tab_mouse(self, x, y, button, modifiers, action)

        TabManager.handle_tab_bar_mouse = _handle_tab_bar_mouse  # type: ignore[method-assign]


_install_tab_bar_hooks()


def draw_title(data: dict[str, Any]) -> str:
    return ""
