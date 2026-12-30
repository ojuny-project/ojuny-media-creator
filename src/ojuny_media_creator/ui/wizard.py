import zoneinfo

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk

from ..core.settings import default_unattended, get_value, set_value
from ..core.templates import get_template, template_choices
from ..core.unattended import validate_values


def _timezone_choices():
    try:
        zones = sorted(zoneinfo.available_timezones())
    except Exception:
        zones = []
    if len(zones) < 5:
        zones = [
            "UTC",
            "Europe/London",
            "Europe/Berlin",
            "Europe/Paris",
            "America/New_York",
            "America/Chicago",
            "America/Los_Angeles",
            "Asia/Tokyo",
            "Australia/Sydney",
        ]
    if "UTC" not in zones:
        zones.insert(0, "UTC")
    return zones


LOCALE_CHOICES = [
    "en_US.UTF-8",
    "en_GB.UTF-8",
    "de_DE.UTF-8",
    "fr_FR.UTF-8",
    "es_ES.UTF-8",
    "it_IT.UTF-8",
    "pt_PT.UTF-8",
    "nl_NL.UTF-8",
    "pl_PL.UTF-8",
    "sv_SE.UTF-8",
    "C.UTF-8",
    "C",
]

KEYMAP_CHOICES = [
    "us",
    "gb",
    "de",
    "fr",
    "es",
    "it",
    "pt",
    "nl",
    "dk",
    "se",
    "no",
    "fi",
    "pl",
    "cz",
    "sk",
    "hu",
    "ru",
    "tr",
    "br",
    "abnt2",
    "dvorak",
    "colemak",
]

SWAP_CHOICES = ["0", "4G", "8G", "16G", "32G"]


