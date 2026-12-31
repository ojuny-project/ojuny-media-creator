import re

import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gdk, Gtk, Pango


def _require_vte():
    for version in ("4.0", "3.91", "2.91"):
        try:
            gi.require_version("Vte", version)
            from gi.repository import Vte

            return Vte
        except (ValueError, ImportError):
            continue
    return None


LOG_CSS = b"""
.log-panel {
  background-color: @card_bg_color;
  color: @card_fg_color;
  border: 1px solid @borders;
  border-radius: 12px;
}
.log-header {
  padding: 8px 12px;
  background-color: @headerbar_bg_color;
  color: @headerbar_fg_color;
  border-bottom: 1px solid @borders;
}
.log-header-title {
  font-weight: bold;
}
.log-header-hint {
  opacity: 0.7;
  font-size: 0.9em;
}
.log-terminal {
  padding: 6px;
  background-color: @view_bg_color;
  color: @view_fg_color;
}
paned.log-paned > separator {
  min-height: 10px;
  background-color: @borders;
  border-radius: 5px;
  margin: 4px 16px;
}
paned.log-paned > separator:hover {
  background-color: @accent_bg_color;
}
"""

_CSS_INSTALLED = False


def _install_css():
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(LOG_CSS)
    Gtk.StyleContext.add_provider_for_display(
        display,
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    _CSS_INSTALLED = True


class LogView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        _install_css()
        self.set_vexpand(True)
        self.set_hexpand(True)
        self.set_size_request(-1, 140)
        self.set_margin_bottom(14)
        self.set_margin_start(16)
        self.set_margin_end(16)
        self.add_css_class("log-panel")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.add_css_class("log-header")
        title = Gtk.Label()
        title.set_markup("<b>Build and write log</b>")
        title.add_css_class("log-header-title")
        title.set_halign(Gtk.Align.START)
        title.set_hexpand(True)
        header.append(title)
        hint = Gtk.Label(label="live output")
        hint.add_css_class("log-header-hint")
        header.append(hint)
        self.append(header)
        self.copy_button = Gtk.Button(label="Copy log")
        self.copy_button.add_css_class("flat")
        self.copy_button.set_tooltip_text("Copy the log to the clipboard")
        self.copy_button.connect("clicked", lambda _button: self.copy_log())
        header.append(self.copy_button)

        self.scrolled = Gtk.ScrolledWindow()
        self.scrolled.set_vexpand(True)
        self.scrolled.set_hexpand(True)
        self.scrolled.set_min_content_height(100)
        self.scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.scrolled.add_css_class("log-terminal")
        self.append(self.scrolled)

        self.terminal = None
        self.buffer = None
        self.vte = _require_vte()
        vte = self.vte
        if vte is not None:
            try:
                self.terminal = vte.Terminal()
                self.terminal.set_scrollback_lines(20000)
                self.terminal.set_hexpand(True)
                self.terminal.set_vexpand(True)
                self._style_terminal()
                controller = Gtk.EventControllerKey()
                controller.connect("key-pressed", self._on_key)
                self.terminal.add_controller(controller)
                self.scrolled.set_child(self.terminal)
                self.feed("Build and write output will appear here.\n")
                return
            except Exception:
                self.terminal = None

        self.fallback = Gtk.TextView()
        self.fallback.set_editable(False)
        self.fallback.set_cursor_visible(False)
        self.fallback.set_monospace(True)
        self.fallback.set_hexpand(True)
        self.fallback.set_vexpand(True)
        self.fallback.add_css_class("view")
        self.buffer = self.fallback.get_buffer()
        self.scrolled.set_child(self.fallback)
        self.feed("Build and write output will appear here.\n")

    def _style_terminal(self):
        try:
            style = self.terminal.get_style_context()

            def lookup(*names):
                for name in names:
                    found, color = style.lookup_color(name)
                    if found:
                        return color
                return None

            background = lookup("view_bg_color", "theme_base_color")
            foreground = lookup("view_fg_color", "theme_fg_color")
            accent = lookup("accent_bg_color", "theme_selected_bg_color")
            red = lookup("error_bg_color", "destructive_bg_color")
            green = lookup("success_bg_color", "accent_bg_color")
            yellow = lookup("warning_bg_color", "accent_bg_color")

            def mix(first, second, amount):
                color = Gdk.RGBA()
                color.red = first.red * (1 - amount) + second.red * amount
                color.green = first.green * (1 - amount) + second.green * amount
                color.blue = first.blue * (1 - amount) + second.blue * amount
                color.alpha = 1.0
                return color

            if background is not None and foreground is not None:
                base_red = red or accent or foreground
                base_green = green or accent or foreground
                base_yellow = yellow or accent or foreground
                base_blue = accent or foreground
                palette = [
                    background,
                    base_red,
                    base_green,
                    base_yellow,
                    base_blue,
                    base_blue,
                    base_blue,
                    foreground,
                    mix(background, foreground, 0.35),
                    mix(base_red, foreground, 0.35),
                    mix(base_green, foreground, 0.35),
                    mix(base_yellow, foreground, 0.35),
                    mix(base_blue, foreground, 0.35),
                    mix(base_blue, foreground, 0.45),
                    mix(base_blue, foreground, 0.45),
                    foreground,
                ]
                self.terminal.set_colors(foreground, background, palette)
                self.terminal.set_color_background(background)
                self.terminal.set_color_foreground(foreground)
                if accent is not None:
                    self.terminal.set_color_cursor(accent)
                self.terminal.set_color_bold(foreground)
            self.terminal.set_font(Pango.FontDescription("monospace 10"))
        except Exception:
            pass

    def _on_key(self, _controller, keyval, _keycode, state):
        if keyval == Gdk.KEY_c and state & Gdk.ModifierType.CONTROL_MASK:
            self.copy_log()
            return True
        return False

    def copy_log(self):
        if self.terminal is not None and self.vte is not None:
            try:
                self.terminal.select_all()
                self.terminal.copy_clipboard_format(self.vte.Format.TEXT)
                return
            except Exception:
                pass
        stage = Gdk.Display.get_default()
        clipboard = stage.get_clipboard() if stage is not None else None
        if clipboard is not None and self.buffer is not None:
            start, end = self.buffer.get_bounds()
            clipboard.set(self.buffer.get_text(start, end, True))

    def feed(self, text):
        if self.terminal is not None:
            try:
                normalized = re.sub(r"(?<!\r)\n", "\r\n", text)
                self.terminal.feed(normalized.encode("utf-8", "replace"))
                return
            except Exception:
                pass
        if self.buffer is not None:
            end = self.buffer.get_end_iter()
            self.buffer.insert(end, text)

    def clear(self):
        if self.terminal is not None:
            try:
                self.terminal.reset(True, True)
                return
            except Exception:
                pass
        if self.buffer is not None:
            self.buffer.set_text("")
