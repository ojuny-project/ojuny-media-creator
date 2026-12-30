import json
import socket
import threading

from ojuny_media_creator.core.paths import host_store_root, to_host_path
from ojuny_media_creator.core.write import BrokerClient


def test_store_path_conversion(tmp_path, monkeypatch):
    monkeypatch.setenv("OJUNY_MEDIA_CREATOR_HOST_STORE", str(tmp_path / "store"))
    assert str(to_host_path("/nix/store/abc/file.iso")) == str(tmp_path / "store" / "abc" / "file.iso")
    assert str(to_host_path(tmp_path / "other")) == str(tmp_path / "other")


def test_broker_request(tmp_path):
    socket_path = tmp_path / "broker.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(socket_path))
    server.listen(1)

    def serve():
        connection, _ = server.accept()
        with connection:
            request = json.loads(connection.makefile("r").readline())
            assert request["op"] == "write-iso"
            connection.sendall(b'{"type":"log","line":"progress"}\n')
            connection.sendall(b'{"type":"exit","code":0}\n')
        server.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    events = []
    client = BrokerClient(socket_path=socket_path, auto_start=False)
    client.write_iso("/tmp/image.iso", "/dev/sdb", on_event=events.append)
    thread.join(timeout=2)
    assert events[0]["line"] == "progress"
    assert events[-1]["code"] == 0
