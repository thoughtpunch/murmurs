"""murmurs: read Apple Voice Memos and their built-in transcripts. Read-only."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import __version__, doctor, export
from .library import DEFAULT_LIBRARY, AppleLibraryUnreadable, AppleSchemaChanged
from .store import DEFAULT_CACHE, MemoNotFound, Store


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="murmurs", description=__doc__)
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--library", type=Path, default=DEFAULT_LIBRARY, help="Voice Memos Recordings folder")
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="text cache folder")
    ap.add_argument("--include-deleted", action="store_true", help="include recordings in Recently Deleted")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="library overview")
    sub.add_parser("doctor", help="check Full Disk Access, schema, FTS5, cache permissions, and MCP readiness")
    ls = sub.add_parser("list", help="list memos, newest first")
    ls.add_argument("--since")
    ls.add_argument("--until")
    ls.add_argument("--title")
    ls.add_argument("--folder")
    ls.add_argument("--limit", type=int, default=25)
    ls.add_argument("--offset", type=int, default=0)
    se = sub.add_parser("search", help="search transcript text")
    se.add_argument("query")
    se.add_argument("--since")
    se.add_argument("--until")
    se.add_argument("--limit", type=int, default=20)
    se.add_argument("--context", type=int, default=1)
    sh = sub.add_parser("show", help="one memo: metadata and transcript")
    sh.add_argument("memo", help="id, id prefix or exact title")
    sh.add_argument("--start", type=int, help="seconds")
    sh.add_argument("--end", type=int)
    sh.add_argument("--json", action="store_true", help="alias for --format json")
    sh.add_argument("--format", choices=["text", "json", "md", "vtt", "srt"], default="text", help="output format")
    ex = sub.add_parser("export", help="write one file per memo; prints counts only")
    ex.add_argument("--out", required=True, type=Path, help="output folder (created 0700)")
    ex.add_argument("--since", help="only memos recorded on or after YYYY-MM-DD (UTC)")
    ex.add_argument("--format", choices=list(export.EXPORT_FORMATS), default="json", help="export format")
    ex.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    sub.add_parser("mcp", help="run the MCP server on stdio (needs the mcp extra)")
    a = ap.parse_args(argv)
    library = a.library.expanduser()
    cache = a.cache.expanduser()
    try:
        if a.cmd == "doctor":
            report = doctor.run(library, cache, include_deleted=a.include_deleted)
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 0 if report["ok"] else 1
        if a.cmd == "export":
            counts = export.run(
                a.out.expanduser(),
                library,
                export.parse_since(a.since) if a.since else None,
                a.dry_run,
                fmt=a.format,
                include_deleted=a.include_deleted,
            )
            print(json.dumps({"dry_run": a.dry_run, "format": a.format, **counts}))
            return 0
        store = Store(library, cache, include_deleted=a.include_deleted)
        if a.cmd == "mcp":
            from . import mcp_server
            mcp_server.build(store).run(transport="stdio")
            return 0
        if a.cmd == "status":
            out = store.stats()
        elif a.cmd == "list":
            out = store.list(a.since, a.until, a.title, a.folder, a.limit, a.offset)
        elif a.cmd == "search":
            out = store.search(a.query, a.since, a.until, a.limit, a.context)
        else:
            fmt = "json" if a.json else a.format
            if fmt in ("srt", "vtt"):
                if a.start is not None and a.start < 0:
                    raise ValueError(f"start must be >= 0, got {a.start}")
                if a.end is not None and a.end < 0:
                    raise ValueError(f"end must be >= 0, got {a.end}")
                if a.start is not None and a.end is not None and a.start > a.end:
                    raise ValueError(f"start ({a.start}) must be <= end ({a.end})")
                rec, words = store.get_words(a.memo)
                if not words:
                    print(f"error: no transcript for {rec.title!r}", file=sys.stderr)
                    return 1
                if a.start is not None or a.end is not None:
                    lo = (a.start or 0) * 1000
                    hi = a.end * 1000 if a.end is not None else 10**12
                    words = [w for w in words if lo <= w.start_ms and w.end_ms <= hi]
                rendered = export.format_srt(words) if fmt == "srt" else export.format_vtt(words)
                print(rendered, end="")
                return 0
            out = store.get(a.memo, a.start, a.end, max_chars=10**9)
            if fmt == "md":
                print(export.format_markdown(out), end="")
                return 0
            if fmt == "text":
                print(f"{out['title']}  {out['recorded_at']}  {out['id']}\n")
                print(out["text"] or "(no transcript)")
                return 0
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    except (
        AppleLibraryUnreadable,
        AppleSchemaChanged,
        MemoNotFound,
        ValueError,
        OSError,
        sqlite3.Error,
        RuntimeError,
        OverflowError,
        RecursionError,
    ) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except ImportError as e:
        print(
            f"error: {e}. Install the MCP extra from a checkout: uv tool install '.[mcp]' "
            "or uv tool install --from 'git+https://github.com/thoughtpunch/murmurs' 'murmurs[mcp]'",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
