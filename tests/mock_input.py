"""Keyboard1 dan Touchpad1 tiruan (compositor tanpa layar tidak menyediakannya)."""
from gi.repository import Gio, GLib

STATE = {
    "Keyboard1": {"shortcutConvention": ("s", "pc"), "repeatEnabled": ("b", True),
                  "repeatDelay": ("i", 500), "repeatInterval": ("i", 40)},
    "Touchpad1": {"enabled": ("b", True), "naturalScroll": ("b", False), "tapToClick": ("b", True),
                  "tapDragging": ("b", True), "twoFingerSecondaryClick": ("b", True),
                  "disableWhileTyping": ("b", True), "disableWithMouse": ("b", True),
                  "pointerAcceleration": ("d", 0.2), "scrollSpeed": ("d", 0.79)},
}
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
for name, props in STATE.items():
    iface = f"org.bayu.{name}"
    xml = f'<node><interface name="{iface}">'
    for p, (t, _) in props.items():
        ret = '<arg type="b" direction="out"/>' if t == "s" else ""
        xml += (f'<property name="{p}" type="{t}" access="read"/><method name="set{p[0].upper()}{p[1:]}">'
                f'<arg type="{t}" direction="in"/>{ret}</method>')
    node = Gio.DBusNodeInfo.new_for_xml(xml + "</interface></node>")

    def call(c, s, path, i, method, args, inv, props=props):
        p = method[3].lower() + method[4:]
        t = props[p][0]
        props[p] = (t, args.unpack()[0])
        inv.return_value(GLib.Variant("(b)", (True,)) if t == "s" else None)
        c.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                      GLib.Variant("(sa{sv}as)", (i, {p: GLib.Variant(*props[p])}, [])))

    bus.register_object(f"/org/bayu/{name}", node.interfaces[0], call,
                        lambda c, s, o, i, p, props=props: GLib.Variant(*props[p]), None)
    Gio.bus_own_name_on_connection(bus, iface, Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
