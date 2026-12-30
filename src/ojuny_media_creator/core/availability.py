import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .paths import cache_root, host_system


def resolve_nix(override=None):
    if override:
        return override
    configured = os.environ.get("OJUNY_NIX")
    if configured:
        return configured
    return shutil.which("nix")


def parse_attr_names(payload):
    value = json.loads(payload) if isinstance(payload, str) else payload
    if not isinstance(value, list):
        raise ValueError("nix eval did not return an attribute list")
    return sorted(str(item) for item in value)


class AvailabilityCache:
    def __init__(self, path=None, ttl=86400):
        self.path = Path(path) if path else cache_root() / "availability.json"
        self.ttl = ttl

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return data

    def save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def get(self, flake, system):
        record = self.load().get(flake)
        if not isinstance(record, dict) or record.get("system") != system:
            return None
        if time.time() - float(record.get("checked", 0)) > self.ttl:
            return None
        attrs = record.get("attrs")
        return list(attrs) if isinstance(attrs, list) else None

    def put(self, flake, system, attrs):
        data = self.load()
        data[flake] = {"system": system, "attrs": sorted(attrs), "checked": time.time()}
        self.save(data)


class AvailabilityService:
    def __init__(self, nix=None, system=None, cache=None, runner=None):
        self.nix = resolve_nix(nix)
        self.system = system or host_system()
        self.cache = cache or AvailabilityCache()
        self.runner = runner or self._run
        self._memory = {}

    def _run(self, argv):
        return subprocess.check_output(
            argv,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )

    def attributes_for(self, flake, refresh=False):
        key = (flake, self.system)
        if not refresh and key in self._memory:
            return self._memory[key]
        if not refresh:
            cached = self.cache.get(flake, self.system)
            if cached is not None:
                self._memory[key] = cached
                return cached
        if not self.nix:
            return None
        try:
            output = self.runner(
                [
                    self.nix,
                    "eval",
                    "--json",
                    f"{flake}#packages.{self.system}",
                    "--apply",
                    "builtins.attrNames",
                ]
            )
            attrs = parse_attr_names(output)
        except (
            OSError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
            ValueError,
            json.JSONDecodeError,
        ):
            attrs = None
        if attrs is not None:
            self.cache.put(flake, self.system, attrs)
            self._memory[key] = attrs
        return attrs

    def product_state(self, product, refresh=False):
        attrs = self.attributes_for(product.flake, refresh=refresh)
        if attrs is None:
            return None, "installer flake could not be evaluated"
        if not attrs:
            return [], "installer publishes no package outputs"
        return attrs, None
