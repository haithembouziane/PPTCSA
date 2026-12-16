#!/usr/bin/env python3
"""Download data/ and results/ from the Hugging Face dataset into this project.

The GitHub repository has the code only. The data (about 850 MB) is in the
dataset repository haibou1/clinical_triage. This script puts it back in the
same folders, so that the experiments and the tools run without changes.

Usage:
  python3 scripts/download_from_hf.py                 # data/ and results/
  python3 scripts/download_from_hf.py --only results  # results/ only (about 1 MB)
  python3 scripts/download_from_hf.py --revision <commit>  # a fixed version
"""

from __future__ import annotations

import argparse
from pathlib import Path

from huggingface_hub import snapshot_download

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "haibou1/clinical_triage"
FOLDERS = ("data", "results")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=FOLDERS, action="append",
                        help="download only this folder (repeatable)")
    parser.add_argument("--revision", default=None,
                        help="branch, tag or commit of the dataset (default: main)")
    args = parser.parse_args()

    folders = args.only or list(FOLDERS)
    print(f"Downloading {', '.join(f + '/' for f in folders)} from {REPO_ID} ...", flush=True)
    path = snapshot_download(
        repo_id=REPO_ID,
        repo_type="dataset",
        revision=args.revision,
        local_dir=PROJECT_ROOT,
        allow_patterns=[f"{folder}/*" for folder in folders],
    )
    print(f"Done: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
