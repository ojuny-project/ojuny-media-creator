import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

from .paths import broker_socket_path, host_store_root


class WriteError(RuntimeError):
    pass


def helper_path():
    configured = os.environ.get("OJUNY_MEDIA_CREATOR_HELPER")
    if configured:
        return configured
    return shutil.which("ojuny-media-creator-helper")


def bwrap_path():
    configured = os.environ.get("OJUNY_MEDIA_CREATOR_BWRAP")
    if configured:
        return configured
    return shutil.which("bwrap") or ""


class BrokerClient:
    def __init__(self, socket_path=None, helper=None, bwrap=None, auto_start=True):
        self.socket_path = Path(socket_path or os.environ.get("OJUNY_MEDIA_CREATOR_BROKER_SOCKET") or broker_socket_path())
        self.helper = helper or helper_path()
        self.bwrap = bwrap if bwrap is not None else bwrap_path()
        self.auto_start = auto_start
        self.process = None

    def ensure(self):
        if self.socket_path.exists():
            return
        if not self.auto_start:
            raise WriteError(f"write broker socket does not exist: {self.socket_path}")
        if not self.helper:
            raise WriteError("ojuny-media-creator-helper is not available")
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.socket_path.unlink()
        except OSError:
            pass
        argv = [
            self.helper,
            "broker",
            "--socket",
            str(self.socket_path),
            "--helper",
            self.helper,
        ]
        if self.bwrap:
            argv.extend(["--bwrap", self.bwrap])
        self.process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.time() + 5
        while time.time() < deadline:
            if self.socket_path.exists():
                return
            if self.process.poll() is not None:
                raise WriteError("write broker exited before opening its socket")
            time.sleep(0.05)
        raise WriteError("timed out waiting for the write broker socket")

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None
        try:
            self.socket_path.unlink()
        except OSError:
            pass

    def request(self, payload, on_event=None):
        self.ensure()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(str(self.socket_path))
            client.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            stream = client.makefile("r", encoding="utf-8")
            exit_code = None
            for line in stream:
                event = json.loads(line)
                if on_event:
                    on_event(event)
                if event.get("type") == "exit":
                    exit_code = int(event.get("code", 1))
            if exit_code is None:
                raise WriteError("write broker closed without an exit status")
            if exit_code != 0:
                raise WriteError(f"write failed with exit {exit_code}")

    def write_iso(self, image, device, on_event=None):
        return self.request(
            {"op": "write-iso", "image": str(image), "device": str(device)},
            on_event=on_event,
        )

    def write_liveimg(self, image, device, layout, on_event=None):
        applet = shutil.which("ojuny-liveimg")
        if not applet:
            raise WriteError("ojuny-liveimg install applet is not available")
        store = str(host_store_root() or Path("/nix/store"))
        return self.request(
            {
                "op": "write-liveimg",
                "image": str(image),
                "device": str(device),
                "size": str(layout["total"]),
                "root_size": str(layout["root"]),
                "home_size": str(layout["home"]),
                "applet": applet,
                "store": store,
            },
            on_event=on_event,
        )
