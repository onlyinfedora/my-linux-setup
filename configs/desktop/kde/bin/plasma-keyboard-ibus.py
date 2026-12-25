"""Cycle Plasma layouts and keep the Wayland IBus engine in sync."""
import gi

gi.require_version('IBus', '1.0')
from gi.repository import Gio, GLib, IBus

ENGINES = {'us': 'xkb:us::eng', 'ru': 'xkb:ru::rus'}

COMPONENT = 'Plasma_Telex_Layout_Switcher'
COMPONENT_LABEL = 'Vietnamese, English and Russian'
CTRL_SHIFT = 0x05000020  # Qt::ControlModifier | Qt::Key_Shift
WIN_SPACE = 0x10000020
WIN_SHIFT_SPACE = 0x12000020
SET_PRESENT_AND_KEYS = 2 | 4  # KGlobalAccelD: SetPresent | NoAutoloading
SHORTCUTS = {
    'Next layout': ('switchToNextLayout', (WIN_SPACE,)),
    'Previous layout': ('switchToPreviousLayout', (WIN_SHIFT_SPACE,)),
    'Next layout on Ctrl+Shift': ('switchToNextLayout', (CTRL_SHIFT,)),
}

IBus.init()
ibus = IBus.Bus.new_async()
layouts = Gio.DBusProxy.new_for_bus_sync(
    Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
    'org.kde.keyboard', '/Layouts', 'org.kde.KeyboardLayouts', None,
)
accelerator = Gio.DBusProxy.new_for_bus_sync(
    Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
    'org.kde.kglobalaccel', '/kglobalaccel', 'org.kde.KGlobalAccel', None,
)
sync_source = 0


def register_shortcuts(*_args):
    if not accelerator.get_name_owner():
        return
    for action, (_, keys) in SHORTCUTS.items():
        action_id = [COMPONENT, action, COMPONENT_LABEL, action]
        accelerator.call_sync('doRegister', GLib.Variant('(as)', (action_id,)),
                              Gio.DBusCallFlags.NONE, 2000, None)
        sequences = [([key, 0, 0, 0],) for key in keys]
        accelerator.call_sync(
            'setShortcutKeys', GLib.Variant('(asa(ai)u)', (action_id, sequences, SET_PRESENT_AND_KEYS)),
            Gio.DBusCallFlags.NONE, 2000, None,
        )


def switch_layout(method):
    layouts.call_sync(method, None, Gio.DBusCallFlags.NONE, 2000, None)
    return GLib.SOURCE_REMOVE


def shortcut_pressed(_connection, _sender, _path, _interface, _name, parameters):
    _, action, _ = parameters.unpack()
    method, _ = SHORTCUTS[action]
    if action == 'Next layout on Ctrl+Shift':
        # KWin signals modifier-only shortcuts on the first key release.
        # Let IBus finish echoing that event's old modifier group before
        # changing the layout, or KWin can switch right back.
        GLib.timeout_add(60, switch_layout, method)
    else:
        GLib.idle_add(switch_layout, method)


def sync_engine():
    global sync_source
    sync_source = 0
    if not ibus.is_connected() or not layouts.get_name_owner():
        return
    index, = layouts.call_sync('getLayout', None, Gio.DBusCallFlags.NONE, 2000, None).unpack()
    rows, = layouts.call_sync('getLayoutsList', None, Gio.DBusCallFlags.NONE, 2000, None).unpack()
    if index >= len(rows):
        return
    layout, label, _ = rows[index]
    # The user IBus component loads Unikey with an explicit US keymap.
    engine = 'Unikey' if (layout, label) == ('us', 'VI') else ENGINES.get(layout)
    current = ibus.get_global_engine()
    if engine and (current is None or current.get_name() != engine):
        if not ibus.set_global_engine(engine):
            print(f'Could not activate {engine}', flush=True)


def request_sync(*_args):
    global sync_source
    if not sync_source:
        sync_source = GLib.idle_add(sync_engine)


def layout_signal(_proxy, _sender, name, _parameters):
    if name in ('layoutChanged', 'layoutListChanged'):
        request_sync()


accelerator.get_connection().signal_subscribe(
    'org.kde.kglobalaccel', 'org.kde.kglobalaccel.Component', 'globalShortcutPressed',
    '/component/' + COMPONENT, None, Gio.DBusSignalFlags.NONE, shortcut_pressed,
)
accelerator.connect('notify::g-name-owner', register_shortcuts)
ibus.set_watch_ibus_signal(True)
ibus.connect('connected', request_sync)
ibus.connect('global-engine-changed', request_sync)
layouts.connect('g-signal', layout_signal)
layouts.connect('notify::g-name-owner', request_sync)
register_shortcuts()
request_sync()
GLib.MainLoop().run()
