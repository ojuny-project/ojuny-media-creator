from pathlib import Path


def make_iso(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(32769 + 5)
    data[0x8001:0x8006] = b"CD001"
    path.write_bytes(data)
    return path


def make_liveimg(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(65536)
    data[512:520] = b"EFI PART"
    offset = 1024 + 56
    for label in ("ojuny-os", "ojuny-home"):
        encoded = label.encode("utf-16le")
        data[offset:offset + len(encoded)] = encoded
        offset += 128
    path.write_bytes(data)
    return path
