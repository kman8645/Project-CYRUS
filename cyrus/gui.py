"""Connects the CYRUS window (gui/shell.qml) to Claude Code.

One JSON object per line. The window sends send, answer, stop, new and mode; it gets back
text, thinking, tool, result, ask, cancel, done and error. Nothing that needs permission
runs until the window answers an "ask". When Claude can't be reached, the local chat
model answers instead, and it can't run anything.
"""
import json
import os
import re
import subprocess
import sys
import threading
import uuid

from . import app, humor, llm
from .redact import HIDDEN, redact, sensitive

# These need their own screens, which the window doesn't have.
NOT_IN_WINDOW = ("AskUserQuestion", "EnterPlanMode", "ExitPlanMode")
SHOW_LIMIT = 20000


def command(summaries=True):
    return app.command(
        [
            *NOT_IN_WINDOW,
            "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",
            "--include-partial-messages",
            # Without this the thinking arrives empty.
            *(["--thinking-display", "summarized"] if summaries else []),
            # Permission questions arrive on stdout and are answered on stdin.
            "--permission-prompt-tool", "stdio",
        ],
        window=True,
    )


def printable(text):
    """Show control and text-direction characters, which could disguise what a command does."""
    return "".join(
        c if c in "\n\t" or c.isprintable() else f"\\u{ord(c):04x}"
        for c in str(text)
    )


def describe(tool, args):
    """(title, details) for something Claude wants to do."""
    if tool == "Bash":
        return args.get("description") or "Run a command", printable(args.get("command", ""))
    path = args.get("file_path", "")
    if tool == "Write":
        return f"Write {printable(path)}", printable(args.get("content", ""))
    if tool == "Edit":
        old = "\n".join("- " + line for line in str(args.get("old_string", "")).split("\n"))
        new = "\n".join("+ " + line for line in str(args.get("new_string", "")).split("\n"))
        title = f"Edit {printable(path)}" + (" (every match)" if args.get("replace_all") else "")
        return title, printable(f"{old}\n{new}")
    if tool == "Read":
        return "Read a file", printable(path)
    return f"Use {tool}", printable(json.dumps(args, indent=2))


