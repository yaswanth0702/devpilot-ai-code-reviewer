"""Export or verify the versioned synthetic corpus without API calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from expanded_cases import COUNTS, SCALE_CASES

DATASETS = Path(__file__).resolve().parents[2] / "datasets"


def export(check: bool = False) -> None:
    if not check:
        DATASETS.mkdir(parents=True, exist_ok=True)
    for language, base_count in COUNTS.items():
        records = [case for case in SCALE_CASES if case["language"] == language]
        assert len(records) == base_count * 10
        text = "".join(json.dumps(case, ensure_ascii=False, separators=(",", ":")) + "\n" for case in records)
        path = DATASETS / f"{language}.jsonl"
        data = text.encode("utf-8")
        if check:
            if path.read_bytes() != data:
                raise SystemExit(f"Dataset mismatch: {path}")
        else:
            path.write_bytes(data)
        print(f"{language}: {len(records)} records")
    print(f"{len(SCALE_CASES)} records {'verified' if check else 'exported'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    export(parser.parse_args().check)
