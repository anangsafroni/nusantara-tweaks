"""Tiruan Dock dan bilah atas Bayu: compositor tanpa layar tidak menjalankannya.

Nama metode, tipe, kunci, dan penundaan tulisnya mengikuti sumber Bayu 0.3.37.
"""
import os
from pathlib import Path

from gi.repository import Gio, GLib

KEYS = {"Dock": {"setIconSize": ("IconSize", "i"), "setDirection": ("Direction", "i"),
                 "setVisibility": ("Visibility", "i"), "setGlassTint": ("GlassTint", "d"),
                 "setMinimizedArea": ("MinimizedArea", "b")},
        "Statusbar": {"setBatteryPercentage": ("BatteryPercentage", "b"),
                      "setShowSeconds": ("ShowSeconds", "b"), "setTwentyFourTime": ("TwentyFourTime", "b")}}
path = Path.home() / ".config" / "bayu/shell.conf"
values = {}


def save():
    path.write_text("".join(
        f"[{s}]\n" + "".join(f"{k}={v}\n" for (t, k), v in values.items() if t == s) + "\n"
        for s in KEYS))
    return False


def called(_bus, _sender, _path, interface, method, args, call):
    section = interface.rsplit(".", 1)[1]
    value = args.unpack()[0]
    values[section, KEYS[section][method][0]] = str(value).lower()
    GLib.timeout_add(300, save)
    call.return_value(None)


bus = Gio.bus_get_sync(Gio.BusType.SESSION)
for section, methods in KEYS.items():
    xml = "".join(f'<method name="{m}"><arg type="{t}" direction="in"/></method>'
                  for m, (_, t) in methods.items())
    node = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="org.bayu.{section}">{xml}</interface></node>')
    bus.register_object(f"/{section}", node.interfaces[0], called, None, None)
    Gio.bus_own_name_on_connection(bus, f"org.bayu.{section}", Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
