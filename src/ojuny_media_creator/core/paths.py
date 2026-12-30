import os
import platform
from pathlib import Path


def xdg_cache_home():
    return Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))


def xdg_data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def xdg_runtime_dir():
    return Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")


def cache_root():
    return Path(os.environ.get("OJUNY_MEDIA_CREATOR_CACHE") or (xdg_cache_home() / "ojuny-media-creator"))


def entries_dir():
    return cache_root() / "entries"


def targets_dir():
    return cache_root() / "targets"


def artifacts_dir():
    return cache_root() / "artifacts"


def host_store_root():
    configured = os.environ.get("OJUNY_MEDIA_CREATOR_HOST_STORE")
    if configured:
        return Path(configured)
    return None


def portable_store_root():
    location = os.environ.get("NP_LOCATION")
    if location:
        return Path(location) / ".nix-portable" / "nix" / "store"
    return None


def to_host_path(path):
    path = Path(path)
    root = host_store_root() or portable_store_root()
    if root is None:
        return path
    try:
        relative = path.relative_to("/nix/store")
    except ValueError:
        return path
    return root / relative


def host_system():
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "x86_64-linux"
    if machine in ("aarch64", "arm64"):
        return "aarch64-linux"
    raise RuntimeError(f"unsupported host architecture: {machine}")


def broker_socket_path():
    return xdg_runtime_dir() / f"ojuny-media-creator-{os.getuid()}.sock"
