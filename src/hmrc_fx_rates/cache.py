"""Byte cache for raw monthly XML responses.

Not implemented yet. Planned shape (see "Caching" in CLAUDE.md):

- Unit = one month's raw response body (XML bytes), key ``{year}-{month}.xml``.
  Cache bytes, not parsed models, so the cache format outlives model changes.
- ``CacheBackend`` is a small ``Protocol``::

      def get(self, key: str) -> bytes | None: ...
      def set(self, key: str, value: bytes) -> None: ...

  Default impl is filesystem-backed; tests swap a dict-backed fake.
- Directory resolution: explicit ``cache_dir`` arg -> ``HMRC_FX_CACHE_DIR``
  env -> ``$XDG_CACHE_HOME/hmrc_fx_rates`` -> ``~/.cache/hmrc_fx_rates``.
  ``cache_dir=None`` (or empty env) disables caching entirely.
- Cache every HTTP 200 forever; never cache a "not available". No TTL, no
  clock dependency.
- File I/O stays synchronous even on the async path (~35 KB files).
"""

from __future__ import annotations
