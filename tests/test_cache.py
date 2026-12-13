"""Cache backend + directory resolution tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from hmrc_fx_rates.cache import (
    CacheBackend,
    FilesystemCache,
    NullCache,
    build_cache_backend,
    cache_key,
    resolve_cache_dir,
)


def test_cache_key_is_non_padded() -> None:
    assert cache_key(2026, 6) == "2026-6.xml"
    assert cache_key(2021, 12) == "2021-12.xml"


class TestResolveCacheDir:
    @pytest.fixture(autouse=True)
    def _clear_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("HMRC_FX_CACHE_DIR", raising=False)
        monkeypatch.delenv("XDG_CACHE_HOME", raising=False)

    def test_explicit_path_wins_over_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HMRC_FX_CACHE_DIR", "/env/path")
        assert resolve_cache_dir("/explicit") == Path("/explicit")

    def test_explicit_none_disables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HMRC_FX_CACHE_DIR", "/env/path")
        assert resolve_cache_dir(None) is None

    def test_explicit_path_is_expanduser(self) -> None:
        assert resolve_cache_dir("~/c") == Path.home() / "c"

    def test_env_var_used_when_no_arg(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HMRC_FX_CACHE_DIR", "/from/env")
        assert resolve_cache_dir() == Path("/from/env")

    def test_empty_env_var_disables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HMRC_FX_CACHE_DIR", "")
        assert resolve_cache_dir() is None

    def test_xdg_cache_home(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XDG_CACHE_HOME", "/xdg")
        assert resolve_cache_dir() == Path("/xdg/hmrc_fx_rates")

    def test_default_is_dot_cache(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("/home/u")))
        assert resolve_cache_dir() == Path("/home/u/.cache/hmrc_fx_rates")

    def test_empty_xdg_falls_back_to_dot_cache(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("XDG_CACHE_HOME", "")
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("/home/u")))
        assert resolve_cache_dir() == Path("/home/u/.cache/hmrc_fx_rates")


class TestFilesystemCache:
    def test_miss_returns_none(self, tmp_path: Path) -> None:
        assert FilesystemCache(tmp_path).get("2026-6.xml") is None

    def test_roundtrip(self, tmp_path: Path) -> None:
        cache = FilesystemCache(tmp_path)
        cache.set("2026-6.xml", b"<xml/>")
        assert cache.get("2026-6.xml") == b"<xml/>"

    def test_set_creates_missing_directory(self, tmp_path: Path) -> None:
        nested = tmp_path / "a" / "b"
        FilesystemCache(nested).set("k.xml", b"data")
        assert (nested / "k.xml").read_bytes() == b"data"

    def test_set_overwrites(self, tmp_path: Path) -> None:
        cache = FilesystemCache(tmp_path)
        cache.set("k.xml", b"old")
        cache.set("k.xml", b"new")
        assert cache.get("k.xml") == b"new"

    def test_set_leaves_no_temp_files(self, tmp_path: Path) -> None:
        FilesystemCache(tmp_path).set("k.xml", b"data")
        assert [p.name for p in tmp_path.iterdir()] == ["k.xml"]

    @pytest.mark.parametrize("bad_key", ["", ".", "..", "a/b", "a\\b", "x\x00y"])
    def test_unsafe_key_rejected(self, tmp_path: Path, bad_key: str) -> None:
        with pytest.raises(ValueError, match="unsafe cache key"):
            FilesystemCache(tmp_path).get(bad_key)


class TestNullCache:
    def test_never_stores(self) -> None:
        cache = NullCache()
        cache.set("k", b"data")
        assert cache.get("k") is None


class TestBuildCacheBackend:
    def test_disabled_gives_null_cache(self) -> None:
        assert isinstance(build_cache_backend(None), NullCache)

    def test_path_gives_filesystem_cache(self, tmp_path: Path) -> None:
        backend = build_cache_backend(tmp_path)
        assert isinstance(backend, FilesystemCache)
        assert backend.directory == tmp_path


class TestProtocol:
    def test_impls_satisfy_runtime_checkable_protocol(self, tmp_path: Path) -> None:
        assert isinstance(FilesystemCache(tmp_path), CacheBackend)
        assert isinstance(NullCache(), CacheBackend)

    def test_dict_backed_fake_satisfies_protocol(self) -> None:
        class DictCache:
            def __init__(self) -> None:
                self.store: dict[str, bytes] = {}

            def get(self, key: str) -> bytes | None:
                return self.store.get(key)

            def set(self, key: str, value: bytes) -> None:
                self.store[key] = value

        assert isinstance(DictCache(), CacheBackend)
