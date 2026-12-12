import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from cyrus import gui

ROOT = Path(__file__).resolve().parent.parent


def ask(chat, tool="Bash", args=None, request_id="r1"):
    chat.receive({
        "type": "control_request", "request_id": request_id,
        "request": {"subtype": "can_use_tool", "tool_name": tool, "input": args or {"command": "touch x"}},
    })


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.shown, self.sent = [], []
        self.chat = gui.Chat(self.shown.append)
        self.chat._write = self.sent.append

    def decision(self):
        return self.sent[-1]["response"]["response"]

    def test_the_launcher_uses_the_cyrus_symbol(self):
        self.assertIn("\nIcon=cyrus\n", (ROOT / "cyrus.desktop").read_text())
        svg = ET.parse(ROOT / "gui" / "cyrus.svg").getroot()
        # The window draws the same ring as the icon.
        ring = svg.find("{http://www.w3.org/2000/svg}path").get("d")
        self.assertIn(ring, (ROOT / "gui" / "Mark.qml").read_text())

    def test_nothing_runs_until_you_answer(self):
        ask(self.chat)
        self.assertEqual(self.shown[-1]["detail"], "touch x")
        self.assertEqual(self.sent, [])

    def test_allow_runs_exactly_what_was_shown(self):
        ask(self.chat)
        self.chat.handle({"type": "answer", "id": "r1", "allow": True})
        self.assertEqual(self.decision(), {"behavior": "allow", "updatedInput": {"command": "touch x"}})

    def test_anything_but_true_is_no(self):
        for allow in (False, "true", None):
            ask(self.chat)
            self.chat.handle({"type": "answer", "id": "r1", "allow": allow})
            self.assertEqual(self.decision()["behavior"], "deny")

    def test_withdrawn_or_unknown_questions_cannot_be_approved(self):
        ask(self.chat)
        self.chat.receive({"type": "control_cancel_request", "request_id": "r1"})
        self.chat.handle({"type": "answer", "id": "r1", "allow": True})
        self.assertEqual(self.sent, [])

    def test_too_long_to_show_is_refused(self):
        ask(self.chat, args={"command": "x" * (gui.SHOW_LIMIT + 1)})
        self.assertEqual(self.decision()["behavior"], "deny")
        self.assertEqual(self.shown, [])

    def test_the_mode_starts_manual_and_asks(self):
        self.assertFalse(gui.Chat(lambda m: None).auto)
        ask(self.chat)
        self.assertEqual(self.shown[-1]["type"], "ask")
        self.assertEqual(self.sent, [])

    def test_automatic_allows_without_asking(self):
        self.chat.handle({"type": "mode", "auto": True})
        ask(self.chat)
        self.assertEqual(self.decision(), {"behavior": "allow", "updatedInput": {"command": "touch x"}})
        self.assertEqual(self.shown, [])
        self.chat.handle({"type": "mode", "auto": False})
        ask(self.chat, request_id="r2")
        self.assertEqual(self.shown[-1]["type"], "ask")

    def test_automatic_still_refuses_too_long(self):
        self.chat.handle({"type": "mode", "auto": True})
        ask(self.chat, args={"command": "x" * (gui.SHOW_LIMIT + 1)})
        self.assertEqual(self.decision()["behavior"], "deny")

    def test_automatic_leaves_waiting_questions_and_survives_new_chat(self):
        ask(self.chat)
        self.chat.handle({"type": "mode", "auto": True})
        self.assertEqual(self.sent, [])
        self.chat.handle({"type": "new"})
        self.assertTrue(self.chat.auto)

    def test_hidden_characters_are_made_visible(self):
        self.assertEqual(gui.printable("a‮b\rc"), "a\\u202eb\\u000dc")

    def test_replies_stream_in(self):
        self.chat.receive({"type": "stream_event", "event": {
            "type": "content_block_delta", "delta": {"type": "text_delta", "text": "Fine."}}})
        self.assertEqual(self.shown, [{"type": "text", "text": "Fine."}])

    def stream(self, kind, **inner):
        self.chat.receive({"type": "stream_event", "event": {"type": kind, **inner}})

    def call(self, tool, args):
        self.chat.receive({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": tool, "input": args}]}})

    def result(self, content, error=False):
        self.chat.receive({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": content, "is_error": error}]}})

    def test_thinking_streams_in_apart_from_the_reply(self):
        self.stream("content_block_start", content_block={"type": "thinking"})
        for piece in ("Check the ", "disk."):
            self.stream("content_block_delta", delta={"type": "thinking_delta", "thinking": piece})
        self.stream("content_block_stop")
        self.assertEqual(self.shown, [
            {"type": "thinking", "text": "Check the", "new": True},
            {"type": "thinking", "text": "Check the disk.", "new": False},
        ])

    def test_a_secret_split_across_pieces_stays_hidden(self):
        self.stream("content_block_start", content_block={"type": "thinking"})
        for piece in ("The key is sk-abcdefgh", "ijklmnopqrstuvwx ", "so"):
            self.stream("content_block_delta", delta={"type": "thinking_delta", "thinking": piece})
        self.stream("content_block_stop")
        self.assertNotIn("abcdefgh", str(self.shown))
        self.assertIn("[hidden]", self.shown[-1]["text"])

    def test_shows_each_command_and_what_came_back(self):
        self.call("Bash", {"command": "ls /nope", "description": "List it"})
        self.assertEqual(self.shown[-1], {"type": "tool", "id": "t1", "title": "Bash: List it", "detail": "ls /nope"})
        self.result([{"type": "text", "text": "No such file"}], error=True)
        self.assertEqual(self.shown[-1], {"type": "result", "id": "t1", "text": "No such file", "error": True})

    def test_shows_which_file(self):
        self.call("Read", {"file_path": "/tmp/a.txt"})
        self.assertEqual(self.shown[-1]["title"], "Read /tmp/a.txt")

    def test_long_output_is_cut(self):
        self.result("x\n" * gui.SHOW_LIMIT)
        self.assertLess(len(self.shown[-1]["text"]), gui.SHOW_LIMIT + 100)

    def test_passwords_and_tokens_are_not_shown(self):
        for secret in (
            "PASSWORD=hunter2", '{"api_key": "hunter2"}', "curl -u alex:hunter2 x",
            "Authorization: Bearer hunter2hunter2", "https://alex:hunter2@example.com",
            "mysql --password hunter2", "nmcli dev wifi connect home password hunter2",
        ):
            self.call("Bash", {"command": secret})
            self.result(secret)
            self.assertNotIn("hunter2", str(self.shown), secret)

    def test_secret_files_are_not_shown_at_all(self):
        self.call("Read", {"file_path": "/home/k/project/.env"})
        self.result("hunter2")
        self.call("Write", {"file_path": "/home/k/.netrc", "content": "hunter2"})
        self.assertNotIn("hunter2", str(self.shown))

    def test_the_question_still_shows_exactly_what_will_run(self):
        ask(self.chat, args={"command": "export TOKEN=abc"})
        self.assertEqual(self.shown[-1]["detail"], "export TOKEN=abc")

    def test_asks_for_thinking_summaries(self):
        command = gui.command()
        self.assertEqual(command[command.index("--thinking-display") + 1], "summarized")
        self.assertNotIn("--thinking-display", gui.command(summaries=False))

    def test_same_limits_as_the_terminal(self):
        command = gui.command()
        self.assertEqual(command[command.index("--permission-mode") + 1], "manual")
        self.assertIn("Read(~/.config/cyrus/**)", command)
        self.assertIn("WebFetch", command)


if __name__ == "__main__":
    unittest.main()
