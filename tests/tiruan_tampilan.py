"""Tiruan bayu-services: tampilan Bayu bawaan, seperti pada pemasangan baru."""
from gi.repository import Gio, GLib

A, J = "org.bayu.Services.Appearance", "/org/bayu/Services/Appearance"
ISI = {"iconTheme": ("s", "Bayu"), "cursorTheme": ("s", "Bayu"), "systemFont": ("s", "Noto Sans"), "accentColor": ("i", 3),
       "continuousCorners": ("b", False), "isDarkMode": ("b", False), "wallpaperFollows": ("i", 1),
       "backgroundType": ("i", 0), "dynamicWallpaper": ("s", "/usr/share/backgrounds/bayuos/dynamic/bromo"),
       "wallpaper": ("s", "/usr/share/backgrounds/bayuos/dynamic/bromo/day.jpg")}
SETEL = {("setDarkMode" if k == "isDarkMode" else "set" + k[0].upper() + k[1:]): k for k in ISI if k != "dynamicWallpaper"}
xml = f'<node><interface name="{A}">' + "".join(
    f'<property name="{k}" type="{t}" access="read"/>' for k, (t, _) in ISI.items()) + "".join(
    f'<method name="{m}"><arg type="{ISI[k][0]}" direction="in"/></method>' for m, k in SETEL.items()) + \
    '<signal name="darkModeChanged"><arg type="b"/></signal></interface></node>'
bus = Gio.bus_get_sync(Gio.BusType.SESSION)


def panggil(_b, _s, _j, _a, metode, isi, jawab):
    k, v = SETEL[metode], isi.unpack()[0]
    if k == "wallpaper":
        k = "dynamicWallpaper"
    beda, ISI[k] = ISI[k][1] != v, (ISI[k][0], v)
    jawab.return_value(None)
    if k == "isDarkMode" and beda:
        bus.emit_signal(None, J, A, "darkModeChanged", GLib.Variant("(b)", (v,)))


bus.register_object(J, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], panggil,
                    lambda _b, _s, _j, _a, p: GLib.Variant(*ISI[p]), None)
Gio.bus_own_name_on_connection(bus, "org.bayu.Services", Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
