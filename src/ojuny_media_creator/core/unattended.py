import json
import os
import subprocess
from pathlib import Path

from .settings import (
    default_unattended,
    set_value,
    validate_unattended,
)

SETTINGS_FLAKE = """{
  outputs = _: {
    settings = builtins.fromJSON (builtins.readFile ./settings.json);
  };
}
"""


def hash_password(password, runner=None):
    argv = ["mkpasswd", "-m", "yescrypt", "--", password]
    run = runner or subprocess.run
    try:
        result = run(argv, text=True, capture_output=True, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        result = run(["mkpasswd", "-m", "sha-512", "--", password], text=True, capture_output=True, check=True)
        return result.stdout.strip()


def raw_settings(values):
    settings = default_unattended()
    for key, value in values.items():
        if key in ("template", "password", "diskMode", "diskPath"):
            continue
        set_value(settings, key, value)
    ssh_keys = values.get("sshKeys")
    if isinstance(ssh_keys, str):
        settings["sshKeys"] = [line.strip() for line in ssh_keys.splitlines() if line.strip()]
    elif isinstance(ssh_keys, list):
        settings["sshKeys"] = [line.strip() for line in ssh_keys if line.strip()]
    try:
        settings["confirmSeconds"] = int(settings.get("confirmSeconds", 10))
    except (TypeError, ValueError):
        pass
    for key in ("templateBranch",):
        if settings.get(key) == "":
            settings[key] = None
    return settings


def build_settings(values, runner=None):
    settings = raw_settings(values)
    password = values.get("password")
    if password:
        settings["hashedPassword"] = hash_password(password, runner=runner)
    elif settings.get("mode") == "bundled" and not settings.get("hashedPassword"):
        settings["hashedPassword"] = "!"
    return settings


def write_settings_files(root, settings):
    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    settings_path = directory / "settings.json"
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    os.chmod(settings_path, 0o600)
    flake_path = directory / "flake.nix"
    flake_path.write_text(SETTINGS_FLAKE, encoding="utf-8")
    return directory


def validate_values(values):
    settings = raw_settings(values)
    return validate_unattended(settings)


def template_override(product, values, refresh=False):
    template = values.get("template")
    if not template:
        return None
    branch = values.get("templateBranch")
    if branch:
        if template.startswith(("github:", "gitlab:")):
            template = f"{template.rstrip('/')}/{branch}"
        else:
            separator = "&" if "?" in template else "?"
            template = f"{template}{separator}ref={branch}"
    arguments = ["--override-input", "ojuny-template", template]
    if refresh:
        arguments.append("--refresh")
    return arguments
