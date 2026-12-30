import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk

from ..core.catalog import CATALOG, variants_for


class ChoiceWindow(Adw.Window):
    def __init__(self, parent, title, rows, on_choose):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(760, 560)
        self.on_choose = on_choose
        self.selected_value = None
        self.rows = []

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _button: self.close())
        self.continue_button = Gtk.Button(label="Continue")
        self.continue_button.add_css_class("suggested-action")
        self.continue_button.set_sensitive(False)
        self.continue_button.connect("clicked", self._choose)
        header.pack_start(cancel)
        header.pack_end(self.continue_button)
        toolbar.add_top_bar(header)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_vexpand(True)
        body.set_hexpand(True)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._row_selected)
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_size_request(320, -1)
        list_scroll.set_vexpand(True)
        list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        list_scroll.set_child(self.listbox)
        body.append(list_scroll)

        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        detail_box.set_margin_top(18)
        detail_box.set_margin_bottom(18)
        detail_box.set_margin_start(20)
        detail_box.set_margin_end(20)
        self.detail_title = Gtk.Label()
        self.detail_title.set_halign(Gtk.Align.START)
        self.detail_title.set_wrap(True)
        detail_box.append(self.detail_title)
        self.detail_body = Gtk.Label()
        self.detail_body.set_halign(Gtk.Align.START)
        self.detail_body.set_xalign(0)
        self.detail_body.set_wrap(True)
        self.detail_body.set_selectable(True)
        detail_box.append(self.detail_body)
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_vexpand(True)
        detail_scroll.set_hexpand(True)
        detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        detail_scroll.set_child(detail_box)
        body.append(detail_scroll)

        toolbar.set_content(body)
        self.set_content(toolbar)

        for row in rows:
            if len(row) == 4:
                label, value, reason, info = row
            else:
                label, value, reason = row
                info = ""
            self.rows.append(
                {"label": label, "value": value, "reason": reason, "info": info}
            )
            list_row = Gtk.ListBoxRow()
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            content.set_margin_top(10)
            content.set_margin_bottom(10)
            content.set_margin_start(12)
            content.set_margin_end(12)
            title_label = Gtk.Label()
            title_label.set_markup(f"<b>{GLib.markup_escape_text(label)}</b>")
            title_label.set_halign(Gtk.Align.START)
            content.append(title_label)
            if reason:
                status = Gtk.Label(label="Unavailable")
                status.set_halign(Gtk.Align.START)
                status.add_css_class("dim-label")
                content.append(status)
            list_row.set_child(content)
            list_row.set_activatable(True)
            list_row.set_selectable(True)
            self.listbox.append(list_row)

    def _row_selected(self, _listbox, row):
        if row is None:
            self.selected_value = None
            self.continue_button.set_sensitive(False)
            return
        data = self.rows[row.get_index()]
        self.selected_value = data["value"]
        self.detail_title.set_markup(
            f"<b>{GLib.markup_escape_text(data['label'])}</b>"
        )
        text = data["info"] or ""
        if data["reason"]:
            text = (text + "\n\n" if text else "") + f"Unavailable: {data['reason']}"
        elif not text:
            text = "Ready to select."
        self.detail_body.set_text(text)
        self.continue_button.set_sensitive(
            data["value"] is not None and data["reason"] is None
        )

    def _choose(self, _button):
        if self.selected_value is not None:
            self.on_choose(self.selected_value)
            self.close()


def product_rows(states):
    rows = []
    for product in CATALOG:
        attrs, reason = states.get(
            product.key, (None, "checking installer availability...")
        )
        if attrs is not None and not attrs:
            reason = "installer publishes no package outputs"
        info = product.description
        if product.variants:
            info += "\n\nInstaller variants: " + ", ".join(
                variant.label for variant in product.variants.values()
            )
        info += f"\n\nInstaller flake: {product.flake}"
        if attrs is not None and reason is None:
            info += f"\nAvailable package outputs: {', '.join(attrs)}"
        elif attrs is not None:
            info += "\nAvailable package outputs: none"
        rows.append((product.name, product.key, reason, info))
    return rows


def variant_rows(product, mode, states):
    attrs, reason = states.get(
        product.key, (None, "checking installer availability...")
    )
    if attrs is None:
        info = product.description
        return [
            (
                "No variants available",
                None,
                reason or "installer could not be evaluated",
                info,
            )
        ]
    variants = variants_for(product, mode, available_attrs=attrs)
    if not variants:
        return [
            (
                "No variants available",
                None,
                f"{product.name} publishes no {mode} output",
                product.description,
            )
        ]
    rows = []
    for variant in variants:
        attribute = getattr(variant, mode)
        info = variant.description
        info += (
            f"\n\nInstaller: {product.name} {mode}"
            f"\nPackage output: {attribute}"
            f"\nInstaller flake: {product.flake}"
        )
        rows.append((variant.label, variant.key, None, info))
    return rows


def device_rows(devices):
    rows = []
    for device in devices:
        size = f"{device.size / (1024 ** 3):.1f} GiB"
        label = f"{device.path}  {device.model}  {size}"
        info = (
            f"Device: {device.path}"
            f"\nModel: {device.model}"
            f"\nCapacity: {size}"
            f"\nTransport: {device.transport}"
            f"\nRemovable: {'yes' if device.removable else 'no'}"
            f"\nMounted: {'yes' if device.mounted else 'no'}"
            f"\nRead-only: {'yes' if device.read_only else 'no'}"
        )
        rows.append((label, device.path, device.reason, info))
    if not rows:
        rows.append(
            (
                "No USB devices detected",
                None,
                "connect a USB device and refresh",
                "No writable USB device is currently detected.",
            )
        )
    return rows


class ConfirmWindow(Adw.Window):
    def __init__(self, parent, title, body, confirm_label, on_confirm):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(460, 220)
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)
        label = Gtk.Label(label=body)
        label.set_wrap(True)
        label.set_selectable(True)
        box.append(label)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self.close())
        confirm = Gtk.Button(label=confirm_label)
        confirm.add_css_class("destructive-action")
        confirm.connect("clicked", lambda _b: self._confirm())
        buttons.append(cancel)
        buttons.append(confirm)
        box.append(buttons)
        toolbar.set_content(box)
        self.set_content(toolbar)
        self.on_confirm = on_confirm

    def _confirm(self):
        self.on_confirm()
        self.close()
