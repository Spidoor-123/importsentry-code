"""Step 2: download the raw input sources into data/raw/sources/.

Run:  uv run python -m importsentry.data.download_sources

Every file is recorded in data/raw/sources/SOURCES.json with its URL, size,
SHA-256 and download time, so the dataset can be traced and rebuilt.
Only names, prompts and reports (text/JSON) are downloaded. No package code, no malware.
"""

import hashlib
import json
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

from importsentry.registry.http import USER_AGENT

OUT = Path("data/raw/sources")

# Base paper (Spracklen et al., USENIX Security 2025). Pinned to one commit so it never changes.
BASE_COMMIT = "bd3031cce6a0007997a0604d3ad3365031ed79b2"
BASE_RAW = (
    f"https://raw.githubusercontent.com/Spracks/PackageHallucination/{BASE_COMMIT}/Data/Python"
)
BASE_FILES = ["SO_AT.json", "SO_LY.json", "LLM_AT.json", "LLM_LY.json", "pypi_package_names.csv"]

# Top ~15,000 most-downloaded PyPI packages (last 30 days), by Hugo van Kemenade.
TOP_PYPI_URL = "https://hugovk.dev/top-pypi-packages/top-pypi-packages.min.json"

# All OSV records for PyPI, as one zip. OSV imports the OpenSSF malicious-packages reports,
# which keep their MAL-YYYY-NNNN IDs. (A git clone of ossf/malicious-packages fails on
# Windows because some Maven report paths contain ':'.)
OSV_PYPI_ZIP = "https://storage.googleapis.com/osv-vulnerabilities/PyPI/all.zip"
MAL_ID = re.compile(r"MAL-\d{4}-\d+\.json")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(client: httpx.Client, url: str, dest: Path) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {url}")
    with client.stream("GET", url) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    return {
        "file": dest.as_posix(),
        "url": url,
        "bytes": dest.stat().st_size,
        "sha256": sha256(dest),
        "downloaded_at": datetime.now(UTC).isoformat(),
    }


def extract_malicious(zip_path: Path, dest: Path) -> dict:
    """Keep only OpenSSF malicious-package reports (IDs starting MAL-) from the OSV PyPI zip.

    Members are read as data and written under safe, fixed names, so a strange
    path inside the zip can never write outside `dest`.
    """
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for member in z.infolist():
            name = Path(member.filename).name
            if not MAL_ID.fullmatch(name) or member.file_size > 5_000_000:
                continue
            (dest / name).write_bytes(z.read(member))
            n += 1
    return {"file": dest.as_posix(), "source": zip_path.as_posix(), "pypi_reports": n}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(30, read=120),
        follow_redirects=True,
    ) as c:
        for name in BASE_FILES:
            entry = download(c, f"{BASE_RAW}/{name}", OUT / "base_paper" / "python" / name)
            entry["commit"] = BASE_COMMIT
            manifest.append(entry)
        manifest.append(download(c, TOP_PYPI_URL, OUT / "top_pypi" / "top-pypi-packages.min.json"))
        zip_path = OUT / "osv" / "PyPI-all.zip"
        manifest.append(download(c, OSV_PYPI_ZIP, zip_path))
    manifest.append(extract_malicious(zip_path, OUT / "ossf_malicious_pypi"))

    (OUT / "SOURCES.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT / 'SOURCES.json'}")
    for m in manifest:
        size = f"{m['bytes'] / 1e6:.1f} MB" if "bytes" in m else f"{m['pypi_reports']} reports"
        print(f"  {Path(m['file']).name:35} {size}")


if __name__ == "__main__":
    main()
