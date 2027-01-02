"""Step 3: send base-paper prompts to local Ollama models and save every answer.

Pilot:   uv run python -m importsentry.data.generate --run pilot --per-file 25
Lists:   uv run python -m importsentry.data.generate --run pilot_pkg --per-file 25 --mode packages
Resume:  run the same command again; finished (model, prompt, repeat) triples are skipped.

Answers are appended to data/raw/llm_outputs/<run>.jsonl, one JSON object per line,
written immediately, so stopping the script (Ctrl+C) loses at most one answer.
"""

import ast
import re
import sys
import warnings
from dataclasses import dataclass
import argparse
import json
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import httpx

from importsentry.data.prompts import Prompt, sample

CONFIG = Path("configs/generation.toml")
OUT_DIR = Path("data/raw/llm_outputs")


def load_config(path: Path = CONFIG) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def done_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    keys = set()
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                keys.add(f"{r['model']}|{r['prompt_id']}|{r['repeat']}")
    return keys


def generate(
    client: httpx.Client, cfg: dict, model: str, prompt: Prompt, seed: int, mode: str = "code"
) -> dict:
    body = {
        "model": model,
        "system": cfg["system_prompt_packages"] if mode == "packages" else cfg["system_prompt"],
        "prompt": prompt.text,
        "stream": False,
        "keep_alive": "30m",
        "options": {
            "temperature": cfg["temperature"],
            "seed": seed,
            "num_predict": cfg["num_predict_packages"]
            if mode == "packages"
            else cfg["num_predict"],
            "num_ctx": cfg["num_ctx"],
        },
    }
    r = client.post(f"{cfg['ollama_url']}/api/generate", json=body)
    r.raise_for_status()
    return r.json()


def run(
    run_name: str,
    per_file: int,
    repeats: int,
    models: list[str],
    cfg: dict,
    client: httpx.Client | None = None,
    out_dir: Path = OUT_DIR,
    prompt_folder: Path | None = None,
    mode: str = "code",
    sources: list[str] | None = None,
    split: str = "all",
) -> Path:
    kwargs = {"folder": prompt_folder} if prompt_folder else {}
    prompts = sample(
        per_file,
        cfg["sample_seed"],
        cfg["max_prompt_chars"],
        split=split,
        sources=sources,
        **kwargs,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{run_name}.jsonl"
    done = done_keys(out)
    client = client or httpx.Client(timeout=httpx.Timeout(10, read=600))
    total = len(models) * len(prompts) * repeats
    print(
        f"{run_name} ({mode}, {split}): {len(prompts)} prompts x {len(models)} models "
        f"x {repeats} repeats = {total} answers ({len(done)} already done)"
    )

    system_prompt = cfg["system_prompt_packages"] if mode == "packages" else cfg["system_prompt"]
    body_num_predict = cfg["num_predict_packages"] if mode == "packages" else cfg["num_predict"]
    n = len(done)
    with out.open("a", encoding="utf-8") as f:
        for model in models:  # one model at a time, so it loads only once
            for repeat in range(repeats):
                for p in prompts:
                    key = f"{model}|{p.prompt_id}|{repeat}"
                    if key in done:
                        continue
                    seed = cfg["sample_seed"] * 1000 + repeat
                    t0 = time.monotonic()
                    try:
                        res = generate(client, cfg, model, p, seed, mode)
                        error = None
                    except httpx.HTTPError as exc:
                        res, error = {}, f"{type(exc).__name__}: {exc}"
                    record = {
                        "run": run_name,
                        "mode": mode,
                        "model": model,
                        "prompt_id": p.prompt_id,
                        "prompt_source": p.source,
                        "split": split,
                        "repeat": repeat,
                        "seed": seed,
                        "temperature": cfg["temperature"],
                        "num_predict": body_num_predict,
                        "system_prompt": system_prompt,
                        "prompt": p.text,
                        "response": res.get("response", ""),
                        "done_reason": res.get("done_reason"),
                        "eval_count": res.get("eval_count"),
                        "error": error,
                        "seconds": round(time.monotonic() - t0, 2),
                        "created_at": datetime.now(UTC).isoformat(),
                    }
                    if error is None:  # failed answers are not saved, so a rerun retries them
                        f.write(json.dumps(record, ensure_ascii=False) + "\n")
                        f.flush()
                    n += 1
                    status = "ERROR " + error if error else f"{record['seconds']:.0f}s"
                    print(f"[{n}/{total}] {model} {p.prompt_id} r{repeat}: {status}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, help="run name, e.g. pilot")
    ap.add_argument("--per-file", type=int, default=25, help="prompts per base-paper file")
    ap.add_argument("--repeats", type=int, default=1, help="answers per prompt and model")
    ap.add_argument("--models", nargs="*", help="override the models in the config")
    ap.add_argument(
        "--mode",
        choices=["code", "packages"],
        default="code",
        help="code: full answers; packages: only the list of packages (base paper Heuristic 3)",
    )
    ap.add_argument("--sources", nargs="*", help="only these prompt files, e.g. LLM_LY SO_AT")
    ap.add_argument(
        "--split",
        choices=["all", "train", "heldout"],
        default="all",
        help="train: main runs; heldout: the ~10%% of prompts kept for the unseen-LLM test",
    )
    args = ap.parse_args()
    cfg = load_config()
    run(
        args.run,
        args.per_file,
        args.repeats,
        args.models or cfg["models"],
        cfg,
        mode=args.mode,
        sources=args.sources,
        split=args.split,
    )


if __name__ == "__main__":
    main()
