import pytest

from ojuny_media_creator.core.liveimg import (
    SizeError,
    auto_layout,
    compute_layout,
    format_gib,
    parse_size,
    validate_live_image_config,
    write_live_settings_flake,
)


def test_parse_and_format():
    assert parse_size("32G") == 32 * 1024**3
    assert format_gib(32 * 1024**3) == "32G"


def test_compute_layout():
    layout = compute_layout("32G")
    assert layout.root >= 8 * 1024**3
    assert layout.home >= 2 * 1024**3
    assert layout.total == layout.esp + layout.ef02 + layout.root + layout.home


def test_layout_rejects_small():
    with pytest.raises(SizeError):
        compute_layout("8G")


def test_auto_layout():
    layout = auto_layout(32 * 1024**3)
    assert layout.total <= 32 * 1024**3
    assert layout.required_size <= 32 * 1024**3


def test_validate_live_config():
    errors = validate_live_image_config(
        {
            "template": None,
            "branch": None,
            "username": "",
            "password": "",
            "hostname": "ojuny",
            "size": "32G",
        }
    )
    assert "username" in errors
    assert "password" in errors


def test_write_live_flake(tmp_path):
    layout = compute_layout("32G")
    directory = write_live_settings_flake(tmp_path / "settings", layout)
    text = (directory / "flake.nix").read_text()
    assert 'size = "32G"' in text
    assert "rootSize" in text
