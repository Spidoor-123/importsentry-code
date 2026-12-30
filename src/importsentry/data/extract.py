"""Pull package names out of LLM answers.

Two kinds of evidence are kept apart, because they mean different things:
- "install": the model told the user to install it (pip install, uv add, requirements).
  A missing name here is a real hallucination candidate.
- "import": the code imports it. Import names are not always package names
  (cv2 -> opencv-python), so an unknown import is "unknown", never "hallucinated".
"""

import ast
import re
import sys
from dataclasses import dataclass

from importsentry.names import is_valid_pypi_name, normalize_pypi

# Import name -> PyPI distribution, for common cases where they differ.
IMPORT_TO_DIST = {
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "yaml": "pyyaml",
    "PIL": "pillow",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "jwt": "pyjwt",
    "Crypto": "pycryptodome",
    "OpenSSL": "pyopenssl",
    "serial": "pyserial",
    "usb": "pyusb",
    "magic": "python-magic",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "fitz": "pymupdf",
    "attr": "attrs",
    "google.protobuf": "protobuf",
    "telegram": "python-telegram-bot",
    "gi": "pygobject",
    "win32api": "pywin32",
    "win32com": "pywin32",
    "MySQLdb": "mysqlclient",
    "psycopg2": "psycopg2-binary",
    "Levenshtein": "python-levenshtein",
    "socks": "pysocks",
    "zmq": "pyzmq",
    "faiss": "faiss-cpu",
    "pkg_resources": "setuptools",
    "osgeo": "gdal",
    "Bio": "biopython",
    "lxml": "lxml",
    "ldap": "python-ldap",
    "nacl": "pynacl",
    "slugify": "python-slugify",
    "multipart": "python-multipart",
    "jose": "python-jose",
    "kafka": "kafka-python",
    "github": "pygithub",
    "git": "gitpython",
    "discord": "discord.py",
    "tabula": "tabula-py",
    "camelot": "camelot-py",
    "pdfminer": "pdfminer.six",
    "speech_recognition": "speechrecognition",
}
STDLIB = set(sys.stdlib_module_names) | {"__future__"}

_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
_INSTALL = re.compile(
    r"(?:^|[\s`$>!])(?:python3?\s+-m\s+)?(?:pip3?|uv\s+pip|uv)\s+(?:install|add)\s+([^\n`;&|#]+)",
    re.I,
)
_REQ_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*([<>=!~]=?[^\s;#]*)?\s*$")
_IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w., ]+))", re.M)
_SPEC = re.compile(r"[\[<>=!~;@].*$")


@dataclass(frozen=True)
class Mention:
    name: str  # normalised PyPI name (or the import name, for unmapped imports)
    raw: str  # as written by the model
    kind: str  # "install" | "import"
    mapped: bool = True  # for imports: did we know the package name?


def _install_args(arg_text: str) -> list[str]:
    names = []
    for tok in arg_text.split():
        tok = tok.strip("\"'(),")
        if not tok or tok.startswith("-"):
            continue
        if any(c in tok for c in "/\\:") or tok.endswith((".txt", ".whl", ".tar.gz", ".zip")):
            continue  # paths, URLs, requirement files
        tok = _SPEC.sub("", tok)  # drop extras [cv] and versions ==1.0
        if tok and is_valid_pypi_name(tok):
            names.append(tok)
    return names


def _imports(code: str) -> list[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        tops = []
        for m in _IMPORT_RE.finditer(code):
            if m.group(1):
                if not m.group(1).startswith("."):
                    tops.append(m.group(1))
            else:
                tops += [part.strip().split(" as ")[0] for part in m.group(2).split(",")]
        return [t for t in tops if t]
    tops = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            tops += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            tops.append(node.module)
    return tops


def _map_import(module: str) -> tuple[str, bool] | None:
    top = module.split(".")[0]
    if top in STDLIB or not top.isidentifier():
        return None
    for key in (".".join(module.split(".")[:2]), top):
        if key in IMPORT_TO_DIST:
            return IMPORT_TO_DIST[key], True
    return top, False


def extract(answer: str) -> list[Mention]:
    """All package mentions in one answer, without duplicates (install wins over import)."""
    found: dict[str, Mention] = {}

    for m in _INSTALL.finditer(answer):
        for raw in _install_args(m.group(1)):
            found[normalize_pypi(raw)] = Mention(normalize_pypi(raw), raw, "install")

    for block in _FENCE.findall(answer):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if lines and all(_REQ_LINE.match(ln) for ln in lines) and not _imports(block):
            for ln in lines:  # a requirements.txt-style block
                raw = _REQ_LINE.match(ln).group(1)
                if "==" in ln or ">=" in ln or len(lines) > 1:
                    found[normalize_pypi(raw)] = Mention(normalize_pypi(raw), raw, "install")
            continue
        for module in _imports(block):
            mapped = _map_import(module)
            if mapped is None:
                continue
            dist, known = mapped
            key = normalize_pypi(dist)
            if key not in found:
                found[key] = Mention(key, module.split(".")[0], "import", known)
    return list(found.values())
