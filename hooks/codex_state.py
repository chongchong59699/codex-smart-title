#!/usr/bin/env python3
"""为新会话观察首个显式名称：先读 threads.name，缺失时再查 session_index.jsonl。

这些本地存储只提供初始线索。周期评估通过 app-server；写回使用 CLI RPC 或桌面本地工具桥接。
"""

import json
import os
import sqlite3

CODEX_HOME = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
STATE_DB = os.path.join(CODEX_HOME, "state_5.sqlite")
SESSION_INDEX = os.path.join(CODEX_HOME, "session_index.jsonl")


def _name_column(session_id):
    if not os.path.exists(STATE_DB):
        return None
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % STATE_DB, uri=True, timeout=2.0)
        try:
            row = conn.execute("SELECT name FROM threads WHERE id=?", (session_id,)).fetchone()
        finally:
            conn.close()
    except Exception:
        return None
    return row[0] if row and row[0] else None


def _session_index_name(session_id):
    if not os.path.exists(SESSION_INDEX):
        return None
    found = None
    try:
        with open(SESSION_INDEX, encoding="utf-8") as fh:
            for line in fh:
                if session_id not in line:
                    continue
                try:
                    entry = json.loads(line)
                except Exception:
                    continue
                if entry.get("id") == session_id and entry.get("thread_name"):
                    found = entry["thread_name"]
    except Exception:
        return None
    return found


def explicit_name(session_id):
    return _name_column(session_id) or _session_index_name(session_id)
