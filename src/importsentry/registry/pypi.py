"""Read-only PyPI client. It never downloads, installs or runs package code."""

import json
from datetime import UTC, datetime
from pathlib import Path

from importsentry.names import is_valid_pypi_name, normalize_pypi
from importsentry.registry.cache import DiskCache
from importsentry.registry.http import CachedFetcher, RegistryError
from importsentry.schemas import PackageMetadata

JSON_URL = "https://pypi.org/pypi/{name}/json"
SIMPLE_URL = "https://pypi.org/simple/{name}/"
SIMPLE_ACCEPT = {"Accept": "application/vnd.pypi.simple.v1+json"}
PYPISTATS_URL = "https://pypistats.org/api/packages/{name}/recent"


def parse_pypi_json(requested: str, data: dict, collected_at: datetime) -> PackageMetadata:
    """Turn a PyPI JSON API response into PackageMetadata."""
    info = data["info"]
    upload_times: list[datetime] = []
    n_releases = 0
    n_yanked = 0
    for files in data.get("releases", {}).values():
        if not files:  # a version with no files was never really released
            continue
        n_releases += 1
        for f in files:
            upload_times.append(datetime.fromisoformat(f["upload_time_iso_8601"]))
            n_yanked += bool(f.get("yanked"))

    roles = (data.get("ownership") or {}).get("roles", [])
    latest_files = data.get("urls", [])
    return PackageMetadata(
        requested_name=requested,
        name=normalize_pypi(info["name"]),
        exists=True,
        latest_version=info.get("version"),
        first_release=min(upload_times, default=None),
        latest_release=max(upload_times, default=None),
        n_releases=n_releases,
        n_yanked_files=n_yanked,
        owners=sorted({r["user"] for r in roles}),
        summary=info.get("summary") or "",
        description_length=len(info.get("description") or ""),
        project_urls=info.get("project_urls") or {},
        latest_has_wheel=(
            any(f["packagetype"] == "bdist_wheel" for f in latest_files) if latest_files else None
        ),
        collected_at=collected_at,
    )


class PyPIClient:
    def __init__(self, cache_dir: str | Path = ".cache/registry", backoff: float = 1.0) -> None:
        cache = DiskCache(cache_dir)
        self.pypi = CachedFetcher(cache, min_interval=0.2, backoff=backoff)
        self.stats = CachedFetcher(cache, min_interval=1.0, backoff=backoff)

    def get_metadata(self, requested: str, with_downloads: bool = False) -> PackageMetadata:
        name = normalize_pypi(requested)
        now = datetime.now(UTC)
        if not is_valid_pypi_name(requested):
            return PackageMetadata(
                requested_name=requested,
                name=name,
                exists=False,
                error="not a valid PyPI name",
                collected_at=now,
            )
        try:
            status, body = self.pypi.get(JSON_URL.format(name=name))
        except RegistryError as exc:
            return PackageMetadata(
                requested_name=requested, name=name, exists=None, error=str(exc), collected_at=now
            )
        if status == 404:
            return PackageMetadata(
                requested_name=requested, name=name, exists=False, collected_at=now
            )

        meta = parse_pypi_json(requested, json.loads(body), now)
        meta.project_status = self._project_status(name)
        if with_downloads:
            meta.downloads_last_month = self._downloads_last_month(name)
        return meta

    def _project_status(self, name: str) -> str | None:
        """PEP 792 status (active, archived, quarantined, deprecated) from the Simple API."""
        try:
            status, body = self.pypi.get(SIMPLE_URL.format(name=name), headers=SIMPLE_ACCEPT)
        except RegistryError:
            return None
        if status != 200:
            return None
        return json.loads(body).get("project-status", {}).get("status")

    def _downloads_last_month(self, name: str) -> int | None:
        try:
            status, body = self.stats.get(PYPISTATS_URL.format(name=name))
        except RegistryError:
            return None
        if status != 200:
            return None
        return json.loads(body)["data"]["last_month"]
