#!/usr/bin/env python3
"""Preview or upload only this project's data/ and results/ folders to HF."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "haibou1/clinical_triage"
UPLOAD_FOLDERS = ("data", "results")


def resolve_upload_path(path: str) -> str:
    """Return the path relative to the project root. It must be inside data/ or results/."""
    target = (PROJECT_ROOT / path).resolve()
    for folder_name in UPLOAD_FOLDERS:
        folder = (PROJECT_ROOT / folder_name).resolve()
        if target == folder or folder in target.parents:
            if not target.exists():
                raise FileNotFoundError(f"Upload path not found: {target}")
            return target.relative_to(PROJECT_ROOT.resolve()).as_posix()
    raise ValueError(f"Upload path must be inside {', '.join(UPLOAD_FOLDERS)}: {path}")


def files_to_upload(paths: tuple[str, ...] = UPLOAD_FOLDERS) -> list[tuple[str, int]]:
    files = []
    for path in paths:
        relative = resolve_upload_path(path)
        target = PROJECT_ROOT / relative
        candidates = [target] if target.is_file() else sorted(target.rglob("*"))
        for candidate in candidates:
            if candidate.is_file():
                files.append((candidate.relative_to(PROJECT_ROOT).as_posix(), candidate.stat().st_size))
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--upload",
        action="store_true",
        help="perform the upload (without this flag, only preview files)",
    )
    parser.add_argument(
        "--path",
        action="append",
        help="upload only this file or folder (must be inside data/ or results/); repeatable",
    )
    args = parser.parse_args()

    paths = tuple(resolve_upload_path(path) for path in args.path) if args.path else UPLOAD_FOLDERS
    files = files_to_upload(paths)
    total_bytes = sum(size for _, size in files)
    print(f"Dataset repo: {REPO_ID}")
    print(f"Upload scope: {', '.join(paths)}")
    for relative, size in files:
        print(f"  {relative} ({size:,} bytes)")
    print(f"Total: {len(files)} files, {total_bytes:,} bytes")

    if not args.upload:
        print("Preview only. Re-run with --upload to publish.")
        return 0

    for path in paths:
        command = [
            "hf", "upload", REPO_ID, str(PROJECT_ROOT / path), path,
            "--repo-type=dataset",
        ]
        print(f"Uploading {path} to {REPO_ID} ...", flush=True)
        subprocess.run(command, cwd=PROJECT_ROOT, check=True)

    print(f"Published to https://huggingface.co/datasets/{REPO_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
