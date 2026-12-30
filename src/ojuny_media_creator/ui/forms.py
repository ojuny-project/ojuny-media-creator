import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk

from ..core.settings import get_value, set_value


class FormWindow(Adw.Window):
    def __init__(self, parent, title, fields, initial, on_submit):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(620, 760)
        self.fields = fields
        self.widgets = {}
        self.on_submit = on_submit
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _button: self.close())
        submit = Gtk.Button(label="Build")
        submit.add_css_class("suggested-action")
        submit.connect("clicked", self._submit)
        header.pack_start(cancel)
        header.pack_end(submit)
        toolbar.add_top_bar(header)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        grid = Gtk.Grid()
        grid.set_row_spacing(10)
        grid.set_column_spacing(12)
        grid.set_margin_top(18)
        grid.set_margin_bottom(18)
        grid.set_margin_start(18)
        grid.set_margin_end(18)
        row = 0
        last_group = None
        for field in fields:
            if field.group != last_group:
                label = Gtk.Label()
                label.set_markup(f"<b>{GLib.markup_escape_text(field.group)}</b>")
                label.set_halign(Gtk.Align.START)
                grid.attach(label, 0, row, 2, 1)
                row += 1
                last_group = field.group
            caption = Gtk.Label(label=field.label)
            caption.set_halign(Gtk.Align.START)
            grid.attach(caption, 0, row, 1, 1)
            widget = self._make_widget(field, get_value(initial, field.key))
            grid.attach(widget, 1, row, 1, 1)
            self.widgets[field.key] = (field, widget)
            row += 1
        scrolled.set_child(grid)
        toolbar.set_content(scrolled)
        self.set_content(toolbar)

    def _make_widget(self, field, value):
        if field.kind == "choice":
            choices = list(field.choices)
            dropdown = Gtk.DropDown.new_from_strings(choices)
            if str(value) in choices:
                dropdown.set_selected(choices.index(str(value)))
            elif value in (None, ""):
                empty = [choice for choice in choices if choice == ""]
                if empty:
                    dropdown.set_selected(choices.index(""))
            return dropdown
        if field.kind == "switch":
            switch = Gtk.Switch()
            switch.set_active(bool(value))
            return switch
        entry = Gtk.Entry()
        if field.kind == "password" or field.secret:
            entry.set_visibility(False)
        if field.kind == "lines" and isinstance(value, list):
            entry.set_text("\n".join(str(item) for item in value))
        elif value is not None:
            entry.set_text(str(value))
        return entry

    def values(self):
        result = {}
        for key, (field, widget) in self.widgets.items():
            if field.kind == "choice":
                item = widget.get_selected_item()
                value = item.get_string() if item is not None else ""
            elif field.kind == "switch":
                value = widget.get_active()
            else:
                value = widget.get_text()
                if field.kind == "int":
                    try:
                        value = int(value)
                    except ValueError:
                        value = value
            set_value(result, key, value)
        return result

    def _submit(self, _button):
        self.on_submit(self.values())
        self.close()
