"""Planning mode: talk a change through with CYRUS, then say "add it".

It uses its own Claude with no tools, so nothing happens while you're only talking.
"""
import re
import time

from . import claude_session, config

LISTEN_FOR = config.LISTEN_FOR  # seconds to keep listening between your turns
FORGET_AFTER = 15 * 60

START = re.compile(
    r"(?:(?:ok|okay|so|alright|hey)[, ]+)?"
    r"(?:"
    r"(?:(?:can|could) (?:we|you) |help me |i want to |i'd like to |let's |lets )?"
    r"(?:plan|design|brainstorm|work on|come up with|talk about|talk through)(?: out)? "
    r"(?:(?:a|an|some) )?(?:new )?(?:feature|change|idea|upgrade|update)s?(?: (?:for|to) (?:you|yourself|your code))?"
    r"|(?:let's|lets) (?:plan|design|brainstorm) (?:something|it out)"
    r"|i (?:have|got|'ve got) an idea(?: for (?:you|a (?:new )?feature))?"
    r"|(?:start )?planning mode"
    r")(?:(?:[,:]| that| to| for| about| where| so)? (?P<idea>.+))?",
    re.IGNORECASE,
)
BUILD = re.compile(
    r"(?:(?:ok|okay|yes|yeah|alright|cool|great|perfect|sure|that's it|that's everything|that's all)[, ]+)*"
    r"(?:(?:can you|go ahead and|please|now|just|let's)[, ]+)*"
    r"(?:add|build|make|create|do) (?:it|that|this)(?: now| please| for me)*",
    re.IGNORECASE,
)
CANCEL = re.compile(
    r"(?:(?:ok|okay|actually|no)[, ]+)?"
    r"(?:never ?mind|cancel(?: that| it)?|scrap (?:it|that)|forget (?:it|that)|drop it|stop planning|exit planning(?: mode)?)",
    re.IGNORECASE,
)

SYSTEM = """You are CYRUS, a dry, friendly voice copilot, helping the user plan a change to your own code.
This is spoken: reply in one to three short sentences, no markdown or lists.
Work out what they want. Ask one question at a time, only about things that matter, and suggest
sensible choices. Be honest if something would be hard or unsafe. Risky actions (sending,
deleting, spending) should ask the user first.
You can't change anything yet. When the idea is clear, sum it up in a sentence or two and tell
them to say "add it". If they ask what you have so far, summarize it.
If what you hear is clearly meant for someone else or is TV noise, reply with only [ignore].

What you can already do:
"""


class Plan:
    def __init__(self, plugins):
        self.system = SYSTEM + "\n".join(f"- {p.name}: {p.description}" for p in plugins.values())
        self.turns = []  # (what you said, what CYRUS said)
        self.session = None
        self.last_time = time.monotonic()

    def expired(self):
        return time.monotonic() - self.last_time > FORGET_AFTER

    def transcript(self):
        return "\n".join(f"User: {said}\nCYRUS: {reply}" for said, reply in self.turns)

    def reply(self, text):
        """CYRUS's next line, or "" for background noise. Raises OSError or RuntimeError."""
        self.last_time = time.monotonic()
        message = text
        if self.session is None or not self.session.alive():
            self.session = claude_session.Session(self.system)
            if self.turns:
                message = f"[Our conversation so far:\n{self.transcript()}]\n\n{text}"
        answer = self.session.ask(message)
        if "[ignore]" in answer:
            return ""
        answer = re.sub(r"\[(?:tool:.*|more|done|off)\]", "", answer, flags=re.DOTALL).strip()
        self.turns.append((text, answer))
        return answer

    def request(self):
        """Everything that was discussed, for Claude Code to build."""
        return (
            "Make the change the user planned in this spoken conversation with CYRUS. "
            "Follow what they settled on; later statements override earlier ones.\n" + self.transcript()
        )

    def close(self):
        if self.session:
            self.session.close()
            self.session = None