def shown(text):
    """Text for the work display: secrets hidden, and cut off if it's enormous."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", str(text).replace("\r\n", "\n"))
    text = printable(redact(text[:SHOW_LIMIT * 2]))
    if len(text) > SHOW_LIMIT:
        text = text[:SHOW_LIMIT] + "\n(the rest is too long to show)"
    return text


def activity(tool, args):
    """(title, details) of a tool call, for the work display."""
    if sensitive(args) and tool in ("Write", "Edit"):
        return shown(f"{tool} {args.get('file_path', '')}"), "(contents hidden: may hold a password or key)"
    title, detail = describe(tool, args)
    if tool == "Bash":
        return shown(f"Bash: {title}")[:200], shown(args.get("command", ""))
    if tool == "Read":
        return shown(f"Read {args.get('file_path', '')}"), ""
    if tool in ("Write", "Edit"):
        return shown(title), shown(detail)
    # Redact each value before it's turned into JSON, then the whole thing by name.
    clean = {k: redact(v) if isinstance(v, str) else v for k, v in args.items()}
    return tool, shown(json.dumps(clean, indent=2))


class Chat:
    def __init__(self, emit):
        self.emit = emit
        self.process = None
        self.asking = {}  # request id -> the exact input shown to you
        self.lock = threading.Lock()
        self.thought = ""  # the thinking being written now
        self.thought_shown = ""
        self.secret = set()  # tool calls whose output stays hidden
        self.summaries = True
        self.heard = False  # whether this Claude Code process has said anything
        self.unsent = None  # the last message, in case it has to be sent again
        self.offline = False  # set while the local model is standing in for Claude
        self.offline_history = []  # only what was said offline
        self.waiting = None  # marks the local reply being written, so it can be stopped
        self.auto = False  # Automatic mode: always starts off, never saved

    def _start(self):
        app.WORKSPACE.mkdir(parents=True, exist_ok=True)
        # An API key in the environment would be billed instead of the subscription.
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        self.heard = False
        self.process = subprocess.Popen(
            command(self.summaries), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, env=env, cwd=app.WORKSPACE,
        )
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def _read(self, process):
        for line in process.stdout:
            if process is not self.process:
                return  # a chat that was closed
            self.heard = True
            try:
                self.receive(json.loads(line))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        process.wait()
        if process is self.process:
            self.close()
            if not self.heard and self.summaries and self.unsent:
                # An older or newer Claude Code may not know --thinking-display. Go without.
                self.summaries = False
                self._start()
                self._write(self.unsent)
                return
            self.emit({"type": "error", "text": "Claude Code stopped. Send a message to start again."})

    def _write(self, message):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            except (OSError, AttributeError, ValueError):
                self.emit({"type": "error", "text": "Couldn't reach Claude Code."})

    def receive(self, event):
        """Turn one of Claude Code's events into what the window shows."""
        kind = event.get("type")
        if event.get("parent_tool_use_id"):
            if kind not in ("control_request", "assistant", "user"):
                return  # a helper's own chatter (its tool calls are still shown)
        if kind == "stream_event":
            inner = event["event"]
            if inner["type"] == "content_block_start":
                self.thought = self.thought_shown = ""
                if inner["content_block"]["type"] == "text":
                    self.emit({"type": "start"})
            elif inner["type"] == "content_block_delta":
                delta = inner["delta"]
                if delta["type"] == "text_delta":
                    self.emit({"type": "text", "text": delta["text"]})
                elif delta["type"] == "thinking_delta":
                    self.thought += delta["thinking"]
                    self._think()
            elif inner["type"] == "content_block_stop" and self.thought:
                self._think(finished=True)
                self.thought = self.thought_shown = ""
        elif kind == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "tool_use":
                    if sensitive(block["input"]):
                        self.secret.add(block["id"])
                    title, detail = activity(block["name"], block["input"])
                    self.emit({"type": "tool", "id": block["id"], "title": title, "detail": detail})
        elif kind == "user":
            content = event["message"]["content"]
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_result":
                    self._result(block)
        elif kind == "control_request":
            request = event["request"]
            if request["subtype"] != "can_use_tool":
                return
            title, detail = describe(request["tool_name"], request["input"])
            if len(detail) > SHOW_LIMIT:
                # Never approve what you couldn't see.
                self._reply(event["request_id"], {"behavior": "deny", "message": "Too long to show. Do it in smaller steps."})
                return
            if self.auto:
                # Automatic mode: same reply as the Allow button. The work display still shows the call.
                self._reply(event["request_id"], {"behavior": "allow", "updatedInput": request["input"]})
                return
            self.asking[event["request_id"]] = request["input"]
            self.emit({"type": "ask", "id": event["request_id"], "title": printable(title), "detail": detail})
        elif kind == "control_cancel_request":
            self.asking.pop(event["request_id"], None)
            self.emit({"type": "cancel", "id": event["request_id"]})
        elif kind == "result":
            if event.get("is_error") and event.get("subtype") == "success":
                error = str(event.get("result", "Something went wrong."))[:500]
                if self.unsent and llm.CONNECTION_ERROR.search(error):
                    self._offline(self.unsent["message"]["content"])
                    return
                self.emit({"type": "error", "text": error})
            elif not event.get("is_error"):
                self.offline = False
            self.emit({"type": "done"})

    def _think(self, finished=False):
        """Show the thinking so far. All of it each time, so a secret split in two is still caught."""
        text = self.thought
        if not finished:
            # Hold back the last word until it's whole.
            text = text[:max(text.rfind(" "), text.rfind("\n")) + 1]
        text = shown(text).strip()
        if text and text != self.thought_shown:
            self.emit({"type": "thinking", "text": text, "new": not self.thought_shown})
            self.thought_shown = text

    def _result(self, block):
        content = block.get("content") or ""
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") if part.get("type") == "text" else f"({part.get('type')})"
                for part in content
            )
        if block["tool_use_id"] in self.secret:
            text = f"{HIDDEN} (may hold a password or key)"
        else:
            text = shown(content).rstrip() or "(no output)"
        self.emit({"type": "result", "id": block["tool_use_id"], "text": text, "error": bool(block.get("is_error"))})

    def _reply(self, request_id, response):
        self._write({
            "type": "control_response",
            "response": {"subtype": "success", "request_id": request_id, "response": response},
        })

    def _offline(self, text):
        """Answer with the local model. It's slow, so Stop and New chat keep working meanwhile."""
        self.asking = {}
        self.waiting = ticket = object()
        threading.Thread(target=self._chat_locally, args=(text, ticket), daemon=True).start()

    def _chat_locally(self, text, ticket):
        try:
            answer = llm.chat_locally(text, humor.level(), self.offline_history)
        except llm.Unavailable:
            answer = None
        if ticket is not self.waiting:
            return  # stopped, or a new chat
        self.waiting = None
        if answer is None:
            self.emit({"type": "error", "text": llm.NO_MODELS})
            return
        self.offline_history = (self.offline_history + [(text, answer)])[-6:]
        first, self.offline = not self.offline, True
        self.emit({"type": "start"})
        self.emit({"type": "text", "text": f"{llm.OFFLINE_NOTICE}\n\n{answer}" if first else answer})
        self.emit({"type": "done"})

    def handle(self, message):
        """One request from the window."""
        kind = message.get("type")
        if kind == "send" and message.get("text", "").strip():
            if not llm.reachable():
                self._offline(message["text"])
                return
            if self.process is None or self.process.poll() is not None:
                self._start()
            self.unsent = {"type": "user", "message": {"role": "user", "content": message["text"]}}
            self._write(self.unsent)
        elif kind == "answer":
            args = self.asking.pop(message.get("id"), None)
            if args is None:
                return  # already answered or withdrawn
            if message.get("allow") is True:
                self._reply(message["id"], {"behavior": "allow", "updatedInput": args})
            else:
                self._reply(message["id"], {"behavior": "deny", "message": "The user said no."})
        elif kind == "mode":
            # Only new requests are affected; questions already showing stay for you to answer.
            self.auto = message.get("auto") is True
        elif kind == "stop" and self.waiting:
            self.waiting = None
            self.emit({"type": "done"})
        elif kind == "stop" and self.process is not None:
            self._write({"type": "control_request", "request_id": str(uuid.uuid4()), "request": {"subtype": "interrupt"}})
        elif kind == "new":
            self.waiting = None
            self.offline_history = []
            self.close()

    def close(self):
        process, self.process = self.process, None
        self.asking = {}
        if process is not None:
            process.kill()


def main():
    out = threading.Lock()

    def emit(message):
        with out:
            print(json.dumps(message), flush=True)

    chat = Chat(emit)
    try:
        for line in sys.stdin:  # ends when the window closes
            try:
                chat.handle(json.loads(line))
            except (ValueError, AttributeError, OSError) as e:
                emit({"type": "error", "text": str(e)})
    finally:
        chat.close()


if __name__ == "__main__":
    main()
