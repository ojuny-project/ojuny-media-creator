import json

from ojuny_media_creator.core.devices import list_devices, writable_devices


def payload():
    return json.dumps(
        {
            "blockdevices": [
                {
                    "name": "usbdisk",
                    "path": "/dev/usbdisk",
                    "size": 64 * 1024**3,
                    "type": "disk",
                    "ro": False,
                    "rm": False,
                    "tran": "usb",
                    "mountpoints": [None],
                    "model": "USB Stick",
                    "children": [],
                },
                {
                    "name": "mountedusb",
                    "path": "/dev/mountedusb",
                    "size": 32 * 1024**3,
                    "type": "disk",
                    "ro": False,
                    "rm": True,
                    "tran": "usb",
                    "mountpoints": ["/run/media/user/stick"],
                    "model": "Mounted",
                    "children": [],
                },
                {
                    "name": "internal0",
                    "path": "/dev/internal0",
                    "size": 512 * 1024**3,
                    "type": "disk",
                    "ro": False,
                    "rm": False,
                    "tran": "nvme",
                    "mountpoints": [None],
                    "model": "Internal",
                    "children": [],
                },
            ]
        }
    )


def test_usb_device_detection():
    devices = list_devices(payload())
    usb = [device for device in devices if device.transport == "usb"]
    assert len(usb) == 2
    assert usb[0].writable
    assert usb[1].mounted
    assert not usb[1].writable
    assert [device.path for device in writable_devices(payload())] == ["/dev/usbdisk"]


def test_internal_device_disabled():
    devices = list_devices(payload())
    internal = [device for device in devices if device.path == "/dev/internal0"][0]
    assert internal.reason
    assert not internal.writable
