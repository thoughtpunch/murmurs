"""avm-sync: export Apple Voice Memos transcripts as text. Prints counts, never content."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import export
from .library import AppleLibraryUnreadable, AppleSchemaChanged, DEFAULT_LIBRARY


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="avm-sync", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="write one JSON per memo (metadata + transcript text)")
    ex.add_argument("--out", required=True, type=Path, help="output folder (created 0700)")
    ex.add_argument("--since", help="only memos recorded on or after YYYY-MM-DD (UTC)")
    ex.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    ex.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    args = ap.parse_args(argv)
    try:
        counts = export.run(args.out.expanduser(), args.library.expanduser(),
                            export.parse_since(args.since) if args.since else None, args.dry_run)
    except (AppleLibraryUnreadable, AppleSchemaChanged) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"dry_run": args.dry_run, **counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
