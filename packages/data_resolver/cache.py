from __future__ import annotations

from copy import deepcopy
from time import time
from typing import Any


class TTLCache:
    def __init__(self, ttl_seconds: float = 300.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at < time():
            self._store.pop(key, None)
            return None
        return deepcopy(value)

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time() + self.ttl_seconds, deepcopy(value))
