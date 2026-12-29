"""Package-name helpers (PEP 503 / PEP 508)."""

import re

from packaging.utils import canonicalize_name

# PEP 508 rule for a valid distribution name.
_VALID_NAME = re.compile(r"^([A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9])$", re.IGNORECASE)


def is_valid_pypi_name(name: str) -> bool:
    """True if the string is a syntactically valid PyPI project name."""
    return bool(_VALID_NAME.match(name.strip()))


def normalize_pypi(name: str) -> str:
    """PEP 503 normal form: lowercase, runs of '-', '_' and '.' become one '-'."""
    return canonicalize_name(name.strip())
