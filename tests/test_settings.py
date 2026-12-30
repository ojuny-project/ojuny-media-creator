import json
import os
from pathlib import Path

from ojuny_media_creator.core.settings import validate_unattended
from ojuny_media_creator.core.unattended import build_settings, write_settings_files


class FakeMkpasswd:
    def __call__(self, argv, **kwargs):
        class Result:
            stdout = "HASHED\n"

        return Result()


def test_unattended_validation():
    settings = {
        "mode": "bundled",
        "disk": "auto",
        "firmware": "auto",
        "host": "ojuny",
        "username": "user",
        "shell": "",
        "encryption": {"enable": True, "passphrase": None},
        "home": {"mode": "none", "filesystem": "ext4"},
        "finalAction": "reboot",
        "confirmSeconds": 10,
    }
    errors = validate_unattended(settings)
    assert "encryption.passphrase" in errors


def test_build_settings_hashes_password():
    settings = build_settings({"mode": "bundled", "password": "secret"}, runner=FakeMkpasswd())
    assert settings["hashedPassword"] == "HASHED"


def test_settings_files_are_private(tmp_path):
    settings_dir = write_settings_files(tmp_path / "settings", {"mode": "bundled"})
    assert json.loads((settings_dir / "settings.json").read_text()) == {"mode": "bundled"}
    assert oct(os.stat(settings_dir / "settings.json").st_mode & 0o777) == "0o600"
    assert "builtins.fromJSON" in (settings_dir / "flake.nix").read_text()
