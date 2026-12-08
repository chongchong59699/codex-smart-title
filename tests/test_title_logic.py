import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))
SPEC = importlib.util.spec_from_file_location("smart_title_hook", ROOT / "hooks" / "on-stop.py")
hook = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hook)
from codex_desktop import DesktopTitleError
from codex_rpc import AppServer, RpcError


class TitleLogicTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for field, value in {
            "VAR": self.root, "STATE": self.root / "state", "LOG": self.root / "log.jsonl",
            "FLAG": self.root / "ENABLED", "CONFIG": self.root / "config.json",
        }.items():
            context = patch.object(hook, field, value)
            context.start()
            self.addCleanup(context.stop)
        context = patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_APP_TOOLS_PIPE_PATH": ""})
        context.start()
        self.addCleanup(context.stop)
        hook.FLAG.touch()

    def test_initial_automatic_name_is_a_baseline(self):
        with patch.object(hook, "local_name", return_value="Codex 自动名称"):
            hook.observe_submit("test-chat", "用户提出一个任务")
        state = hook.load_state("test-chat")
        self.assertEqual(state["initial_name"], "Codex 自动名称")
        self.assertFalse(state["disabled"])
        self.assertTrue(hook.accept_source_name(state, "Codex 自动名称"))

    def test_late_initial_name_is_accepted_before_first_write(self):
        with patch.object(hook, "local_name", return_value=None):
            hook.observe_submit("test-chat", "用户提出一个任务")
        state = hook.load_state("test-chat")
        self.assertTrue(state["awaiting_initial_name"])
        self.assertTrue(hook.accept_source_name(state, "延迟生成的默认名称"))
        self.assertFalse(state["disabled"])

    def test_manual_rename_disables_maintenance(self):
        state = hook.load_state("test-chat")
        state.update(initial_name="原始名称", last_written="(进行中) 原始任务", write_job={"id": "old-job"})
        self.assertFalse(hook.accept_source_name(state, "用户自定义名称"))
        self.assertTrue(state["disabled"])
        self.assertIsNone(state["write_job"])

    def test_safe_legacy_migration_reactivates_only_never_written_state(self):
        path = hook.state_path("test-chat")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"version": 1, "disabled": True, "turns": 0}), encoding="utf-8")
        self.assertFalse(hook.load_state("test-chat")["disabled"])
        path.write_text(json.dumps({"version": 1, "disabled": True, "turns": 2, "last_written": "已写过"}), encoding="utf-8")
        self.assertTrue(hook.load_state("test-chat")["disabled"])

    def test_stop_with_no_transcript_path_still_queues_and_deduplicates(self):
        payload = {"session_id": "test-chat", "turn_id": "test-turn", "hook_event_name": "Stop", "transcript_path": None}
        with patch.object(hook, "spawn_writer") as writer:
            hook.handle(payload, hook.config())
            hook.handle(payload, hook.config())
        writer.assert_called_once()
        self.assertEqual(hook.load_state("test-chat")["turns"], 1)

    def test_title_format_and_control_characters(self):
        self.assertEqual(hook.extract_title("TITLE: (进行中) BUG-接口排查"), "(进行中) BUG-接口排查")
        self.assertEqual(hook.extract_title("只有解释，没有标题前缀"), "")
        self.assertEqual(hook.extract_title("TITLE: bad\tcontrol"), "")
        self.assertEqual(hook.extract_title("TITLE: " + "字" * 50), "字" * 40)

    def test_cli_routing_uses_standard_name_rpc(self):
        server = AppServer()
        server.call = Mock()
        self.assertEqual(server.set_name("test-chat", "测试标题"), "app-server")
        server.call.assert_called_once_with("thread/name/set", {"threadId": "test-chat", "name": "测试标题"})

    def test_desktop_failure_does_not_silently_write_through_cli(self):
        server = AppServer()
        server.call = Mock()
        with patch.dict(os.environ, {"CODEX_APP_TOOLS_PIPE_PATH": "test-pipe"}), \
                patch("codex_desktop.set_title", side_effect=DesktopTitleError("disconnected")):
            with self.assertRaises(RpcError):
                server.set_name("test-chat", "测试标题")
        server.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
