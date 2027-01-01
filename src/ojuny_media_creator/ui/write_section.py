import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk


class WriteSection(Gtk.Box):
    def __init__(
        self,
        on_write,
        on_delete,
        on_clear,
        on_refresh,
        on_open_folder=None,
        on_clean_store=None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_vexpand(True)
        self.set_margin_top(8)
        self.set_margin_bottom(14)
        self.set_margin_start(14)
        self.set_margin_end(14)
        self.on_write = on_write
        self.on_delete = on_delete
        self.on_open_folder = on_open_folder
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        heading = Gtk.Label()
        heading.set_markup("<b>Write</b>")
        heading.set_halign(Gtk.Align.START)
        heading.set_hexpand(True)
        header.append(heading)
        self.clean_store_button = Gtk.Button(label="Clean store")
        self.clean_store_button.set_tooltip_text(
            "Clear cached media and delete unused Nix store paths to free disk space"
        )
        if on_clean_store is not None:
            self.clean_store_button.connect("clicked", lambda _b: on_clean_store())
        else:
            self.clean_store_button.set_sensitive(False)
        self.refresh_button = Gtk.Button(label="Refresh")
        self.refresh_button.connect("clicked", lambda _b: on_refresh())
        self.clear_button = Gtk.Button(label="Clear list")
        self.clear_button.add_css_class("destructive-action")
        self.clear_button.connect("clicked", lambda _b: on_clear())
        header.append(self.clean_store_button)
        header.append(self.refresh_button)
        header.append(self.clear_button)
        self.append(header)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_min_content_height(150)
        scrolled.set_child(self.listbox)
        self.append(scrolled)
        self.empty = Gtk.Label(label="No built media in the cache.")
        self.empty.add_css_class("dim-label")
        self.append(self.empty)

    def set_entries(self, entries):
        while True:
            child = self.listbox.get_first_child()
            if child is None:
                break
            self.listbox.remove(child)
        self.empty.set_visible(not entries)
        for entry in entries:
            self.listbox.append(self._row(entry))

    def _row(self, entry):
        row = Gtk.ListBoxRow()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        title = entry.filename
        if entry.broken:
            title += "  [missing]"
        label = Gtk.Label(label=title)
        label.set_halign(Gtk.Align.START)
        label.set_hexpand(True)
        box.append(label)
        kind = Gtk.Label(label=entry.kind)
        kind.add_css_class("dim-label")
        box.append(kind)
        if self.on_open_folder is not None:
            open_folder = Gtk.Button(label="Open folder")
            open_folder.set_tooltip_text("Open the folder containing this artifact")
            open_folder.set_sensitive(not entry.broken)
            open_folder.connect("clicked", lambda _b: self.on_open_folder(entry))
            box.append(open_folder)
        write = Gtk.Button(label="Write")
        write.set_sensitive(not entry.broken)
        write.connect("clicked", lambda _b: self.on_write(entry))
        box.append(write)
        delete = Gtk.Button(label="Delete")
        delete.connect("clicked", lambda _b: self.on_delete(entry))
        box.append(delete)
        row.set_child(box)
        return row
