#!/usr/bin/env python3
"""Turn-start dirty-file hash snapshot & diff ownership classifier for Stop hooks.

Note: concurrent edits by another agent in the same checkout still count as
"this turn's" changes; the cross-checkout protocol (separate worktrees/branches)
is the real fix.
"""

import json
import pathlib
import subprocess
import sys


def get_git_dir(root: pathlib.Path):
    proc = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    gd = pathlib.Path(proc.stdout.strip())
    return gd if gd.is_absolute() else (root / gd)


def current_dirty_hashes(root: pathlib.Path) -> dict:
    proc = subprocess.run(
        ["git", "status", "--porcelain", "-z", "-uall"],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if proc.returncode != 0:
        return {}
    entries = proc.stdout.split(b"\x00")
    dirty = {}
    existing_paths = []
    i = 0
    while i < len(entries):
        rec = entries[i]
        i += 1
        if not rec or len(rec) < 4:
            continue
        status = rec[:2].decode("utf-8", errors="replace")
        path = rec[3:].decode("utf-8", errors="replace")
        if status[0] in ("R", "C") and i < len(entries):
            i += 1  # consume old path
        fp = root / path
        if fp.is_file():
            existing_paths.append(path)
            dirty[path] = "ERR"
        else:
            dirty[path] = "MISSING"

    if existing_paths:
        hproc = subprocess.run(
            ["git", "hash-object", "--stdin-paths"],
            cwd=str(root),
            input="\n".join(existing_paths) + "\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=False,
        )
        if hproc.returncode == 0:
            hashes = hproc.stdout.splitlines()
            if len(hashes) == len(existing_paths):
                for path, h in zip(existing_paths, hashes):
                    dirty[path] = h.strip()
    return dirty


def is_doc_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return (
        norm == "docs"
        or norm.startswith(("docs/", "kit-meta/"))
        or norm.endswith((".md", ".mdx"))
    )


def main():
    if len(sys.argv) < 3:
        sys.exit(2)
    action, agent = sys.argv[1], sys.argv[2]
    root = pathlib.Path(sys.argv[3]) if len(sys.argv) >= 4 else pathlib.Path.cwd()
    git_dir = get_git_dir(root)

    if action == "capture":
        if git_dir is None:
            return
        snap = git_dir / f"agent-turn-{agent}.txt"
        snap.write_text(
            json.dumps(current_dirty_hashes(root), sort_keys=True), encoding="utf-8"
        )
        return

    if action == "classify":
        if git_dir is None:
            print("no-git")
            return
        snap = git_dir / f"agent-turn-{agent}.txt"
        curr = current_dirty_hashes(root)
        if not snap.is_file():
            if agent == "agy":
                print("no-snapshot")
                return
            changed = list(curr.keys())
        else:
            try:
                prev = json.loads(snap.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                prev = {}
            changed = [p for p, h in curr.items() if prev.get(p) != h]

        if not changed:
            print("none")
        elif all(is_doc_path(p) for p in changed):
            print("docs")
        else:
            print("code")
        return

    sys.exit(2)


if __name__ == "__main__":
    main()
