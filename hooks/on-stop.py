#!/usr/bin/env python3
"""codex-smart-title: 在每轮 Stop 后从只读临时分支评估并动态维护会话标题与进度状态。"""

import json
import os
import re
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codex_rpc import AppServer, DEFAULT_RPC_TIMEOUT, RpcDisconnected, RpcError
from title_runtime import atomic_json, detach_options, file_lock, session_key, write_lock_path

BASE = Path(__file__).resolve().parent.parent
VAR = BASE / "var"
STATE = VAR / "state"
LOG = VAR / "log.jsonl"
FLAG = VAR / "ENABLED"
CONFIG = BASE / "config.json"

DEFAULTS = {
    "every": 1,
    "first_turn": True,
    "first_turn_wait_sec": 35,
    "title_model": None,
    "title_effort": "low",
    "max_title_chars": 40,
    "statuses": ["进行中", "待验证", "已完成", "持续优化"],
    "categories": ["需求", "BUG", "排查", "调研", "优化", "SQL", "运维"],
    "custom_prompt": None,
}
TITLE_TIMEOUT = 120


def config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return cfg
    if not isinstance(data, dict):
        raise ValueError("config.json 必须是对象")
    for k in DEFAULTS:
        if k in data:
            cfg[k] = data[k]
    if type(cfg["every"]) is not int:
        raise ValueError("every 必须是整数")
    if type(cfg["first_turn"]) is not bool:
        raise ValueError("first_turn 必须是布尔值")
    if type(cfg["max_title_chars"]) is not int or cfg["max_title_chars"] < 10:
        cfg["max_title_chars"] = 40
    return cfg


def build_prompt(cfg, current):
    if isinstance(cfg.get("custom_prompt"), str) and cfg["custom_prompt"].strip():
        base_prompt = cfg["custom_prompt"].strip()
    else:
        statuses = "、".join(cfg.get("statuses") or DEFAULTS["statuses"])
        categories = "、".join(cfg.get("categories") or DEFAULTS["categories"])
        base_prompt = (
            "请根据上面用户与助手的实际对话内容，生成或更新一个简洁、规范的中文会话标题（绝不要把本条起名指令本身当成对话主题）。\n"
            "严格遵守以下规则：\n"
            "1. 必须使用简体中文（保留必要的技术词如 Worker、SQL、Codex、echarts 等），总长度控制在 10-28 个字符以内。\n"
            f"2. 固定格式：(<状态>) <类型>-<简短标题>；如果属于常规问答或杂项没有明显分类，可省略类型前缀写成：(<状态>) <简短标题>。\n"
            f"3. <状态> 必须从以下枚举中选一个：{statuses}。\n"
            "   - 进行中：任务刚提出、正在排查/讨论/修改代码、或尚未收尾。\n"
            "   - 待验证：代码/方案已给出，但用户还未确认测试或验证通过。\n"
            "   - 已完成：用户明确表示已解决/验证通过/搞定，或纯调研/问答/SQL编写等一次性任务已完整闭环。\n"
            "   - 持续优化：多阶段持续打磨、长期迭代优化类任务。\n"
            f"4. <类型> 优先从以下枚举中选一个：{categories}。\n"
            "5. 状态流转规则：即使任务主题没变，只要进度状态发生变化（例如从 进行中 变为 待验证 或 已完成），或者当前标题不符合上述中文规范（例如是英文或无状态前缀），必须输出更新后的新标题。\n"
            "6. 如果当前标题已经符合上述格式，且状态与主题都依然准确，则原样返回当前标题。\n"
            "7. 禁止调用任何工具，禁止输出任何解释或多余文字，仅输出严格单行：TITLE: <标题>"
        )
    return base_prompt + "\n\n当前标题 (JSON):\n" + json.dumps(current, ensure_ascii=False)


def is_active():
    return Path(FLAG).exists()


