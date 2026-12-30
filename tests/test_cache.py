from pathlib import Path

from ojuny_media_creator.core.cache import CacheStore
from conftest import make_iso, make_liveimg


def test_cache_add_scan_delete(tmp_path):
    store = CacheStore(tmp_path / "cache")
    iso = make_iso(tmp_path / "result" / "iso" / "ojuny.iso")
    entry = store.add("iso", iso, product="ojuny", variant="normal")
    assert entry.link
    assert Path(entry.link).is_symlink()
    assert entry.artifact == str(iso)
    scanned = store.scan()
    assert [item.id for item in scanned] == [entry.id]
    store.delete(entry)
    assert not Path(entry.link).exists()
    assert store.scan() == []
    assert iso.exists()


def test_cache_owned_artifact_delete(tmp_path):
    store = CacheStore(tmp_path / "cache")
    artifact = make_liveimg(store.artifacts / "pending-x" / "image.img")
    entry = store.add("liveimg", artifact, product="ojuny", variant="liveimg", owned=True)
    assert artifact.exists()
    store.delete(entry)
    assert not artifact.exists()
    assert not artifact.parent.exists()


def test_cache_clear_and_broken(tmp_path):
    store = CacheStore(tmp_path / "cache")
    first = make_iso(tmp_path / "one.iso")
    second = make_iso(tmp_path / "two.iso")
    one = store.add("iso", first, product="ojuny", variant="normal")
    two = store.add("iso", second, product="minimal", variant="normal")
    Path(two.link).unlink()
    scanned = store.scan()
    assert [item.id for item in scanned] == [one.id]
    store.clear()
    assert store.scan() == []
    assert first.exists()
