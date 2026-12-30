"""Load and sample the base paper's Python prompts (Spracklen et al., 2025)."""

import html
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

PROMPT_DIR = Path("data/raw/sources/base_paper/python")
FILES = ["SO_AT", "SO_LY", "LLM_AT", "LLM_LY"]
_TAG = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Prompt:
    prompt_id: str  # e.g. "SO_AT:0123" = file and line number
    source: str  # file name
    text: str


def clean_text(raw: str, source: str, max_chars: int) -> str:
    """Stack Overflow rows are HTML; LLM rows sometimes have several prompts run together."""
    if source.startswith("SO"):
        text = html.unescape(_TAG.sub("", raw))
    else:
        text = re.split(r'"?\s*\n\s*2\.\s*"', raw, maxsplit=1)[0]  # keep only the first prompt
        text = text.strip().strip('"')
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_chars]


def load_file(name: str, max_chars: int = 4000, folder: Path = PROMPT_DIR) -> list[Prompt]:
    prompts = []
    with (folder / f"{name}.json").open(encoding="utf-8") as f:
        for i, line in enumerate(f):
            row = json.loads(line)
            raw = row["0"] if isinstance(row, dict) else row
            text = clean_text(raw, name, max_chars)
            if text:
                prompts.append(Prompt(f"{name}:{i:04d}", name, text))
    return prompts


def sample(
    per_file: int,
    seed: int,
    max_chars: int = 4000,
    folder: Path = PROMPT_DIR,
    exclude: set[str] | None = None,
) -> list[Prompt]:
    """The same `per_file` random prompts from each file every time (fixed seed)."""
    exclude = exclude or set()
    chosen: list[Prompt] = []
    for name in FILES:
        pool = [p for p in load_file(name, max_chars, folder) if p.prompt_id not in exclude]
        rng = random.Random(f"{seed}:{name}")
        chosen.extend(rng.sample(pool, min(per_file, len(pool))))
    return chosen
