#!/usr/bin/env python3
"""Sync prompt files from loop/prompts/ → agent_loop/prompts/.

loop/prompts/ is the canonical source. Run this script after editing prompts there.
"""
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE = REPO_ROOT.parent / "loop" / "prompts"   # existing loop/ sibling
DEST = REPO_ROOT / "agent_loop" / "prompts"

def main():
    if not SOURCE.is_dir():
        print(f"Error: source directory not found: {SOURCE}")
        raise SystemExit(1)

    for src_file in SOURCE.glob("*.md"):
        dst_file = DEST / src_file.name
        shutil.copy2(src_file, dst_file)
        print(f"  {src_file.name} → agent_loop/prompts/")

    print(f"\nSynced {len(list(SOURCE.glob('*.md')))} prompt files.")

if __name__ == "__main__":
    main()
