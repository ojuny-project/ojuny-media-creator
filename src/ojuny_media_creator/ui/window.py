import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk

from ..core.artifacts import ArtifactError, detect_kind
from ..core.availability import AvailabilityService, resolve_nix
from ..core.build import BuildEngine, BuildError
from ..core.cache import CacheStore
from ..core.catalog import CATALOG, PRODUCTS_BY_KEY
from ..core.devices import DeviceError, find_device, writable_devices
from ..core.liveimg import LIVEIMG_FIELDS
from ..core.log import BuildCancelled
from ..core.settings import default_unattended
from ..core.write import BrokerClient, WriteError
from .build_section import BuildSection
from .dialogs import ChoiceWindow, ConfirmWindow, device_rows, product_rows, variant_rows
from .liveimg_wizard import LiveImageWizard
from .log_view import LogView
from .wizard import UnattendedWizard
from .write_section import WriteSection


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application)
        self.set_title("Ojuny Media Creator")
        self.set_default_size(980, 760)
        self.cache = CacheStore()
        self.availability = AvailabilityService()
        self.product_states = {}
        self.availability_loading = False
        self.availability_waiters = []
        for product in CATALOG:
            cached = self.availability.cache.get(product.flake, self.availability.system)
            if cached is not None:
                self.product_states[product.key] = (cached, None)
        self.engine = BuildEngine(self.cache)
        self.write_client = BrokerClient()
        self.current_cancel = None
        self.busy = False
        self.log_view = LogView()
        self.engine.runner.pty_size = self._log_pty_size
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_vexpand(True)
        root.set_hexpand(True)
        self.build_section = BuildSection(
            self.on_attended,
            self.on_unattended,
            self.on_deploytarget,
            self.on_liveimg,
        )
        self.write_section = WriteSection(
            self.on_write,
            self.on_delete,
            self.on_clear,
            self.refresh,
            self.on_open_folder,
            self.on_clean_store,
        )
        self.paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.paned.set_vexpand(True)
        self.paned.set_hexpand(True)
        self.paned.set_wide_handle(True)
        self.paned.set_resize_start_child(True)
        self.paned.set_resize_end_child(True)
        self.paned.set_shrink_start_child(False)
        self.paned.set_shrink_end_child(False)
        self.paned.add_css_class("log-paned")
        self.paned.set_start_child(self.write_section)
        self.paned.set_end_child(self.log_view)
        self.paned.set_position(340)
        root.append(self.build_section)
        root.append(Gtk.Separator())
        root.append(self.paned)
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Ojuny Media Creator"))
        try:
            header.set_decoration_layout(":minimize,maximize,close")
        except Exception:
            pass
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(root)
        self.set_content(toolbar)
        self.connect("close-request", self._close)
        self.refresh()
        self.update_actions()
        self.ensure_availability(lambda: None)

    def _log_pty_size(self):
        terminal = self.log_view.terminal
        if terminal is not None:
            cols = terminal.get_column_count()
            rows = terminal.get_row_count()
            if cols > 0 and rows > 0:
                return cols, rows
        return 100, 30

    def _close(self, _window):
        self.write_client.close()
        return False

    def update_actions(self):
        has_nix = bool(resolve_nix())
        has_nixconnect = shutil.which("nixconnect") is not None
        reasons = {}
        if not has_nix:
            reasons.update(
                {
                    "attended": "Nix is not available",
                    "unattended": "Nix is not available",
                    "deploytarget": "Nix is not available",
                    "liveimg": "Nix is not available",
                }
            )
        elif not has_nixconnect:
            reasons["deploytarget"] = "nixconnect is not installed"
        self.build_section.set_enabled(
            attended=has_nix,
            unattended=has_nix,
            deploytarget=has_nix and has_nixconnect,
            liveimg=has_nix,
            reasons=reasons,
        )

    def refresh(self):
        self.write_section.set_entries(self.cache.scan())
        self.update_actions()

    def append_log(self, text):
        GLib.idle_add(self.log_view.feed, text)

    def show_message(self, title, body):
        ConfirmWindow(self, title, body, "Close", lambda: None).present()

    def show_error(self, title, error):
        self.show_message(title, str(error))

    def ensure_availability(self, callback):
        if all(product.key in self.product_states for product in CATALOG):
            callback()
            return
        self.availability_waiters.append(callback)
        if self.availability_loading:
            return
        self.availability_loading = True
        self.append_log("Checking installer availability...\n")

        def load():
            states = {}
            for product in CATALOG:
                if product.key in self.product_states:
                    continue
                states[product.key] = self.availability.product_state(product)
            GLib.idle_add(self._availability_ready, states)

        threading.Thread(target=load, daemon=True).start()

    def _availability_ready(self, states):
        self.product_states.update(states)
        self.availability_loading = False
        waiters = self.availability_waiters
        self.availability_waiters = []
        for callback in waiters:
            callback()
        return False

    def choose_product(self, mode, on_choice):
        def show():
            rows = product_rows(self.product_states)
            ChoiceWindow(self, f"Choose product for {mode}", rows, on_choice).present()

        self.ensure_availability(show)

    def choose_variant(self, product, mode, on_choice):
        rows = variant_rows(product, mode, self.product_states)
        ChoiceWindow(self, f"{product.name} {mode} installers", rows, on_choice).present()

    def on_attended(self):
        def after_product(key):
            if key is None:
                return
            product = PRODUCTS_BY_KEY[key]
            self.choose_variant(
                product,
                "attended",
                lambda variant_key: self.start_attended(product, product.variants[variant_key]),
            )

        self.choose_product("attended", after_product)

    def start_attended(self, product, variant):
        def work(on_output, cancel):
            return self.engine.build_attended(product, variant, on_output=on_output, cancel_event=cancel)

        self.start_build(f"Attended {product.name} {variant.label}", work)

    def on_unattended(self):
        def show_variant():
            product = PRODUCTS_BY_KEY["ojuny"]
            self.choose_variant(
                product,
                "unattended",
                lambda variant_key: self.open_unattended(
                    product, product.variants[variant_key]
                ),
            )

        self.ensure_availability(show_variant)

    def open_unattended(self, product, variant):
        initial = default_unattended()
        initial["template"] = ""
        initial["template_id"] = "mainline"

        def on_submit(values):
            def work(on_output, cancel):
                return self.engine.build_unattended(
                    product, variant, values, on_output=on_output, cancel_event=cancel
                )
            self.start_build(f"Unattended {product.name} {variant.label}", work)

        window = UnattendedWizard(
            self,
            f"Unattended {product.name} {variant.label}",
            initial,
            on_submit,
        )
        window.present()

    def on_deploytarget(self):
        def work(on_output, cancel):
            return self.engine.build_deploytarget(on_output=on_output, cancel_event=cancel)

        self.start_build("nix-connect deploytarget", work)

    def on_liveimg(self):
        initial = {key: default for key, _, _, default in LIVEIMG_FIELDS}

        def on_submit(values):
            def work(on_output, cancel):
                return self.engine.build_liveimg(values, on_output=on_output, cancel_event=cancel)
            self.start_build("Live image", work)

        window = LiveImageWizard(self, "Live image", initial, on_submit)
        window.present()

    def start_build(self, label, work):
        if self.busy:
            self.show_message("Busy", "A build or write is already running.")
            return
        self.busy = True
        self.build_section.set_enabled(False, False, False, False)
        self.write_section.set_sensitive(False)
        self.log_view.clear()
        self.append_log(f"== {label} ==\n")
        cancel = threading.Event()
        self.current_cancel = cancel

        def thread():
            try:
                entry = work(lambda text: self.append_log(text), cancel)
            except BuildCancelled:
                GLib.idle_add(self._finish_build, None, "Build cancelled")
            except (BuildError, Exception) as error:
                GLib.idle_add(self._finish_build, None, str(error))
            else:
                GLib.idle_add(self._finish_build, entry, None)

        threading.Thread(target=thread, daemon=True).start()

    def _finish_build(self, entry, error):
        self.busy = False
        self.current_cancel = None
        self.write_section.set_sensitive(True)
        self.update_actions()
        if error:
            self.append_log(f"\nERROR: {error}\n")
            self.show_error("Build failed", error)
        elif entry is not None:
            self.append_log(f"\nCreated {entry.filename}\n")
        self.refresh()
        return False

    def on_open_folder(self, entry):
        from pathlib import Path

        folder = Path(entry.artifact).parent
        if not folder.exists():
            self.show_error("Open folder failed", f"folder does not exist: {folder}")
            return
        launcher = shutil.which("xdg-open")
        if launcher:
            try:
                subprocess.Popen(
                    [launcher, str(folder)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return
            except OSError as error:
                self.show_error("Open folder failed", error)
                return
        try:
            from gi.repository import Gio

            Gio.AppInfo.launch_default_for_uri(folder.as_uri(), None)
        except Exception as error:
            self.show_error("Open folder failed", error)

    def on_delete(self, entry):
        def confirm():
            try:
                self.cache.delete(entry)
            except Exception as error:
                self.show_error("Delete failed", error)
            self.refresh()

        ConfirmWindow(
            self,
            "Delete cached media",
            f"Remove {entry.filename} from the cache?",
            "Delete",
            confirm,
        ).present()

    def on_clear(self):
        def confirm():
            try:
                self.cache.clear()
            except Exception as error:
                self.show_error("Clear failed", error)
            self.refresh()

        ConfirmWindow(
            self,
            "Clear cached media",
            "Remove every entry from the cache? Nix store paths are not deleted.",
            "Clear list",
            confirm,
        ).present()

    def on_clean_store(self):
        def confirm():
            try:
                self.cache.clear()
            except Exception as error:
                self.show_error("Clean store failed", error)
                return
            self.start_clean_store()

        ConfirmWindow(
            self,
            "Clean build store",
            "Clear every cached media entry and delete unused Nix store paths? "
            "This frees disk space; cached images will need rebuilding.",
            "Clean store",
            confirm,
        ).present()

    def start_clean_store(self):
        if self.busy:
            self.show_message("Busy", "A build or write is already running.")
            return
        self.busy = True
        self.build_section.set_enabled(False, False, False, False)
        self.write_section.set_sensitive(False)
        self.log_view.clear()
        self.append_log("== Cleaning Nix store ==\n")
        cancel = threading.Event()
        self.current_cancel = cancel

        def thread():
            try:
                self.engine.collect_garbage(
                    on_output=lambda text: self.append_log(text),
                    cancel_event=cancel,
                )
            except BuildCancelled:
                GLib.idle_add(self._finish_clean, "Store cleanup cancelled")
            except Exception as error:
                GLib.idle_add(self._finish_clean, str(error))
            else:
                GLib.idle_add(self._finish_clean, None)

        threading.Thread(target=thread, daemon=True).start()

    def _finish_clean(self, error):
        self.busy = False
        self.current_cancel = None
        self.write_section.set_sensitive(True)
        self.update_actions()
        if error:
            self.append_log(f"\nERROR: {error}\n")
            self.show_error("Clean store failed", error)
        else:
            self.append_log("\nStore cleanup complete.\n")
        self.refresh()
        return False

    def on_write(self, entry):
        try:
            kind = detect_kind(entry.artifact, recorded_kind=entry.kind)
            devices = writable_devices()
            if kind == "liveimg" and not entry.layout:
                raise ArtifactError("live image entry has no saved layout")
        except (ArtifactError, DeviceError, Exception) as error:
            self.show_error("Write unavailable", error)
            return
        rows = device_rows(devices)

        def choose(path):
            if path is None:
                return
            device = find_device(path)
            if entry.size and device.size < entry.size:
                self.show_error("Write unavailable", f"{path} is smaller than the artifact")
                return
            if kind == "liveimg":
                required = max(
                    entry.layout.get("total", 0),
                    entry.layout.get("root", 0) + entry.layout.get("home", 0),
                )
                if device.size < required:
                    self.show_error("Write unavailable", f"{path} is too small for this live image")
                    return

            def confirm():
                self.start_write(entry, device.path, kind)

            body = (
                f"Write {entry.filename} to {device.path} ({device.model}, "
                f"{device.size / (1024 ** 3):.1f} GiB)?\n\nAll data on the device will be destroyed."
            )
            ConfirmWindow(self, "Confirm USB write", body, "Write", confirm).present()

        ChoiceWindow(self, "Choose USB device", rows, choose).present()

    def start_write(self, entry, device, kind):
        if self.busy:
            self.show_message("Busy", "A build or write is already running.")
            return
        self.busy = True
        self.build_section.set_enabled(False, False, False, False)
        self.log_view.clear()
        self.append_log(f"== Writing {entry.filename} to {device} ==\n")

        def on_event(event):
            if event.get("type") == "log":
                self.append_log(event.get("line", "") + "\n")

        def thread():
            try:
                if kind == "liveimg":
                    self.write_client.write_liveimg(
                        entry.artifact, device, entry.layout, on_event=on_event
                    )
                else:
                    self.write_client.write_iso(entry.artifact, device, on_event=on_event)
            except WriteError as error:
                GLib.idle_add(self._finish_write, str(error))
            except Exception as error:
                GLib.idle_add(self._finish_write, str(error))
            else:
                GLib.idle_add(self._finish_write, None)

        threading.Thread(target=thread, daemon=True).start()

    def _finish_write(self, error):
        self.busy = False
        self.update_actions()
        if error:
            self.append_log(f"\nERROR: {error}\n")
            self.show_error("Write failed", error)
        else:
            self.append_log("\nWrite complete.\n")
        self.refresh()
        return False


def run():
    app = Adw.Application(application_id="org.ojuny.MediaCreator")
    app.connect("activate", lambda application: MainWindow(application).present())
    return app.run(None)


def main(argv=None):
    return run()
