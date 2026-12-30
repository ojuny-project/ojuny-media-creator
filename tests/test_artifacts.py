import pytest

from ojuny_media_creator.core.artifacts import (
    ArtifactError,
    detect_kind,
    has_iso9660_signature,
    has_liveimg_labels,
    sha256_file,
)
from conftest import make_iso, make_liveimg


def test_detect_iso(tmp_path):
    path = make_iso(tmp_path / "installer.iso")
    assert has_iso9660_signature(path)
    assert detect_kind(path) == "iso"
    assert detect_kind(path, "deploytarget") == "deploytarget"


def test_detect_liveimg(tmp_path):
    path = make_liveimg(tmp_path / "image.img")
    assert has_liveimg_labels(path)
    assert detect_kind(path) == "liveimg"


def test_unknown_artifact(tmp_path):
    path = tmp_path / "unknown.bin"
    path.write_bytes(b"not an image")
    with pytest.raises(ArtifactError):
        detect_kind(path)


def test_sha256(tmp_path):
    path = tmp_path / "data"
    path.write_bytes(b"abc")
    assert sha256_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