class UnattendedWizard(Adw.Window):
    def __init__(self, parent, title, initial, on_submit):
        super().__init__()
        self.set_title(title)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(900, 720)
        self.on_submit = on_submit
        self.controls = {}
        self.pages = []
        self.summary_group = None
        self.summary_list = None
        self.template_group = None

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        title_widget = Adw.WindowTitle(title="Unattended installer", subtitle="Configure the image")
        header.set_title_widget(title_widget)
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
        self.sidebar.set_size_request(190, -1)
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
        self._update_visibility()
        self._page_changed()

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
        row.connect("notify::selected", lambda *_args: self._update_visibility())
        return row

    def _entry(self, group, key, title, current, password=False):
        if password:
            row_class = getattr(Adw, "PasswordEntryRow", Adw.EntryRow)
        else:
            row_class = Adw.EntryRow
        row = row_class()
        row.set_title(title)
        if password and row_class is Adw.EntryRow:
            try:
                row.set_visibility(False)
            except Exception:
                pass
        row.set_text("" if current is None else str(current))
        try:
            row.set_show_apply_button(False)
        except Exception:
            pass
        group.add(row)
        self.controls[key] = ("entry", row, None)
        return row

    def _switch(self, group, key, title, subtitle, current):
        row = Adw.SwitchRow()
        row.set_title(title)
        row.set_subtitle(subtitle)
        row.set_active(bool(current))
        group.add(row)
        self.controls[key] = ("switch", row, None)
        row.connect("notify::active", lambda *_args: self._update_visibility())
        return row

    def _textview(self, group, key, title, subtitle, current):
        row = Adw.ExpanderRow()
        row.set_title(title)
        row.set_subtitle(subtitle)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_min_content_height(100)
        scrolled.set_size_request(-1, 100)
        view = Gtk.TextView()
        view.set_monospace(True)
        if isinstance(current, list):
            view.get_buffer().set_text("\n".join(str(item) for item in current))
        elif current:
            view.get_buffer().set_text(str(current))
        scrolled.set_child(view)
        row.add_row(scrolled)
        row.set_expanded(True)
        group.add(row)
        self.controls[key] = ("textview", row, view)
        return row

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

    def _build_pages(self, initial):
        values = default_unattended()
        for key, value in initial.items():
            if key != "template":
                set_value(values, key, value)
        template_id = initial.get("template_id") or "mainline"

        group = self._page(
            "template",
            "Template",
            "Choose the Ojuny base template or a custom template repository to install.",
            {"template", "templateBranch"},
        )
        self.template_group = group
        self._choice(
            group,
            "_template",
            "Base template",
            template_choices(liveimg=False),
            template_id,
        )
        self._entry(group, "template", "Custom template repository", initial.get("template") or "")
        self._entry(group, "templateBranch", "Template branch", initial.get("templateBranch") or "")

        group = self._page(
            "account",
            "Account",
            "The primary account created by the installer.",
            {"username", "fullName", "password", "shell", "sshKeys"},
        )
        self._entry(group, "username", "Account name", values["username"])
        self._entry(group, "fullName", "Full name", values["fullName"])
        self._entry(group, "password", "Account password", "", password=True)
        self._choice(
            group,
            "shell",
            "Login shell",
            [("Template default", ""), ("zsh", "zsh"), ("bash", "bash"), ("fish", "fish")],
            values.get("shell") or "",
        )
        self._textview(
            group,
            "sshKeys",
            "SSH public keys",
            "One public key per line. Optional.",
            values.get("sshKeys") or [],
        )

        group = self._page(
            "locale",
            "Locale and keyboard",
            "Timezone, locale and console keymap written to the target.",
            {"timezone", "locale", "keymap"},
        )
        self._choice(
            group,
            "timezone",
            "Timezone",
            [(zone, zone) for zone in _timezone_choices()],
            values.get("timezone") or "UTC",
        )
        self._choice(
            group,
            "locale",
            "Locale",
            [(locale, locale) for locale in LOCALE_CHOICES],
            values.get("locale") or "en_US.UTF-8",
        )
        self._choice(
            group,
            "keymap",
            "Console keymap",
            [(keymap, keymap) for keymap in KEYMAP_CHOICES],
            values.get("keymap") or "us",
        )

        group = self._page(
            "target",
            "Target disk and storage",
            "Where the unattended installer writes the system. Automatic detection chooses a disk at boot.",
            {
                "disk",
                "diskMode",
                "diskPath",
                "firmware",
                "swapSize",
                "encryption.enable",
                "encryption.passphrase",
            },
        )
        disk = str(values.get("disk") or "auto")
        disk_mode = "auto" if disk == "auto" else "manual"
        self._choice(
            group,
            "_disk_mode",
            "Target disk",
            [("Detect automatically at boot", "auto"), ("Use a fixed device path", "manual")],
            disk_mode,
        )
        self._entry(group, "_disk_path", "Device path", "" if disk_mode == "auto" else disk)
        self._choice(
            group,
            "firmware",
            "Firmware",
            [("Auto detect", "auto"), ("UEFI / EFI", "efi"), ("BIOS / legacy", "bios")],
            values.get("firmware") or "auto",
        )
        swap = str(values.get("swapSize") or "0")
        swap_options = [(f"{size} swap" if size != "0" else "No swap", size) for size in SWAP_CHOICES]
        self._choice(group, "swapSize", "Swap size", swap_options, swap)
        self._switch(
            group,
            "encryption.enable",
            "Encrypt the root partition",
            "LUKS2 root encryption. The passphrase is prompted at boot.",
            values.get("encryption", {}).get("enable", False),
        )
        self._entry(
            group,
            "encryption.passphrase",
            "Root encryption passphrase",
            values.get("encryption", {}).get("passphrase") or "",
            password=True,
        )

        group = self._page(
            "home",
            "Home drive",
            "Optionally place /home on a second disk or an existing partition.",
            {
                "home.mode",
                "home.disk",
                "home.partition",
                "home.filesystem",
                "home.encrypt",
                "home.passphrase",
            },
        )
        home = values.get("home") or {}
        self._choice(
            group,
            "home.mode",
            "Home drive mode",
            [
                ("Keep /home on the root disk", "none"),
                ("Reformat a second disk", "reformat"),
                ("Use an existing partition", "existing"),
            ],
            home.get("mode") or "none",
        )
        self._entry(group, "home.disk", "Home disk", home.get("disk") or "")
        self._entry(group, "home.partition", "Home partition", home.get("partition") or "")
        self._choice(
            group,
            "home.filesystem",
            "Home filesystem",
            [(item, item) for item in ("ext4", "btrfs", "xfs", "f2fs")],
            home.get("filesystem") or "ext4",
        )
        self._switch(
            group,
            "home.encrypt",
            "Encrypt the home drive",
            "LUKS2 for a reformatted home disk.",
            home.get("encrypt", False),
        )
        self._entry(
            group,
            "home.passphrase",
            "Home encryption passphrase",
            home.get("passphrase") or "",
            password=True,
        )

        group = self._page(
            "advanced",
            "Advanced",
            "Repository path and unattended installer behavior.",
            {"cloneRelative", "stateVersion", "confirmSeconds", "finalAction"},
        )
        self._entry(group, "cloneRelative", "Template path in home", values.get("cloneRelative") or "")
        self._entry(group, "stateVersion", "State version", values.get("stateVersion") or "")
        self._entry(group, "confirmSeconds", "Confirmation seconds", values.get("confirmSeconds", 10))
        self._choice(
            group,
            "finalAction",
            "Final action",
            [("Reboot", "reboot"), ("Power off", "poweroff")],
            values.get("finalAction") or "reboot",
        )

        self._review_page()
        self._refresh_summary()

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
        description = Gtk.Label(label="Check the unattended settings before building the ISO.")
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

    def _control_value(self, key):
        kind, row, extra = self.controls[key]
        if kind == "choice":
            selected = row.get_selected()
            if selected < 0 or selected >= len(extra):
                return ""
            return extra[selected]
        if kind == "switch":
            return row.get_active()
        if kind == "entry":
            return row.get_text()
        if kind == "textview":
            buffer = extra.get_buffer()
            start, end = buffer.get_bounds()
            return buffer.get_text(start, end, True)
        return None

    def _collect(self):
        result = {}
        for key in self.controls:
            if key in (
                "_disk_mode",
                "_disk_path",
                "_template",
                "template",
                "templateBranch",
            ):
                continue
            set_value(result, key, self._control_value(key))
        template_id = self._control_value("_template")
        template = get_template(template_id)
        if template_id == "mainline":
            result["mode"] = "bundled"
            result["template"] = ""
        else:
            result["mode"] = "custom"
            if template_id == "custom":
                result["template"] = (self._control_value("template") or "").strip()
            else:
                result["template"] = (template.flake if template else "") or ""
        result["templateBranch"] = "main" if template_id != "mainline" else ""
        disk_mode = self._control_value("_disk_mode")
        if disk_mode == "manual":
            result["disk"] = (self._control_value("_disk_path") or "").strip()
        else:
            result["disk"] = "auto"
        return result

    def _set_visible(self, key, visible):
        if key in self.controls:
            self.controls[key][1].set_visible(bool(visible))

    def _update_visibility(self):
        if not self.controls:
            return
        template_id = self._control_value("_template")
        template = get_template(template_id)
        self._set_visible("template", template_id == "custom")
        self._set_visible("templateBranch", False)
        if self.template_group is not None and template is not None:
            description = template.description
            if not template.available:
                description += " This template is not available yet."
            elif template_id == "custom":
                description += " Enter the template flake repository and optional branch."
            self.template_group.set_description(description)
        self._set_visible("_disk_path", self._control_value("_disk_mode") == "manual")
        self._set_visible("encryption.passphrase", bool(self._control_value("encryption.enable")))
        home_mode = self._control_value("home.mode")
        self._set_visible("home.disk", home_mode == "reformat")
        self._set_visible("home.filesystem", home_mode == "reformat")
        self._set_visible("home.encrypt", home_mode == "reformat")
        self._set_visible("home.partition", home_mode == "existing")
        home_passphrase = (
            (home_mode == "reformat" and bool(self._control_value("home.encrypt")))
            or home_mode == "existing"
        )
        self._set_visible("home.passphrase", home_passphrase)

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
        errors = validate_values(values)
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
        get = lambda key: get_value(values, key)
        template = get_template(self._control_value("_template"))
        template_name = template.name if template else "unknown"
        if get("template"):
            template_name += f" · {get('template')}"
        items = [
            ("Template", template_name),
            (
                "Account",
                f"{get('username')} ({get('fullName')}) · shell {get('shell') or 'template default'}",
            ),
            (
                "Locale",
                f"{get('timezone')} · {get('locale')} · keymap {get('keymap')}",
            ),
            (
                "Target",
                f"disk {get('disk')} · firmware {get('firmware')} · swap {get('swapSize')} · "
                f"root encryption {'on' if get('encryption.enable') else 'off'}",
            ),
        ]
        home_mode = get("home.mode")
        if home_mode == "reformat":
            home_summary = (
                f"reformat {get('home.disk')} · {get('home.filesystem')} · "
                f"encryption {'on' if get('home.encrypt') else 'off'}"
            )
        elif home_mode == "existing":
            home_summary = f"existing {get('home.partition')}"
        else:
            home_summary = "none"
        items.append(("Home", home_summary))
        items.append(
            (
                "Advanced",
                f"state {get('stateVersion')} · confirm {get('confirmSeconds')}s · {get('finalAction')}",
            )
        )
        for title, subtitle in items:
            row = Adw.ActionRow()
            row.set_title(title)
            row.set_subtitle(str(subtitle))
            self.summary_list.append(row)
