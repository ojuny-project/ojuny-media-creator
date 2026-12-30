import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


class DeviceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Device:
    path: str
    size: int
    model: str
    transport: str
    removable: bool
    mounted: bool
    read_only: bool
    is_system: bool = False
    reason: str | None = None

    @property
    def writable(self):
        return self.reason is None


def _lsblk_output(device=None):
    argv = [
        "lsblk",
        "-J",
        "-b",
        "-o",
        "NAME,PATH,SIZE,TYPE,RO,RM,TRAN,MOUNTPOINTS,MODEL",
    ]
    if device:
        argv.append(device)
    return subprocess.check_output(argv, text=True)


def _parse_lsblk(payload):
    data = json.loads(payload) if isinstance(payload, str) else payload
    return data.get("blockdevices", [])


def _mounted_paths(device):
    mounts = device.get("mountpoints") or []
    if isinstance(mounts, str):
        return [mounts] if mounts else []
    return [item for item in mounts if item]


def _root_sources():
    sources = set()
    try:
        for line in Path("/proc/mounts").read_text(encoding="utf-8").splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[1] in ("/", "/iso", "/nix/.ro-store"):
                sources.add(Path(fields[0]).name)
    except OSError:
        pass
    return sources


def list_devices(payload=None):
    raw = _lsblk_output() if payload is None else payload
    records = _parse_lsblk(raw)
    root_names = _root_sources()
    devices = []
    for record in records:
        if record.get("type") != "disk":
            continue
        path = record.get("path") or f"/dev/{record.get('name', '')}"
        name = Path(path).name
        transport = (record.get("tran") or "").lower()
        removable = record.get("rm") in (True, 1, "1")
        read_only = record.get("ro") in (True, 1, "1")
        mountpoints = _mounted_paths(record)
        children = record.get("children") or []
        child_mounted = any(_mounted_paths(child) for child in children)
        mounted = bool(mountpoints) or child_mounted
        usb = transport == "usb" or removable
        system = name in root_names
        reason = None
        if not usb:
            reason = "not a USB or removable disk"
        elif read_only:
            reason = "disk is read-only"
        elif system:
            reason = "disk backs the running system or live medium"
        elif mounted:
            reason = "disk or one of its partitions is mounted"
        devices.append(
            Device(
                path=path,
                size=int(record.get("size") or 0),
                model=(record.get("model") or "").strip() or "USB device",
                transport=transport or "unknown",
                removable=removable,
                mounted=mounted,
                read_only=read_only,
                is_system=system,
                reason=reason,
            )
        )
    return devices


def writable_devices(payload=None):
    return [device for device in list_devices(payload) if device.writable]


def validate_device(device, require_usb=True):
    if not device.writable:
        raise DeviceError(device.reason or f"{device.path} is not writable")
    if require_usb and device.transport != "usb" and not device.removable:
        raise DeviceError(f"{device.path} is not a USB device")
    return True


def device_capacity(path):
    for device in list_devices():
        if device.path == path:
            return device.size
    raise DeviceError(f"unknown device: {path}")


def find_device(path, payload=None):
    for device in list_devices(payload):
        if device.path == path:
            return device
    raise DeviceError(f"unknown device: {path}")
