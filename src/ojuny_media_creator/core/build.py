import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from .catalog import selected_attribute
from .liveimg import (
    build_live_image_config,
    compute_layout,
    layout_from_config,
    validate_live_image_config,
)
from .log import BuildCancelled, StreamRunner
from .paths import host_system, portable_store_root
from .settings import validate_unattended
from .unattended import (
    build_settings,
    hash_password,
    template_override,
    validate_values,
    write_settings_files,
)
from .availability import resolve_nix


class BuildError(RuntimeError):
    pass


def clear_portable_homeless():
    store = portable_store_root()
    if store is None:
        return
    target = store.parent.parent / "empty" / "homeless-shelter"
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)


def iso_build_argv(flake, attribute, system, out_link, nom="nom"):
    return [
        nom,
        "build",
        "--out-link",
        str(out_link),
        f"{flake}#packages.{system}.{attribute}",
        "--no-write-lock-file",
    ]


def unattended_build_argv(flake, attribute, system, out_link, settings_dir, values, nom="nom"):
    argv = [
        nom,
        "build",
        "--out-link",
        str(out_link),
        f"{flake}#packages.{system}.{attribute}",
        "--override-input",
        "settings",
        f"path:{settings_dir}",
        "--no-write-lock-file",
    ]
    override = template_override(flake, values)
    if override is not None:
        argv.extend(override)
    return argv


def deploytarget_argv(nixconnect, out_link):
    return [nixconnect, "build-iso", "--output", str(out_link)]


def liveimg_build_argv(liveimg, config, layout, artifact, system, hashed_password):
    argv = [liveimg, "build", "--output", str(artifact), "--system", system]
    if config.get("template"):
        argv.extend(["--template", config["template"]])
    if config.get("branch"):
        argv.extend(["--branch", config["branch"]])
    if hashed_password:
        argv.extend(
            [
                "--username",
                config["username"],
                "--hashed-password",
                hashed_password,
            ]
        )
        if config.get("fullname"):
            argv.extend(["--fullname", config["fullname"]])
    if config.get("hostname"):
        argv.extend(["--hostname", config["hostname"]])
    if config.get("size"):
        size = config["size"]
        argv.extend(["--size", size])
        try:
            default_layout = compute_layout(size)
        except Exception:
            default_layout = None
        if layout != default_layout:
            if config.get("rootSize"):
                argv.extend(["--root-size", config["rootSize"]])
            if config.get("homeSize"):
                argv.extend(["--home-size", config["homeSize"]])
    else:
        if config.get("rootSize"):
            argv.extend(["--root-size", config["rootSize"]])
        if config.get("homeSize"):
            argv.extend(["--home-size", config["homeSize"]])
    return argv


def resolve_iso(out_link):
    link = Path(out_link)
    if not link.exists():
        raise BuildError(f"build produced no output link: {link}")
    target = link.resolve()
    candidates = sorted(target.glob("iso/*.iso"))
    if not candidates:
        candidates = sorted(target.rglob("*.iso"))
    if not candidates:
        raise BuildError(f"no ISO found under {target}")
    return candidates[0]


