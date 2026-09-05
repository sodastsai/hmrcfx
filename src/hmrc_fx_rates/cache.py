"""Byte cache for raw monthly XML responses.

Cache unit is one month's raw response body, keyed ``{year}-{month}.xml``.
Raw bytes, not parsed models, so the cache format is independent of model
changes. Every HTTP 200 is cached forever -- HMRC rates never change once
published -- so there is no TTL and nothing here reads a clock. A
"not available" result is never cached (see CLAUDE.md).
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

_CACHE_SUBDIR = "hmrc_fx_rates"
_ENV_VAR = "HMRC_FX_CACHE_DIR"


class _Unset:
    """Sentinel: 'no cache_dir argument given' (distinct from an explicit None)."""

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return "<unset>"


UNSET = _Unset()


@runtime_checkable
class CacheBackend(Protocol):
    """Minimal cache contract. Tests can supply a dict-backed fake."""

    def get(self, key: str) -> bytes | None: ...

    def set(self, key: str, value: bytes) -> None: ...


def cache_key(year: int, month: int) -> str:
    """Cache filename for a month. Non-padded month, matching HMRC's own links."""
    return f"{year}-{month}.xml"


def resolve_cache_dir(explicit: str | Path | None | _Unset = UNSET) -> Path | None:
    """Resolve the cache directory, or ``None`` meaning 'caching disabled'.

    Order (see CLAUDE.md):
      1. ``explicit`` argument if passed -- and ``explicit=None`` means disabled.
      2. ``HMRC_FX_CACHE_DIR`` env var -- and ``""`` means disabled.
      3. ``$XDG_CACHE_HOME/hmrc_fx_rates``, else ``~/.cache/hmrc_fx_rates``.
    """
    if not isinstance(explicit, _Unset):
        if explicit is None:
            return None
        return Path(explicit).expanduser()

    env_value = os.environ.get(_ENV_VAR)
    if env_value is not None:
        if env_value == "":
            return None
        return Path(env_value).expanduser()

    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return base / _CACHE_SUBDIR


def build_cache_backend(
    cache_dir: str | Path | None | _Unset = UNSET,
) -> CacheBackend:
    """Return a :class:`FilesystemCache`, or :class:`NullCache` if disabled."""
    resolved = resolve_cache_dir(cache_dir)
    return NullCache() if resolved is None else FilesystemCache(resolved)


class NullCache:
    """Backend that stores nothing -- every ``get`` misses. Forces a network hit."""

    def get(self, key: str) -> bytes | None:
        return None

    def set(self, key: str, value: bytes) -> None:
        return None


@dataclass
class FilesystemCache:
    """Files under ``directory``, one per cached month.

    Writes go via a temp file + ``os.replace`` so a crashed write can't leave
    a truncated file that a later read would trust (POSIX same-filesystem
    rename is atomic; this tool is Linux/macOS only -- see CLAUDE.md).
    """

    directory: Path

    def __post_init__(self) -> None:
        self.directory = Path(self.directory)

    def get(self, key: str) -> bytes | None:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            return None

    def set(self, key: str, value: bytes) -> None:
        target = self._path(key)
        self.directory.mkdir(parents=True, exist_ok=True)
        file_descriptor, tmp_name = tempfile.mkstemp(
            dir=self.directory, prefix=".tmp-", suffix=".part"
        )
        try:
            with os.fdopen(file_descriptor, "wb") as handle:
                handle.write(value)
            os.replace(tmp_name, target)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp_name)
            raise

    def _path(self, key: str) -> Path:
        # Keys are built by cache_key(), but never let one escape the dir.
        if key in ("", ".", "..") or "/" in key or "\\" in key or "\x00" in key:
            raise ValueError(f"unsafe cache key: {key!r}")
        return self.directory / key
