#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

DEFAULT_IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
    ".heic", ".heif", ".avif",
    ".dng", ".raw", ".arw", ".cr2", ".cr3", ".nef", ".orf", ".rw2",
}

@dataclass(frozen=True)
class Candidate:
    path: Path
    key: str
    timestamp: float

def human_ts(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))

def best_timestamp(p: Path, prefer_birthtime: bool) -> float:
    st = p.stat()
    if prefer_birthtime:
        bt = getattr(st, "st_birthtime", None)
        if bt is not None and bt > 0:
            return float(bt)
    return float(st.st_mtime)

def file_hash(p: Path, *, algo: str, chunk_size: int = 1024 * 1024) -> str:
    """
    Compute a stable content hash of a file.
    Uses only the standard library (no image decoding).
    """
    try:
        h = hashlib.new(algo)
    except ValueError as e:
        raise ValueError(f"Unsupported hash algorithm: {algo}") from e

    with p.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()

def unique_trash_path(trash_dir: Path, root: Path, original: Path) -> Path:
    """
    Create a destination path under trash_dir that mirrors the original's relative
    directory structure (from root). If it already exists, append a numeric suffix.
    """
    try:
        rel_parent = original.parent.relative_to(root)
    except Exception:
        rel_parent = Path()

    dest_dir = trash_dir / rel_parent
    base_name = original.name
    dest = dest_dir / base_name
    if not dest.exists():
        return dest

    stem = original.stem
    suffix = original.suffix
    i = 1
    while True:
        candidate = dest_dir / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1

def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Find duplicate images by file content hash.")
    ap.add_argument("root", help="Root folder to scan.")
    ap.add_argument("--delete", action="store_true", help="Actually delete/move duplicates.")
    ap.add_argument("--dry-run", action="store_true", help="Force dry-run (default if --delete not set).")
    ap.add_argument("--trash-dir", default=None, help="If set, duplicates are moved here instead of deleted.")
    ap.add_argument("--prefer-birthtime", action="store_true", help="Prefer st_birthtime when available (macOS).")
    ap.add_argument(
        "--hash-algo",
        default="blake2b",
        help="Hash algorithm (e.g. blake2b, sha256). Default: blake2b.",
    )
    ap.add_argument("--exclude-dir", action="append", default=[], help="Directory name to exclude (repeatable).")
    ap.add_argument(
        "--ext",
        action="append",
        default=[],
        help="Extra extension(s) to include, e.g. --ext .svg (repeatable).",
    )
    return ap.parse_args(argv)

def main(argv: list[str]) -> int:
    ns = parse_args(argv)

    root = Path(ns.root).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        print(f"ERROR: root is not a directory: {root}", file=sys.stderr)
        return 2

    trash_dir = Path(ns.trash_dir).expanduser().resolve() if ns.trash_dir else None
    exclude_dir_names = set(ns.exclude_dir or [])
    exts = set(DEFAULT_IMAGE_EXTS) | {e.lower() for e in (ns.ext or []) if e}

    do_delete = bool(ns.delete) and not bool(ns.dry_run)

    candidates: list[Candidate] = []
    # Compute hashes only within size-collisions to avoid hashing every file unnecessarily.
    size_buckets: dict[int, list[tuple[Path, float]]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in exclude_dir_names]
        for name in filenames:
            p = Path(dirpath) / name
            if not p.is_file():
                continue
            if p.suffix.lower() not in exts:
                continue
            try:
                ts = best_timestamp(p, prefer_birthtime=ns.prefer_birthtime)
            except OSError:
                continue
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            size_buckets.setdefault(int(sz), []).append((p, ts))

    for sz, items in size_buckets.items():
        if len(items) < 2:
            continue
        # Only hash files that share a size with something else.
        for p, ts in items:
            try:
                digest = file_hash(p, algo=ns.hash_algo)
            except Exception as e:
                print(f"ERROR  hashing {p}: {e}", file=sys.stderr)
                continue
            key = f"{ns.hash_algo}:{digest}"
            candidates.append(Candidate(path=p, key=key, timestamp=ts))

    by_key: dict[str, list[Candidate]] = {}
    for c in candidates:
        by_key.setdefault(c.key, []).append(c)

    dup_groups = {k: v for k, v in by_key.items() if len(v) > 1}
    if not dup_groups:
        print("No duplicates found.")
        return 0

    groups_sorted = sorted(dup_groups.items(), key=lambda kv: kv[0])
    removed = 0
    errors = 0

    for key, group in groups_sorted:
        group_sorted = sorted(group, key=lambda c: (c.timestamp, str(c.path)))
        keep = group_sorted[0]
        to_remove = group_sorted[1:]

        print(f"== {key} ==")
        print(f"KEEP   {keep.path}  ({human_ts(keep.timestamp)})")
        for c in to_remove:
            if do_delete:
                try:
                    if trash_dir:
                        dest = unique_trash_path(trash_dir, root, c.path)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(c.path), str(dest))
                        print(f"TRASH  {c.path} -> {dest}")
                    else:
                        c.path.unlink()
                        print(f"DELETE {c.path}")
                    removed += 1
                except Exception as e:
                    errors += 1
                    print(f"ERROR  {c.path}: {e}", file=sys.stderr)
            else:
                print(f"DUPE   {c.path}  ({human_ts(c.timestamp)})")
        print()

    if do_delete:
        print(f"Done. Removed {removed} files. Errors: {errors}.")
    else:
        total_groups = len(dup_groups)
        total_files = sum(len(v) for v in dup_groups.values())
        print(f"Found {total_groups} duplicate groups ({total_files} files total).")
        print("Run with --delete to remove, or --delete --trash-dir <dir> to move to a trash folder.")

    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
