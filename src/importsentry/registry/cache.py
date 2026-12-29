"""A simple on-disk cache for registry responses, so runs are repeatable and polite."""

import hashlib
import json
import os
import time
from pathlib import Path


class DiskCache:
    def __init__(self, root: str | Path, ttl_seconds: int = 0) -> None:
        self.root = Path(root)
        self.ttl = ttl_seconds  # 0 = never expire

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.root / digest[:2] / f"{digest}.json"

    def get(self, key: str) -> dict | None:
        path = self._path(key)
        if not path.exists():
            return None
        entry = json.loads(path.read_text(encoding="utf-8"))
        if self.ttl and time.time() - entry["saved_at"] > self.ttl:
            return None
        return entry

    def set(self, key: str, status: int, body: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"url": key, "status": status, "body": body, "saved_at": time.time()}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(entry), encoding="utf-8")
        os.replace(tmp, path)  # atomic: a crash never leaves half a file