class BuildEngine:
    def __init__(
        self,
        cache,
        runner=None,
        nom=None,
        nix=None,
        nixconnect=None,
        system=None,
        liveimg=None,
    ):
        self.cache = cache
        self.runner = runner or StreamRunner()
        self.nom = nom or os.environ.get("OJUNY_NOM") or "nom"
        self.nix = nix or resolve_nix() or "nix"
        self.nixconnect = nixconnect or os.environ.get("OJUNY_NIXCONNECT") or "nixconnect"
        self.system = system or host_system()
        self.liveimg = (
            liveimg
            or os.environ.get("OJUNY_LIVEIMG")
            or shutil.which("ojuny-liveimg")
            or "ojuny-liveimg"
        )

    def _run(self, argv, on_output=None, cancel_event=None, cwd=None):
        clear_portable_homeless()
        return self.runner.run(argv, on_output=on_output, cancel_event=cancel_event, cwd=cwd)

    def collect_garbage(self, on_output=None, cancel_event=None):
        self._run([self.nix, "store", "gc"], on_output=on_output, cancel_event=cancel_event)

    def build_attended(self, product, variant, on_output=None, cancel_event=None):
        attribute = selected_attribute(product, variant, "attended")
        with tempfile.TemporaryDirectory(prefix="ojuny-media-") as tmp:
            out_link = Path(tmp) / "iso-out"
            argv = iso_build_argv(
                product.flake, attribute, self.system, out_link, nom=self.nom
            )
            self._run(argv, on_output=on_output, cancel_event=cancel_event)
            iso = resolve_iso(out_link)
            return self.cache.add(
                "iso",
                iso,
                product=product.key,
                variant=variant.key,
                name=f"{product.key}-iso-{variant.key}",
            )

    def build_unattended(self, product, variant, values, on_output=None, cancel_event=None):
        if not product.unattended_schema:
            raise BuildError(f"{product.name} has no unattended schema")
        attribute = selected_attribute(product, variant, "unattended")
        errors = validate_values(values)
        if errors:
            raise BuildError("invalid unattended settings: " + ", ".join(errors))
        settings = build_settings(values)
        errors = validate_unattended(settings)
        if errors:
            raise BuildError("invalid unattended settings: " + ", ".join(errors))
        with tempfile.TemporaryDirectory(prefix="ojuny-media-") as tmp:
            settings_dir = write_settings_files(Path(tmp) / "settings", settings)
            out_link = Path(tmp) / "iso-out"
            argv = unattended_build_argv(
                product.flake,
                attribute,
                self.system,
                out_link,
                settings_dir,
                values,
                nom=self.nom,
            )
            self._run(argv, on_output=on_output, cancel_event=cancel_event)
            iso = resolve_iso(out_link)
            return self.cache.add(
                "iso",
                iso,
                product=product.key,
                variant=variant.key,
                name=f"{product.key}-unattended-{variant.key}",
            )

    def build_deploytarget(self, on_output=None, cancel_event=None):
        with tempfile.TemporaryDirectory(prefix="ojuny-media-") as tmp:
            out_link = Path(tmp) / "deploy-target-iso"
            argv = deploytarget_argv(self.nixconnect, out_link)
            result = self._run(argv, on_output=on_output, cancel_event=cancel_event)
            lines = [line.strip() for line in result.output.splitlines() if line.strip()]
            if not lines:
                raise BuildError("nixconnect build-iso returned no job id")
            job_id = lines[0].split()[0]
            if on_output:
                on_output(f"\nWaiting for nix-connect job {job_id}...\n")
            last_state = None
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    try:
                        self.runner.run_capture([self.nixconnect, "cancel", job_id])
                    except Exception:
                        pass
                    raise BuildCancelled("build cancelled")
                try:
                    payload = self.runner.run_capture(
                        [self.nixconnect, "job", job_id]
                    )
                    job = json.loads(payload)
                except (OSError, subprocess.CalledProcessError, ValueError, json.JSONDecodeError) as error:
                    raise BuildError(f"could not read nix-connect job {job_id}: {error}") from error
                state = str(job.get("state") or "")
                if state != last_state and on_output:
                    on_output(f"job {job_id}: {state}\n")
                last_state = state
                if state == "succeeded":
                    break
                if state in ("failed", "cancelled", "interrupted", "rolled_back"):
                    message = job.get("error") or f"nix-connect job ended in {state}"
                    raise BuildError(message)
                time.sleep(1)
            iso = resolve_iso(out_link)
            return self.cache.add(
                "deploytarget",
                iso,
                product="nix-connect",
                variant="deploytarget",
                name="deploytarget",
            )

    def build_liveimg(self, values, on_output=None, cancel_event=None):
        config = build_live_image_config(values)
        errors = validate_live_image_config(config)
        if errors:
            raise BuildError("invalid live image settings: " + ", ".join(errors))
        layout = layout_from_config(config)
        hashed = None
        if config.get("username") and config.get("password"):
            hashed = hash_password(config["password"])
        pending = self.cache.artifacts / f"pending-{uuid.uuid4().hex}"
        pending.mkdir(parents=True, exist_ok=True)
        artifact = pending / "image.img"
        argv = liveimg_build_argv(
            self.liveimg,
            config,
            layout,
            artifact,
            self.system,
            hashed,
        )
        try:
            self._run(argv, on_output=on_output, cancel_event=cancel_event)
            if not artifact.exists():
                raise BuildError(
                    f"ojuny-liveimg build did not create the expected image: {artifact}"
                )
        except Exception:
            shutil.rmtree(pending, ignore_errors=True)
            raise
        return self.cache.add(
            "liveimg",
            artifact,
            product="ojuny",
            variant="liveimg",
            layout=layout.as_dict(),
            owned=True,
            name="ojuny-liveimg",
        )
