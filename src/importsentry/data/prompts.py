"""Load and sample the base paper's Python prompts (Spracklen et al., 2025)."""

import hashlib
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


def is_heldout(prompt_id: str) -> bool:
    """About 10% of prompts are reserved for the unseen-LLM test set, fixed by their ID."""
    return int(hashlib.sha256(prompt_id.encode()).hexdigest()[:8], 16) % 10 == 0


def sample(
    per_file: int,
    seed: int,
    max_chars: int = 4000,
    folder: Path = PROMPT_DIR,
    split: str = "all",
    sources: list[str] | None = None,
) -> list[Prompt]:
    """The first `per_file` prompts of each file in a fixed random order.

    Asking for more later keeps the earlier prompts (the order never changes), so a bigger
    run reuses the answers already saved. split: "train" (not held out), "heldout", or "all".
    """
    chosen: list[Prompt] = []
    for name in FILES:
        if sources and name not in sources:
            continue
        pool = load_file(name, max_chars, folder)
        if split == "train":
            pool = [p for p in pool if not is_heldout(p.prompt_id)]
        elif split == "heldout":
            pool = [p for p in pool if is_heldout(p.prompt_id)]
        random.Random(f"{seed}:{name}").shuffle(pool)
        chosen.extend(pool[:per_file])
    return chosen
