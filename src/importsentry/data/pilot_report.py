"""Step 3b: extract package names from saved answers, look each one up on PyPI, summarise.

Run:  uv run python -m importsentry.data.pilot_report --run pilot

Writes data/interim/<run>_mentions.csv (one row per answer and name; keep it private:
it contains names that do not exist yet) and results/<run>_summary.json (counts only).
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from importsentry.data.extract import extract
from importsentry.registry.pypi import PyPIClient

BASE_LIST = Path("data/raw/sources/base_paper/python/pypi_package_names.csv")


def load_jan2024_names(path: Path = BASE_LIST) -> set[str]:
    """Names that existed on PyPI in January 2024 (base paper's list), normalised."""
    from importsentry.names import normalize_pypi

    if not path.exists():
        return set()
    with path.open(encoding="utf-8", errors="replace") as f:
        return {normalize_pypi(row[0]) for row in csv.reader(f) if row and row[0].strip()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    args = ap.parse_args()

    answers = [
        json.loads(line)
        for line in Path(f"data/raw/llm_outputs/{args.run}.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    jan2024 = load_jan2024_names()
    client = PyPIClient()

    rows = []
    for a in answers:
        for m in extract(a["response"]):
            rows.append(
                {
                    "model": a["model"],
                    "prompt_source": a.get("prompt_source", a["prompt_id"].split(":")[0]),
                    "prompt_id": a["prompt_id"],
                    "repeat": a["repeat"],
                    "name": m.name,
                    "raw": m.raw,
                    "kind": m.kind,
                    "mapped": m.mapped,
                }
            )

    names = sorted({r["name"] for r in rows})
    print(f"{len(answers)} answers, {len(rows)} mentions, {len(names)} unique names; checking PyPI")
    status = {}
    for i, name in enumerate(names, 1):
        meta = client.get_metadata(name)
        status[name] = "error" if meta.exists is None else "exists" if meta.exists else "missing"
        if i % 25 == 0:
            print(f"  {i}/{len(names)}")
    for r in rows:
        r["pypi_status"] = status[r["name"]]
        r["in_jan2024_list"] = r["name"] in jan2024

    Path("data/interim").mkdir(parents=True, exist_ok=True)
    out_csv = Path(f"data/interim/{args.run}_mentions.csv")
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["name"])
        w.writeheader()
        w.writerows(rows)

    # Hallucination candidates: told to install, missing now, and not on PyPI in Jan 2024 either.
    per_model: dict[str, Counter] = defaultdict(Counter)
    cand: dict[str, set] = defaultdict(set)
    src_answers: Counter = Counter()
    src_cand: dict[str, set] = defaultdict(set)
    for a in answers:
        per_model[a["model"]]["answers"] += 1
        src_answers[a.get("prompt_source", a["prompt_id"].split(":")[0])] += 1
    for r in rows:
        c = per_model[r["model"]]
        c[f"{r['kind']}_mentions"] += 1
        if r["kind"] == "install" and r["pypi_status"] == "missing" and not r["in_jan2024_list"]:
            c["missing_install_mentions"] += 1
            cand[r["model"]].add(r["name"])
            src_cand[r["prompt_source"]].add(r["name"])
        if r["kind"] == "import" and not r["mapped"] and r["pypi_status"] == "missing":
            c["unknown_import_mentions"] += 1
    summary = {
        "run": args.run,
        "answers": len(answers),
        "unique_names": len(names),
        "unique_hallucination_candidates": len(set().union(*cand.values()) if cand else set()),
        "prompts_with_a_candidate": len(
            {
                r["prompt_id"]
                for r in rows
                if r["kind"] == "install"
                and r["pypi_status"] == "missing"
                and not r["in_jan2024_list"]
            }
        ),
        "lookup_errors": sum(1 for s in status.values() if s == "error"),
        "per_model": {
            m: {
                **c,
                "unique_candidates": len(cand[m]),
                "missing_rate_of_install_mentions": round(
                    c["missing_install_mentions"] / c["install_mentions"], 3
                )
                if c["install_mentions"]
                else None,
            }
            for m, c in per_model.items()
        },
    }
    summary["per_prompt_source"] = {
        src: {
            "answers": n,
            "unique_candidates": len(src_cand[src]),
            "candidates_per_100_answers": round(100 * len(src_cand[src]) / n, 1),
        }
        for src, n in sorted(src_answers.items())
    }
    Path("results").mkdir(exist_ok=True)
    out_json = Path(f"results/{args.run}_summary.json")
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"\nwrote {out_csv} (private) and {out_json}")


if __name__ == "__main__":
    main()
