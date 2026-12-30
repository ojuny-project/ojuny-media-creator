from pathlib import Path

from ojuny_media_creator.core.build import (
    BuildEngine,
    deploytarget_argv,
    iso_build_argv,
    liveimg_build_argv,
    resolve_iso,
    unattended_build_argv,
)
from ojuny_media_creator.core.cache import CacheStore
from ojuny_media_creator.core.catalog import PRODUCTS_BY_KEY
from ojuny_media_creator.core.liveimg import compute_layout
from conftest import make_iso


class FakeRunner:
    def __init__(self, result_dir):
        self.result_dir = Path(result_dir)
        self.calls = []

    def run(self, argv, on_output=None, cwd=None, env=None, cancel_event=None):
        self.calls.append([str(item) for item in argv])
        if "--out-link" in argv:
            link = Path(argv[argv.index("--out-link") + 1])
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(self.result_dir)

        class Result:
            returncode = 0
            output = ""

        return Result()

    def run_capture(self, argv, cwd=None, env=None):
        self.calls.append([str(item) for item in argv])
        return ""


def test_liveimg_build_uses_build_app():
    layout = compute_layout("32G")
    argv = liveimg_build_argv(
        "ojuny-liveimg",
        {
            "template": None,
            "branch": None,
            "username": "den",
            "fullname": "den",
            "password": "secret",
            "hostname": "ojuny-live",
            "size": "32G",
            "rootSize": "",
            "homeSize": "",
        },
        layout,
        Path("/tmp/image.img"),
        "x86_64-linux",
        "hash",
    )
    assert argv[:2] == ["ojuny-liveimg", "build"]
    assert "--output" in argv
    assert "--template" not in argv
    assert "--username" in argv
    assert "--hashed-password" in argv
    assert "--non-interactive" not in argv


def test_command_construction():
    argv = iso_build_argv("github:x/y", "ojuny-iso", "x86_64-linux", "/tmp/out")
    assert argv[:3] == ["nom", "build", "--out-link"]
    assert argv[3] == "/tmp/out"
    assert argv[4].endswith("#packages.x86_64-linux.ojuny-iso")
    unattended = unattended_build_argv(
        "github:x/y", "unattended-iso", "x86_64-linux", "/tmp/out", "/tmp/settings", {}
    )
    assert "--override-input" in unattended
    assert deploytarget_argv("nixconnect", "/tmp/out") == [
        "nixconnect",
        "build-iso",
        "--output",
        "/tmp/out",
    ]


def test_build_attended_adds_entry(tmp_path):
    result = tmp_path / "result"
    make_iso(result / "iso" / "ojuny.iso")
    runner = FakeRunner(result)
    cache = CacheStore(tmp_path / "cache")
    engine = BuildEngine(cache, runner=runner, nom="nom", system="x86_64-linux")
    product = PRODUCTS_BY_KEY["ojuny"]
    entry = engine.build_attended(product, product.variants["normal"])
    assert entry.kind == "iso"
    assert Path(entry.link).exists()
    assert len(cache.scan()) == 1


def test_resolve_iso_missing(tmp_path):
    import pytest
    from ojuny_media_creator.core.build import BuildError

    with pytest.raises(BuildError):
        resolve_iso(tmp_path / "missing")


def test_deploytarget_polls_job(tmp_path):
    import json

    result = tmp_path / "result"
    make_iso(result / "iso" / "deploytarget.iso")

    class DeployRunner:
        def __init__(self):
            self.calls = []

        def run(self, argv, on_output=None, cwd=None, env=None, cancel_event=None):
            self.calls.append([str(item) for item in argv])
            out_link = Path(argv[argv.index("--output") + 1])
            out_link.symlink_to(result)

            class Output:
                returncode = 0
                output = "job-123\n" + str(out_link) + "\n"

            return Output()

        def run_capture(self, argv, cwd=None, env=None):
            self.calls.append([str(item) for item in argv])
            return json.dumps({"id": "job-123", "state": "succeeded"})

    runner = DeployRunner()
    cache = CacheStore(tmp_path / "cache")
    engine = BuildEngine(
        cache,
        runner=runner,
        nom="nom",
        nixconnect="nixconnect",
        system="x86_64-linux",
    )
    entry = engine.build_deploytarget()
    assert entry.kind == "deploytarget"
    assert runner.calls[0] == [
        "nixconnect",
        "build-iso",
        "--output",
        runner.calls[0][3],
    ]
    assert runner.calls[1] == ["nixconnect", "job", "job-123"]
    assert len(cache.scan()) == 1
