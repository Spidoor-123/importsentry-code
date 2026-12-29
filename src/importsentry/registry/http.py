"""HTTP GET with caching, a per-host rate limit, and retry with backoff."""

import random
import time

import httpx

from importsentry.registry.cache import DiskCache

USER_AGENT = "ImportSentry/0.1 (final-year research project; contact: CHANGE-ME@example.edu)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class RegistryError(Exception):
    """The registry could not be reached or gave an unexpected answer."""


class CachedFetcher:
    def __init__(
        self,
        cache: DiskCache,
        min_interval: float = 0.2,
        max_retries: int = 4,
        backoff: float = 1.0,
        timeout: float = 20.0,
    ) -> None:
        self.cache = cache
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.backoff = backoff
        self.client = httpx.Client(
            timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._last_request = 0.0

    def get(self, url: str, headers: dict[str, str] | None = None) -> tuple[int, str]:
        """Return (status, body). 200 and 404 are cached; other errors are retried."""
        cached = self.cache.get(url)
        if cached is not None:
            return cached["status"], cached["body"]

        last_error = ""
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                response = self.client.get(url, headers=headers)
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if response.status_code in (200, 404):
                    self.cache.set(url, response.status_code, response.text)
                    return response.status_code, response.text
                if response.status_code not in RETRY_STATUS:
                    raise RegistryError(f"HTTP {response.status_code} for {url}")
                last_error = f"HTTP {response.status_code}"
            if attempt < self.max_retries:
                time.sleep(self.backoff * 2**attempt + random.uniform(0, self.backoff / 2))
        raise RegistryError(f"gave up on {url} after {self.max_retries + 1} tries: {last_error}")
