import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk

from ..core.devices import DeviceError, find_device, list_devices
from ..core.liveimg import (
    auto_layout,
    build_live_image_config,
    format_gib,
    validate_live_image_config,
)
from ..core.templates import get_template, template_choices


class LiveImageWizard(Adw.Window):
    def __init__(self, parent, title, initial, on_submit):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(860, 680)
        self.on_submit = on_submit
        self.controls = {}
        self.pages = []
        self.summary_list = None
        self.template_group = None

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(
            Adw.WindowTitle(title="Live image", subtitle="Configure the persistent USB image")
        )
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _button: self.close())
        self.back = Gtk.Button(label="Back")
        self.back.connect("clicked", self._back)
        self.next = Gtk.Button(label="Next")
        self.next.add_css_class("suggested-action")
        self.next.connect("clicked", self._next)
        header.pack_start(cancel)
        header.pack_end(self.next)
        header.pack_end(self.back)
        toolbar.add_top_bar(header)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.sidebar = Gtk.StackSidebar()
        self.sidebar.set_stack(self.stack)
        self.sidebar.set_size_request(180, -1)
        self.sidebar.add_css_class("navigation-sidebar")

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_vexpand(True)
        body.append(self.sidebar)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        body.append(self.stack)

        self.error = Gtk.Label()
        self.error.set_wrap(True)
        self.error.set_selectable(True)
        self.error.set_xalign(0)
        self.error.add_css_class("error")
        self.error.set_margin_top(8)
        self.error.set_margin_bottom(8)
        self.error.set_margin_start(14)
        self.error.set_margin_end(14)
        self.error.set_visible(False)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.append(body)
        content.append(self.error)
        toolbar.set_content(content)
        self.set_content(toolbar)

        self._build_pages(initial)
        self.stack.connect("notify::visible-child", self._page_changed)
        self._page_changed()

    def _page(self, name, title, description, keys):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(18)
        box.set_margin_bottom(18)
        box.set_margin_start(24)
        box.set_margin_end(24)
        group = Adw.PreferencesGroup()
        group.set_title(title)
        group.set_description(description)
        box.append(group)
        scrolled.set_child(box)
        self.stack.add_titled(scrolled, name, title)
        self.pages.append({"name": name, "title": title, "keys": set(keys), "group": group})
        return group

    def _review_page(self):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(18)
        box.set_margin_bottom(18)
        box.set_margin_start(24)
        box.set_margin_end(24)
        title = Gtk.Label()
        title.set_markup("<b>Review</b>")
        title.set_halign(Gtk.Align.START)
        box.append(title)
        description = Gtk.Label(
            label="Check the live image settings before building the image."
        )
        description.set_halign(Gtk.Align.START)
        description.set_wrap(True)
        description.add_css_class("dim-label")
        box.append(description)
        self.summary_list = Gtk.ListBox()
        self.summary_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.summary_list.add_css_class("boxed-list")
        box.append(self.summary_list)
        scrolled.set_child(box)
        self.stack.add_titled(scrolled, "review", "Review")
        self.pages.append({"name": "review", "title": "Review", "keys": set(), "group": None})

    def _choice(self, group, key, title, options, current):
        labels = [label for label, _value in options]
        values = [value for _label, value in options]
        if str(current) not in values:
            labels.append(str(current))
            values.append(str(current))
        row = Adw.ComboRow()
        row.set_title(title)
        row.set_model(Gtk.StringList.new(labels))
        row.set_selected(values.index(str(current)))
        try:
            row.set_enable_search(len(values) > 12)
        except Exception:
            pass
        group.add(row)
        self.controls[key] = ("choice", row, values)
        row.connect("notify::selected", self._choice_changed)
        return row

    def _entry(self, group, key, title, current, password=False):
        row_class = Adw.PasswordEntryRow if password else Adw.EntryRow
        row = row_class()
        row.set_title(title)
        row.set_text("" if current is None else str(current))
        try:
            row.set_show_apply_button(False)
        except Exception:
            pass
        group.add(row)
        self.controls[key] = ("entry", row, None)
        return row

    def _choice_changed(self, *_args):
        self._update_visibility()
        if "_auto_device" in self.controls:
            self._apply_auto_size()

    def _auto_options(self):
        options = [("Manual sizes", "")]
        try:
            devices = list_devices()
        except Exception:
            devices = []
        for device in devices:
            if device.transport != "usb" and not device.removable:
                continue
            size = f"{device.size / (1024 ** 3):.1f} GiB"
            options.append(
                (f"{device.path} · {device.model} · {size}", device.path)
            )
        return options

    def _apply_auto_size(self):
        if "_auto_device" not in self.controls:
            return
        path = self._control_value("_auto_device")
        if not path:
            return
        try:
            device = find_device(path)
            layout = auto_layout(device.size)
        except (DeviceError, Exception):
            return
        for key, value in (
            ("size", format_gib(layout.total)),
            ("rootSize", format_gib(layout.root)),
            ("homeSize", format_gib(layout.home)),
        ):
            if key in self.controls:
                self.controls[key][1].set_text(value)

    def _build_pages(self, initial):
        template_id = initial.get("template_id") or "mainline"

        group = self._page(
            "template",
            "Template",
            "Choose a desktop Ojuny template or a custom template repository for the live image.",
            {"template", "branch"},
        )
        self.template_group = group
        self._choice(
            group,
            "_template",
            "Template",
            template_choices(liveimg=True),
            template_id,
        )
        self._entry(group, "template", "Custom template repository", initial.get("template") or "")
        self._entry(group, "branch", "Template branch", initial.get("branch") or "")

        group = self._page(
            "account",
            "Account",
            "The account written into the image. The bundled template needs an account and password.",
            {"username", "fullname", "password", "hostname"},
        )
        self._entry(group, "username", "Account name", initial.get("username") or "user")
        self._entry(group, "fullname", "Full name", initial.get("fullname") or "Primary account")
        self._entry(group, "password", "Password", "", password=True)
        self._entry(group, "hostname", "Host name", initial.get("hostname") or "ojuny")

        group = self._page(
            "storage",
            "Storage",
            "Choose the USB layout. Automatic sizing reads the selected USB capacity and fills the size fields.",
            {"size", "rootSize", "homeSize", "autoDevice"},
        )
        self._choice(
            group,
            "_auto_device",
            "Auto-size from USB device",
            self._auto_options(),
            initial.get("autoDevice") or "",
        )
        self._entry(group, "size", "Total size", initial.get("size") or "32G")
        self._entry(group, "rootSize", "Root size", initial.get("rootSize") or "")
        self._entry(group, "homeSize", "Home size", initial.get("homeSize") or "")

        self._update_visibility()
        self._review_page()
        self._refresh_summary()

    def _control_value(self, key):
        kind, row, extra = self.controls[key]
        if kind == "choice":
            selected = row.get_selected()
            if selected < 0 or selected >= len(extra):
                return ""
            return extra[selected]
        if kind == "entry":
            return row.get_text()
        return None

    def _collect(self):
        result = {}
        for key in ("username", "fullname", "password", "hostname", "size", "rootSize", "homeSize"):
            if key in self.controls:
                result[key] = self._control_value(key)
        template_id = self._control_value("_template")
        template = get_template(template_id)
        if template_id == "mainline":
            result["template"] = ""
        elif template_id == "custom":
            result["template"] = (self._control_value("template") or "").strip()
        else:
            result["template"] = (template.flake if template else "") or ""
        result["branch"] = (
            (self._control_value("branch") or "").strip()
            if template_id != "mainline"
            else ""
        )
        auto_device = self._control_value("_auto_device")
        result["autoDevice"] = auto_device
        if auto_device:
            try:
                layout = auto_layout(find_device(auto_device).size)
                result["size"] = format_gib(layout.total)
                result["rootSize"] = format_gib(layout.root)
                result["homeSize"] = format_gib(layout.home)
            except (DeviceError, Exception):
                pass
        return result

    def _set_visible(self, key, visible):
        if key in self.controls:
            self.controls[key][1].set_visible(bool(visible))

    def _update_visibility(self):
        if "_template" not in self.controls:
            return
        template_id = self._control_value("_template")
        template = get_template(template_id)
        self._set_visible("template", template_id == "custom")
        self._set_visible("branch", template_id != "mainline")
        if self.template_group is not None and template is not None:
            description = template.description
            if not template.available:
                description += " This template is not available yet."
            elif template_id == "custom":
                description += " Enter the template flake repository and optional branch."
            self.template_group.set_description(description)

    def _page_by_name(self, name):
        for index, page in enumerate(self.pages):
            if page["name"] == name:
                return index, page
        return 0, self.pages[0]

    def _page_changed(self, *_args):
        if not self.pages:
            return
        name = self.stack.get_visible_child_name()
        index, page = self._page_by_name(name)
        self.back.set_sensitive(index > 0)
        self.next.set_label("Build" if index == len(self.pages) - 1 else "Next")
        if name == "review":
            self._refresh_summary()
        self.error.set_visible(False)

    def _show_error(self, message):
        self.error.set_text(message)
        self.error.set_visible(bool(message))

    def _back(self, _button):
        name = self.stack.get_visible_child_name()
        index, _page = self._page_by_name(name)
        if index > 0:
            self.stack.set_visible_child_name(self.pages[index - 1]["name"])

    def _validation_errors(self):
        values = self._collect()
        errors = validate_live_image_config(build_live_image_config(values))
        template_id = self._control_value("_template")
        template = get_template(template_id)
        if template is None:
            errors["template"] = "choose a template"
        elif not template.available:
            errors["template"] = f"{template.name} has no template yet"
        elif template_id == "custom" and not values.get("template"):
            errors["template"] = "a custom template repository is required"
        return values, errors

    def _next(self, _button):
        name = self.stack.get_visible_child_name()
        index, page = self._page_by_name(name)
        values, errors = self._validation_errors()
        if index == len(self.pages) - 1:
            if errors:
                self._show_error("; ".join(f"{key}: {value}" for key, value in errors.items()))
                return
            self.on_submit(values)
            self.close()
            return
        relevant = {key: value for key, value in errors.items() if key in page["keys"]}
        if relevant:
            self._show_error("; ".join(f"{key}: {value}" for key, value in relevant.items()))
            return
        self.stack.set_visible_child_name(self.pages[index + 1]["name"])

    def _refresh_summary(self):
        if self.summary_list is None:
            return
        while True:
            child = self.summary_list.get_first_child()
            if child is None:
                break
            self.summary_list.remove(child)
        values = self._collect()
        selected = get_template(self._control_value("_template"))
        template = selected.name if selected else "unknown"
        if values.get("template"):
            template += f" · {values['template']}"
        if values.get("branch"):
            template += f" ({values['branch']})"
        auto_device = values.get("autoDevice") or "manual sizes"
        items = [
            ("Template", template),
            (
                "Account",
                f"{values.get('username')} ({values.get('fullname')}) · host {values.get('hostname')}",
            ),
            (
                "Storage",
                f"total {values.get('size')} · root {values.get('rootSize') or 'auto'} · "
                f"home {values.get('homeSize') or 'auto'}",
            ),
            ("Auto-size device", auto_device),
        ]
        for title, subtitle in items:
            row = Adw.ActionRow()
            row.set_title(title)
            row.set_subtitle(str(subtitle))
            self.summary_list.append(row)
