import json
from pathlib import Path

import pytest

from ojuny_media_creator.core.availability import (
    AvailabilityCache,
    AvailabilityService,
    parse_attr_names,
)


def test_parse_attr_names():
    assert parse_attr_names('["b","a"]') == ["a", "b"]
    with pytest.raises(ValueError):
        parse_attr_names("{}")


def test_cache_round_trip(tmp_path):
    cache = AvailabilityCache(tmp_path / "availability.json", ttl=3600)
    cache.put("github:x/y", "x86_64-linux", ["iso"])
    assert cache.get("github:x/y", "x86_64-linux") == ["iso"]
    assert cache.get("github:x/y", "aarch64-linux") is None


def test_service_caches_eval(tmp_path):
    calls = []

    def runner(argv):
        calls.append(argv)
        return json.dumps(["ojuny-iso", "ojuny-iso-discovery"])

    service = AvailabilityService(
        nix="/usr/bin/nix",
        system="x86_64-linux",
        cache=AvailabilityCache(tmp_path / "availability.json"),
        runner=runner,
    )
    assert service.attributes_for("github:test/installer") == [
        "ojuny-iso",
        "ojuny-iso-discovery",
    ]
    assert service.attributes_for("github:test/installer") == [
        "ojuny-iso",
        "ojuny-iso-discovery",
    ]
    assert len(calls) == 1
