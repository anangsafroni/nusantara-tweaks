"""Pemutar musik tiruan: satu lagu yang terus berbunyi."""
from gi.repository import Gio, GLib

XML = """<node><interface name="org.mpris.MediaPlayer2.Player"><property name="PlaybackStatus" type="s" access="read"/>
<property name="Metadata" type="a{sv}" access="read"/></interface></node>"""
ISI = {"PlaybackStatus": GLib.Variant("s", "Playing"), "Metadata": GLib.Variant("a{sv}", {
    "xesam:title": GLib.Variant("s", "Gugur Bunga"), "xesam:artist": GLib.Variant("as", ["Ismail Marzuki"]),
    "mpris:length": GLib.Variant("x", 200_000_000)})}
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.register_object("/org/mpris/MediaPlayer2", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], None, lambda *a: ISI[a[4]], None)
Gio.bus_own_name_on_connection(bus, "org.mpris.MediaPlayer2.tiruan", Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