def active_job(st, job_id):
    job = st["write_job"]
    if (job and job["id"] == job_id
            and not st["disabled"] and is_active() and config()["every"] > 0):
        return job
    return None


def log(**kw):
    try:
        Path(VAR).mkdir(parents=True, exist_ok=True)
        kw["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(kw, ensure_ascii=False) + "\n")
    except Exception:
        pass


def state_path(session_id):
    return Path(STATE) / (session_key(session_id) + ".json")


def state_lock(session_id):
    return file_lock(state_path(session_id).with_suffix(".lock"))


def load_state(session_id):
    defaults = {
        "version": 2,
        "turns": 0,
        "seen_turn_id": None,
        "initial_name": None,
        "awaiting_initial_name": False,
        "last_written": "",
        "unconfirmed_name": None,
        "disabled": False,
        "write_job": None,
    }
    try:
        with state_path(session_id).open(encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return defaults
    if not isinstance(data, dict):
        raise ValueError("state 必须是对象")
    loaded_version = data.get("version", 1)
    defaults.update(data)
    # v1 会把 Codex 自动生成的首轮标题当成人工改名并永久禁用。
    # 仅迁移尚未真正写入过标题的旧状态，避免破坏用户显式停用。
    if loaded_version < 2:
        if (defaults["disabled"]
                and defaults["turns"] == 0
                and not defaults["last_written"]
                and defaults["write_job"] is None):
            defaults["disabled"] = False
        defaults["version"] = 2
    return defaults


def save_state(session_id, data):
    atomic_json(state_path(session_id), data)


def local_name(session_id):
    from codex_state import explicit_name
    return explicit_name(session_id)


def extract_title(message, current=None, max_chars=40):
    if not isinstance(message, str):
        return ""
    lines = [ln.strip() for ln in message.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    candidate = None
    for ln in reversed(lines):
        m = re.fullmatch(r"TITLE[ \t]*[:：][ \t]*(.+)", ln)
        if m:
            candidate = m.group(1)
            break
    if candidate is None:
        return ""
    if current and candidate == current:
        return current
    title = candidate.strip("\"'`“”「」*-—:： ")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in title):
        return ""
    title = re.sub(r" +", " ", title)[:max_chars].rstrip()
    return title if any(ch.isalnum() for ch in title) else ""


def spawn_writer(session_id, job_id):
    child = subprocess.Popen(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--write"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **detach_options(),
    )
    try:
        child.stdin.write(json.dumps({"session_id": session_id, "job_id": job_id}).encode("utf-8"))
    finally:
        child.stdin.close()


def finish_write(sid, job_id, **changes):
    with state_lock(sid):
        st = load_state(sid)
        if st["write_job"] and st["write_job"]["id"] == job_id:
            st.update(write_job=None, **changes)
            save_state(sid, st)


def queue_review(st, turn, model):
    job = {
        "kind": "review",
        "id": uuid.uuid4().hex,
        "turn_id": turn,
        "model": model if isinstance(model, str) and model else None,
        "started": False,
    }
    st["write_job"] = job
    return job["id"]


def accept_source_name(st, current):
    if st["unconfirmed_name"] is not None:
        if current == st["unconfirmed_name"]:
            st.update(last_written=current, awaiting_initial_name=False)
        st["unconfirmed_name"] = None
    if st["awaiting_initial_name"]:
        st["initial_name"] = current
        st["awaiting_initial_name"] = False
    if current == (st["last_written"] or st["initial_name"]):
        return True
    st.update(disabled=True, write_job=None)
    return False


def capture_initial_name(sid):
    current = local_name(sid)
    if current is not None:
        with state_lock(sid):
            st = load_state(sid)
            if st["awaiting_initial_name"] and not st["disabled"]:
                st.update(initial_name=current, awaiting_initial_name=False)
                save_state(sid, st)


def observe_submit(sid, prompt):
    path = state_path(sid)
    if not isinstance(prompt, str) or not any(
            c.isprintable() and not c.isspace() for c in prompt):
        return

    current = local_name(sid)
    if path.exists():
        with state_lock(sid):
            st = load_state(sid)
            if st["disabled"]:
                return
            if current and not st["last_written"]:
                st["initial_name"] = current
                st["awaiting_initial_name"] = False
                save_state(sid, st)
        return

    with state_lock(sid):
        if path.exists() or not is_active():
            return
        st = load_state(sid)
        if current:
            # Codex 会在首轮提交前自动生成 name；它只是初始基线，
            # 不能视作用户手动改名，否则 Hook 会刚启用就停用自己。
            st["initial_name"] = current
            st["awaiting_initial_name"] = False
        else:
            st["awaiting_initial_name"] = True
        save_state(sid, st)


def read_for_write(connections, server, source):
    deadline = server.reset_deadline(DEFAULT_RPC_TIMEOUT)
    for attempt in range(2):
        try:
            return server, server.read_name(source["id"])
        except RpcDisconnected:
            timeout = deadline - time.monotonic()
            if attempt or timeout <= 0:
                raise
            server = connections.enter_context(AppServer(timeout=timeout))


def wait_for_codex_initial_name(sid, job_id, wait_sec):
    """首轮 Codex 内置异步起名可能延迟 20-30 秒落盘，先礼让等待其落盘后再覆盖，避免被反手覆写。"""
    if wait_sec <= 0:
        return
    deadline = time.monotonic() + wait_sec
    while time.monotonic() < deadline:
        if local_name(sid):
            time.sleep(0.5)
            return
        with state_lock(sid):
            if active_job(load_state(sid), job_id) is None:
                return
        time.sleep(1.0)


def write_title(connections, server, source, target, job_id):
    sid = source["id"]
    expected = source.get("name") or None
    changing = target != expected
    had_written = False
    with state_lock(sid):
        st = load_state(sid)
        had_written = bool(st["last_written"])
        pending = active_job(st, job_id)
        if pending and changing:
            st["unconfirmed_name"] = target
            save_state(sid, st)
    if not pending:
        finish_write(sid, job_id)
        return
    try:
        final = read_for_write(connections, server, source)
        enabled = final is not None and is_active() and config()["every"] > 0
    except Exception:
        finish_write(sid, job_id, unconfirmed_name=None)
        raise
    if not enabled:
        finish_write(sid, job_id, unconfirmed_name=None)
        return
    server, current = final
    if current != expected:
        # 首轮 fork 前 Codex 还没落盘默认标题（expected is None），fork 期间 Codex 异步写入了初始标题；
        # 此时插件尚未写入过任何标题，不应误判为用户手动改名。
        if expected is None and not had_written and current:
            expected = current
            changing = target != expected
        else:
            finish_write(sid, job_id, disabled=True, unconfirmed_name=None)
            log(event="disabled", why="renamed before write", sid=sid, expected=expected, current=current)
            return
    if not changing:
        from codex_desktop import available as desktop_available
        channel = None
        if desktop_available():
            try:
                # A previous independent server may already have saved this
                # title while Desktop still displays its old cached value.
                channel = server.set_name(sid, target, pending.get("turn_id"))
            except RpcError:
                finish_write(sid, job_id, unconfirmed_name=None)
                raise
        finish_write(sid, job_id)
        if channel:
            log(event="refreshed", sid=sid, title=target, channel=channel)
        else:
            log(event="unchanged", sid=sid, title=target)
        return
    try:
        channel = server.set_name(sid, target, pending.get("turn_id"))
    except RpcError:
        finish_write(sid, job_id, unconfirmed_name=None)
        raise
    finish_write(sid, job_id, last_written=target, unconfirmed_name=None)
    log(event="named", sid=sid, prev=expected, title=target, channel=channel)


def generate_for_job(server, sid, pending, cfg):
    job_id = pending["id"]

    def still_needed():
        with state_lock(sid):
            return active_job(load_state(sid), job_id) is not None

    source = server.read_thread(sid)
    current = source.get("name") or None
    with state_lock(sid):
        st = load_state(sid)
        job = active_job(st, job_id)
        if not job:
            return None
        updating_baseline = st["awaiting_initial_name"] or st["unconfirmed_name"] is not None
        if not accept_source_name(st, current):
            save_state(sid, st)
            log(event="disabled", why="renamed before fork", sid=sid, current=current)
            return None
        if updating_baseline:
            save_state(sid, st)

    prompt = build_prompt(cfg, current)
    model = cfg.get("title_model") or pending.get("model")
    effort = cfg.get("title_effort")
    reply = server.generate_title(
        source,
        pending["turn_id"],
        model,
        prompt,
        still_needed=still_needed,
        effort=effort,
    )
    if reply is None:
        return None
    title = extract_title(reply, current, max_chars=cfg["max_title_chars"])
    if not title:
        log(event="skip", why="invalid fork title", sid=sid, raw=reply[:200])
        return None
    return source, title


def run_writer(job):
    sid = session_key(job["session_id"])
    job_id = job["job_id"]
    cfg = config()
    with state_lock(sid):
        st = load_state(sid)
        pending = active_job(st, job_id)
        if not pending or pending.get("started"):
            return
        pending["started"] = True
        save_state(sid, st)

    with ExitStack() as connections:
        try:
            server = connections.enter_context(AppServer(timeout=TITLE_TIMEOUT))
            result = generate_for_job(server, sid, pending, cfg)
        except (OSError, RpcError) as exc:
            log(event="fail", why=str(exc)[:300], sid=sid)
            result = None
        if result is None:
            finish_write(sid, job_id)
            return
        source, title = result
        if (source.get("name") or None) is None:
            with state_lock(sid):
                had_written = bool(load_state(sid)["last_written"])
            if not had_written:
                wait_for_codex_initial_name(sid, job_id, cfg.get("first_turn_wait_sec", 35))
        try:
            with file_lock(write_lock_path(sid), timeout=2):
                write_title(connections, server, source, title, job_id)
        except (OSError, RpcError) as exc:
            finish_write(sid, job_id, unconfirmed_name=None)
            log(event="fail", why=str(exc)[:300], sid=sid)


def handle(payload, cfg):
    sid = session_key(payload.get("session_id"))
    turn = payload.get("turn_id")
    if not isinstance(turn, str) or not turn:
        return
    event = payload.get("hook_event_name", "Stop")
    from codex_desktop import available as desktop_available
    log(event="hook_received", hook_event=event, sid=sid, turn_id=turn,
        desktop_bridge_available=desktop_available())
    every = cfg["every"]
    if event == "UserPromptSubmit":
        if every > 0:
            observe_submit(sid, payload.get("prompt"))
        return
    if event != "Stop" or payload.get("stop_hook_active", False) is not False:
        return
    with state_lock(sid):
        st = load_state(sid)
        if st["disabled"] or st["seen_turn_id"] == turn:
            return
        st.update(turns=st["turns"] + 1, seen_turn_id=turn)
        turns = st["turns"]
        if every <= 0:
            due = False
        elif turns == 1:
            due = cfg["first_turn"]
        else:
            due = (turns % every == 0)
        observe = every > 0 and st["awaiting_initial_name"]
        save_state(sid, st)
    if not due:
        if observe:
            capture_initial_name(sid)
        return

    with file_lock(write_lock_path(sid), timeout=0):
        with state_lock(sid):
            st = load_state(sid)
            if st["seen_turn_id"] != turn or st["disabled"] or not is_active():
                return
            job_id = queue_review(st, turn, payload.get("model"))
            save_state(sid, st)
    spawn_writer(sid, job_id)


def main():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return 0
        if "--write" in sys.argv:
            run_writer(payload)
        elif is_active():
            handle(payload, config())
    except Exception as exc:
        log(event="fail", why=str(exc)[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
