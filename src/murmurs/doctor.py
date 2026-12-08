"""Preflight diagnostics for murmurs (strictly read-only, standard library only)."""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import platform
import shutil
import stat
from pathlib import Path

from . import __version__, export
from .library import DEFAULT_LIBRARY, AppleLibraryUnreadable, AppleSchemaChanged, read_recordings
from .store import DEFAULT_CACHE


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


def _check_cache(cache: Path, library: Path) -> dict:
    try:
        export._check_non_overlapping(cache, library)
    except ValueError as e:
        return {"status": "error", "path": str(cache), "detail": str(e)}
    if cache.exists():
        mode = stat.S_IMODE(cache.stat().st_mode)
        writable = os.access(cache, os.W_OK)
        if not writable:
            return {"status": "error", "path": str(cache), "mode": oct(mode), "detail": "cache directory is not writable"}
        status = "ok" if mode == 0o700 else "warn"
        res = {"status": status, "path": str(cache), "mode": oct(mode)}
        if status == "warn":
            res["detail"] = "cache directory permissions are broader than 0o700"
        return res
    return {"status": "ok", "path": str(cache), "detail": "not created yet (will be created 0o700 on first run)"}


def _check_mcp_extra() -> dict:
    if importlib.util.find_spec("mcp") is None:
        return {"status": "warn", "installed": False, "detail": "optional mcp extra not installed; CLI and library work without it"}
    try:
        ver = importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        ver = "unknown"
    return {"status": "ok", "installed": True, "version": ver}


def _check_clients() -> dict:
    home = Path.home()
    specs = {
        "claude": Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "skills" / "apple-voice-memos",
        "codex": Path(os.environ.get("CODEX_HOME") or home / ".codex") / "skills" / "apple-voice-memos",
        "agy": Path(os.environ.get("AGY_CONFIG_DIR") or home / ".gemini" / "config") / "skills" / "apple-voice-memos",
    }
    clients = {}
    for name, skill_path in specs.items():
        binary = shutil.which(name)
        clients[name] = {
            "cli_found": binary is not None,
            "skill_installed": skill_path.exists(),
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
        "library": _check_library(library, include_deleted),
        "cache": _check_cache(cache, library),
        "mcp_extra": _check_mcp_extra(),
        "clients": _check_clients(),
    }
    ok = all(c["status"] != "error" for c in checks.values())
    return {"ok": ok, "murmurs_version": __version__, "checks": checks}
