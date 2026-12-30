import json
import os
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .artifacts import artifact_size
from .paths import artifacts_dir, entries_dir, targets_dir, to_host_path


class CacheError(RuntimeError):
    pass


@dataclass
class Entry:
    id: str
    kind: str
    artifact: str
    created: float
    size: int = 0
    sha256: str | None = None
    product: str | None = None
    variant: str | None = None
    layout: dict = field(default_factory=dict)
    owned: bool = False
    link: str = ""
    broken: bool = False

    @property
    def filename(self):
        return Path(self.link).name if self.link else self.id


class CacheStore:
    def __init__(self, root=None):
        self.root = Path(root) if root else None

    def _root(self):
        if self.root is not None:
            return self.root
        from .paths import cache_root

        return cache_root()

    @property
    def entries(self):
        return self._root() / "entries"

    @property
    def targets(self):
        return self._root() / "targets"

    @property
    def artifacts(self):
        return self._root() / "artifacts"

    def ensure(self):
        self.entries.mkdir(parents=True, exist_ok=True)
        self.targets.mkdir(parents=True, exist_ok=True)
        self.artifacts.mkdir(parents=True, exist_ok=True)

    def _metadata_path(self, entry_id):
        return self.entries / f"{entry_id}.json"

    def _write_metadata(self, entry):
        self.entries.mkdir(parents=True, exist_ok=True)
        data = asdict(entry)
        temporary = self._metadata_path(entry.id).with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(self._metadata_path(entry.id))

    def _from_file(self, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        link = self.targets / data.get("link", "")
        if not link.exists() and not link.is_symlink():
            for candidate in self.targets.glob(f"{data.get('id')}.*"):
                link = candidate
                break
        broken = not link.exists()
        data["link"] = str(link)
        data["broken"] = broken
        return Entry(**data)

    def scan(self):
        self.ensure()
        entries = []
        for path in sorted(self.entries.glob("*.json")):
            try:
                entry = self._from_file(path)
            except (OSError, ValueError, TypeError):
                continue
            if not Path(entry.link).is_symlink():
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            entries.append(entry)
        entries.sort(key=lambda item: item.created, reverse=True)
        return entries

    def add(
        self,
        kind,
        artifact,
        product=None,
        variant=None,
        layout=None,
        sha256=None,
        owned=False,
        name=None,
    ):
        self.ensure()
        artifact_path = to_host_path(Path(artifact))
        if not artifact_path.exists():
            raise CacheError(f"artifact does not exist: {artifact_path}")
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        suffix = uuid.uuid4().hex[:6]
        slug = name or "-".join(part for part in (product, kind, variant) if part)
        entry_id = f"{stamp}-{slug}-{suffix}".replace("_", "-")
        extension = ".iso" if kind in ("iso", "deploytarget") else ".img"
        link = self.targets / f"{entry_id}{extension}"
        os.symlink(artifact_path, link)
        entry = Entry(
            id=entry_id,
            kind=kind,
            artifact=str(artifact_path),
            created=time.time(),
            size=artifact_path.stat().st_size,
            sha256=sha256,
            product=product,
            variant=variant,
            layout=dict(layout or {}),
            owned=owned,
            link=str(link),
        )
        self._write_metadata(entry)
        return entry

    def delete(self, entry):
        link = Path(entry.link)
        try:
            if link.is_symlink() or link.exists():
                link.unlink()
        except OSError as error:
            raise CacheError(f"could not unlink {link}: {error}") from error
        metadata = self._metadata_path(entry.id)
        try:
            metadata.unlink()
        except FileNotFoundError:
            pass
        if entry.owned:
            artifact = Path(entry.artifact)
            try:
                if artifact.is_dir():
                    shutil.rmtree(artifact)
                elif artifact.exists():
                    artifact.unlink()
                if artifact.parent.parent == self.artifacts and artifact.parent != self.artifacts:
                    try:
                        artifact.parent.rmdir()
                    except OSError:
                        pass
            except OSError as error:
                raise CacheError(f"could not remove owned artifact {artifact}: {error}") from error

    def clear(self):
        for entry in self.scan():
            self.delete(entry)

    def owned_artifact_path(self, entry_id, filename="image.img"):
        directory = self.artifacts / entry_id
        directory.mkdir(parents=True, exist_ok=True)
        return directory / filename
