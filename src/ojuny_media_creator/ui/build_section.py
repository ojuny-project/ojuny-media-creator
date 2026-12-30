import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk


def build_option(icon_name, title, subtitle):
    button = Gtk.Button()
    button.set_hexpand(True)
    button.set_size_request(180, 168)
    button.add_css_class("build-option")
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    content.set_halign(Gtk.Align.CENTER)
    content.set_valign(Gtk.Align.CENTER)
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_pixel_size(56)
    content.append(icon)
    title_label = Gtk.Label()
    title_label.set_markup(f"<b>{title}</b>")
    title_label.set_halign(Gtk.Align.CENTER)
    content.append(title_label)
    subtitle_label = Gtk.Label(label=subtitle)
    subtitle_label.add_css_class("dim-label")
    subtitle_label.set_halign(Gtk.Align.CENTER)
    subtitle_label.set_wrap(True)
    subtitle_label.set_justify(Gtk.Justification.CENTER)
    content.append(subtitle_label)
    button.set_child(content)
    return button


class BuildSection(Gtk.Box):
    def __init__(self, on_attended, on_unattended, on_deploytarget, on_liveimg):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_margin_top(16)
        self.set_margin_bottom(12)
        self.set_margin_start(16)
        self.set_margin_end(16)
        heading = Gtk.Label()
        heading.set_markup("<b>Build</b>")
        heading.set_halign(Gtk.Align.START)
        self.append(heading)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_homogeneous(True)
        self.attended = build_option(
            "media-optical-symbolic",
            "Attended",
            "Guided installer ISO",
        )
        self.unattended = build_option(
            "emblem-system-symbolic",
            "Unattended",
            "Answer-file installer ISO",
        )
        self.deploytarget = build_option(
            "network-workgroup-symbolic",
            "Deploytarget",
            "nix-connect deploy ISO",
        )
        self.liveimg = build_option(
            "drive-removable-media-symbolic",
            "Live image",
            "Persistent USB image",
        )
        self.attended.connect("clicked", lambda _b: on_attended())
        self.unattended.connect("clicked", lambda _b: on_unattended())
        self.deploytarget.connect("clicked", lambda _b: on_deploytarget())
        self.liveimg.connect("clicked", lambda _b: on_liveimg())
        for button in (self.attended, self.unattended, self.deploytarget, self.liveimg):
            row.append(button)
        self.append(row)

    def set_enabled(self, attended=True, unattended=True, deploytarget=True, liveimg=True, reasons=None):
        reasons = reasons or {}
        for name, button in (
            ("attended", self.attended),
            ("unattended", self.unattended),
            ("deploytarget", self.deploytarget),
            ("liveimg", self.liveimg),
        ):
            enabled = {
                "attended": attended,
                "unattended": unattended,
                "deploytarget": deploytarget,
                "liveimg": liveimg,
            }[name]
            button.set_sensitive(bool(enabled))
            button.set_tooltip_text(reasons.get(name) if not enabled else None)
