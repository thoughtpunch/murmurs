"""Preflight diagnostics for murmurs (strictly read-only, standard library only)."""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import platform
import shutil
import sqlite3
import stat
from pathlib import Path

from . import __version__, export
from .library import DEFAULT_LIBRARY, AppleLibraryUnreadable, AppleSchemaChanged, read_recordings
from .store import DEFAULT_CACHE, INDEX_DELETED_NAME, INDEX_NAME


def _check_library(library: Path, include_deleted: bool) -> dict:
    try:
        recs = read_recordings(library, include_deleted=include_deleted)
    except (AppleLibraryUnreadable, AppleSchemaChanged) as e:
        return {"status": "error", "path": str(library), "detail": str(e)}
    return {
        "status": "ok",
        "path": str(library),
        "recordings": len(recs),
        "audio_on_this_mac": sum(1 for r in recs if r.path is not None),
    }


def _check_sqlite_fts5() -> dict:
    try:
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute("CREATE VIRTUAL TABLE _fts_check USING fts5(x)")
        finally:
            conn.close()
    except sqlite3.OperationalError as e:
        return {"status": "error", "sqlite_version": sqlite3.sqlite_version, "detail": f"SQLite FTS5 unavailable: {e}"}
    return {"status": "ok", "sqlite_version": sqlite3.sqlite_version, "fts5": True}


def _nearest_existing_ancestor(path: Path) -> Path:
    cur = path
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    return cur


def _check_cache(cache: Path, library: Path, include_deleted: bool) -> dict:
    try:
        export._check_non_overlapping(cache, library)
    except ValueError as e:
        return {"status": "error", "path": str(cache), "detail": str(e)}
    if cache.is_symlink():
        return {"status": "error", "path": str(cache), "detail": "cache path is a symlink"}
    if cache.exists():
        if not cache.is_dir():
            return {"status": "error", "path": str(cache), "detail": "cache path exists and is not a directory"}
        mode = stat.S_IMODE(cache.stat().st_mode)
        if not os.access(cache, os.W_OK):
            return {"status": "error", "path": str(cache), "mode": oct(mode), "detail": "cache directory is not writable"}
        warnings: list[str] = []
        if mode != 0o700:
            warnings.append("cache directory permissions are broader than 0o700")
        index_path = cache / (INDEX_DELETED_NAME if include_deleted else INDEX_NAME)
        if index_path.exists():
            idx_mode = stat.S_IMODE(index_path.stat().st_mode)
            if idx_mode != 0o600:
                warnings.append(f"{index_path.name} permissions ({oct(idx_mode)}) are broader than 0o600")
        res = {"status": "warn" if warnings else "ok", "path": str(cache), "mode": oct(mode)}
        if warnings:
            res["detail"] = "; ".join(warnings)
        return res
    ancestor = _nearest_existing_ancestor(cache)
    if not ancestor.is_dir() or not os.access(ancestor, os.W_OK):
        return {
            "status": "error",
            "path": str(cache),
            "detail": f"parent path {ancestor} is not a writable directory",
        }
    return {"status": "ok", "path": str(cache), "detail": "not created yet (will be created 0o700 on first run)"}


def _check_mcp_extra() -> dict:
    try:
        spec = importlib.util.find_spec("mcp.server.mcpserver")
    except ModuleNotFoundError:
        spec = None
    if spec is None:
        return {
            "status": "warn",
            "installed": False,
            "detail": "optional mcp>=2.3 extra not installed; CLI and library work without it",
        }
    try:
        ver = importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        ver = "unknown"
    return {"status": "ok", "installed": True, "version": ver}


def _file_mentions_murmurs(path: Path) -> bool:
    try:
        return "murmurs" in path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def _check_clients() -> dict:
    home = Path.home()
    claude_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    codex_dir = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    agy_dir = Path(os.environ.get("AGY_CONFIG_DIR") or home / ".gemini" / "config")
    specs = {
        "claude": (claude_dir / "skills" / "apple-voice-memos", claude_dir / ".claude.json"),
        "codex": (codex_dir / "skills" / "apple-voice-memos", codex_dir / "config.toml"),
        "agy": (agy_dir / "skills" / "apple-voice-memos", agy_dir / "mcp_config.json"),
    }
    clients = {}
    for name, (skill_path, mcp_cfg) in specs.items():
        clients[name] = {
            "cli_found": shutil.which(name) is not None,
            "skill_installed": skill_path.exists(),
            "mcp_configured": _file_mentions_murmurs(mcp_cfg),
        }
    return {"status": "ok", "murmurs_bin": shutil.which("murmurs"), "agents": clients}


def run(
    library: Path = DEFAULT_LIBRARY,
    cache: Path = DEFAULT_CACHE,
    include_deleted: bool = False,
) -> dict:
    """Run read-only environment diagnostics for murmurs."""
    library = Path(library)
    cache = Path(cache)
    checks = {
        "python": {"status": "ok", "version": platform.python_version()},
        "sqlite_fts5": _check_sqlite_fts5(),
        "library": _check_library(library, include_deleted),
        "cache": _check_cache(cache, library, include_deleted),
        "mcp_extra": _check_mcp_extra(),
        "clients": _check_clients(),
    }
    ok = all(c["status"] != "error" for c in checks.values())
    return {"ok": ok, "murmurs_version": __version__, "checks": checks}
