"""
Audit log: one JSON line per tool call.

Each line holds the time, tool name, arguments, success, error name/code, duration and (for
failures) a short error message. It never holds file contents or result data: long strings are
cut to a length, and execute_python code is stored only as its length and a SHA-256 prefix.

Where it goes (first that applies):
    SOLIDWORKS_MCP_AUDIT_DIR environment variable
    audit_log_dir in solidworks_mcp/config.json (when not "auto")
    Windows: %LOCALAPPDATA%\\solidworks-mcp\\audit
    other:   $XDG_STATE_HOME/solidworks-mcp/audit or ~/.local/state/solidworks-mcp/audit

One file per day (audit-YYYY-MM-DD.jsonl, UTC). Files older than audit_log_keep_days are
removed when the first entry of a run is written (0 keeps everything).

On by default. Turn off with audit_log: false in config.json or SOLIDWORKS_MCP_AUDIT=0.
Writing the log never makes a tool call fail.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("SolidWorksMCP.audit")

MAX_STR = 300          # longest string argument kept as-is
MAX_ITEMS = 50         # longest list kept as-is
MAX_DEPTH = 4          # nesting kept before replacing with a placeholder
MAX_MESSAGE = 300      # error message length kept for failures
HASHED_KEYS = {"code"}  # argument names whose value is stored only as length + hash

_FALSE = {"0", "false", "no", "off"}


def default_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), "AppData", "Local")
        return Path(base) / "solidworks-mcp" / "audit"
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(Path.home(), ".local", "state")
    return Path(base) / "solidworks-mcp" / "audit"


def _hash(text: str) -> Dict[str, Any]:
    return {"chars": len(text), "sha256": hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]}


def sanitize(value: Any, key: Optional[str] = None, depth: int = 0) -> Any:
    """Make an argument value safe and small for the log."""
    if key in HASHED_KEYS and isinstance(value, str):
        return _hash(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if len(value) > MAX_STR:
            return value[:MAX_STR] + f"...<{len(value)} chars>"
        return value
    if depth >= MAX_DEPTH:
        return f"<{type(value).__name__}>"
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k), depth + 1) for k, v in list(value.items())[:MAX_ITEMS]}
    if isinstance(value, (list, tuple)):
        items = [sanitize(v, None, depth + 1) for v in list(value)[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            items.append(f"...<{len(value)} items>")
        return items
    return f"<{type(value).__name__}>"


class AuditLog:
    def __init__(self, enabled: bool = True, directory: Optional[str] = None, keep_days: int = 30):
        self.enabled = enabled
        self.directory = Path(directory) if directory else default_dir()
        self.keep_days = keep_days
        self.session = f"{os.getpid()}-{int(time.time())}"
        self._lock = threading.Lock()
        self._pruned = False
        self._warned = False

    @classmethod
    def from_config(cls, cfg=None) -> "AuditLog":
        enabled = bool(getattr(cfg, "audit_log", True)) if cfg is not None else True
        env = os.environ.get("SOLIDWORKS_MCP_AUDIT")
        if env is not None:
            enabled = env.strip().lower() not in _FALSE
        directory = os.environ.get("SOLIDWORKS_MCP_AUDIT_DIR")
        if not directory and cfg is not None:
            d = getattr(cfg, "audit_log_dir", "auto")
            if d and str(d).lower() != "auto":
                directory = os.path.expandvars(os.path.expanduser(str(d)))
        keep = getattr(cfg, "audit_log_keep_days", 30) if cfg is not None else 30
        try:
            keep = int(keep)
        except (TypeError, ValueError):
            keep = 30
        return cls(enabled=enabled, directory=directory, keep_days=keep)

    def path_for(self, when: Optional[_dt.datetime] = None) -> Path:
        when = when or _dt.datetime.now(_dt.timezone.utc)
        return self.directory / f"audit-{when:%Y-%m-%d}.jsonl"

    def entry(self, tool: str, arguments: Optional[dict], result: Optional[dict],
              duration_s: float, error: Optional[BaseException] = None) -> Dict[str, Any]:
        now = _dt.datetime.now(_dt.timezone.utc)
        success = bool(result.get("success")) if isinstance(result, dict) and error is None else False
        rec: Dict[str, Any] = {
            "ts": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "session": self.session,
            "tool": tool,
            "args": sanitize(arguments or {}),
            "success": success,
            "duration_ms": round(duration_s * 1000, 1),
        }
        if not success:
            if error is not None:
                rec["error_name"] = type(error).__name__
                msg = str(error)
            else:
                rec["error_name"] = (result or {}).get("error_name")
                rec["error_code"] = (result or {}).get("error_code")
                msg = str((result or {}).get("message", ""))
            rec["message"] = msg[:MAX_MESSAGE]
        return rec

    def record(self, tool: str, arguments: Optional[dict], result: Optional[dict],
               duration_s: float, error: Optional[BaseException] = None) -> Optional[Path]:
        """Append one line. Returns the file written, or None (disabled or failed)."""
        if not self.enabled:
            return None
        try:
            rec = self.entry(tool, arguments, result, duration_s, error)
            path = self.path_for()
            line = json.dumps(rec, ensure_ascii=False, default=str)
            with self._lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
                if not self._pruned:
                    self._pruned = True
                    self.prune()
            return path
        except Exception as e:  # never break a tool call over logging
            if not self._warned:
                self._warned = True
                logger.warning(f"Audit log not written ({e}); further failures are silent")
            return None

    def prune(self) -> int:
        """Delete audit files older than keep_days. Returns how many were removed."""
        if self.keep_days <= 0 or not self.directory.is_dir():
            return 0
        cutoff = _dt.datetime.now(_dt.timezone.utc).date() - _dt.timedelta(days=self.keep_days)
        removed = 0
        for p in self.directory.glob("audit-*.jsonl"):
            try:
                day = _dt.datetime.strptime(p.stem[len("audit-"):], "%Y-%m-%d").date()
            except ValueError:
                continue
            if day < cutoff:
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed
