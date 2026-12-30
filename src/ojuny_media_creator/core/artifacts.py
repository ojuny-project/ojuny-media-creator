import hashlib
from pathlib import Path


class ArtifactError(RuntimeError):
    pass


def has_iso9660_signature(path):
    try:
        with open(path, "rb") as handle:
            handle.seek(0x8001)
            return handle.read(5) == b"CD001"
    except OSError:
        return False


def has_liveimg_labels(path):
    try:
        with open(path, "rb") as handle:
            header = handle.read(4 * 1024 * 1024)
    except OSError:
        return False
    if b"EFI PART" not in header:
        return False
    for label in (b"ojuny-os", b"ojuny-home"):
        encoded = label.decode("ascii").encode("utf-16le")
        if encoded not in header:
            return False
    return True


def detect_kind(path, recorded_kind=None):
    path = Path(path)
    if not path.exists():
        raise ArtifactError(f"artifact does not exist: {path}")
    if not path.is_file():
        raise ArtifactError(f"artifact is not a regular file: {path}")
    if recorded_kind in ("iso", "deploytarget"):
        if not has_iso9660_signature(path):
            raise ArtifactError(f"recorded ISO does not have an ISO9660 signature: {path}")
        return recorded_kind
    if recorded_kind == "liveimg":
        if has_liveimg_labels(path):
            return "liveimg"
        raise ArtifactError(f"recorded live image does not have ojuny GPT labels: {path}")
    if has_iso9660_signature(path):
        return "iso"
    if has_liveimg_labels(path):
        return "liveimg"
    raise ArtifactError(f"unknown artifact type: {path}")


def artifact_size(path):
    path = Path(path)
    if not path.exists():
        raise ArtifactError(f"artifact does not exist: {path}")
    return path.stat().st_size


def sha256_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()
