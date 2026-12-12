"""Reads mail over IMAP. Read-only: the inbox is opened that way, so nothing is even marked read."""
import email
import email.policy
import html
import imaplib
import re
from contextlib import contextmanager
from email.utils import parseaddr

from . import accounts

ERRORS = (OSError, imaplib.IMAP4.error, UnicodeError, ValueError)


@contextmanager
def inbox(key, login):
    connection = imaplib.IMAP4_SSL(accounts.ACCOUNTS[key][1], timeout=15)
    try:
        connection.login(login["email"], login["password"])
        status, _ = connection.select("INBOX", readonly=True)
        if status != "OK":
            raise imaplib.IMAP4.error("couldn't open the inbox")
        yield connection
    finally:
        try:
            connection.logout()
        except ERRORS:
            pass


def _search(connection, *criteria):
    """Message ids, oldest first."""
    status, data = connection.uid("search", None, *criteria)
    if status != "OK":
        raise imaplib.IMAP4.error("search failed")
    return data[0].split() if data and data[0] else []


def _fetch(connection, uid, part):
    status, data = connection.uid("fetch", uid, f"({part})")
    for item in data if status == "OK" else []:
        if isinstance(item, tuple):
            return email.message_from_bytes(item[1], policy=email.policy.default)
    raise imaplib.IMAP4.error("fetch failed")


def _clean(text, limit):
    """One line, with nothing that looks like a CYRUS tool request or tag."""
    return " ".join(str(text).split()).replace("[", "(").replace("]", ")")[:limit]


def sender_of(message):
    name, address = parseaddr(str(message.get("From", "")))
    return _clean(name or address or "someone", 60)


def subject_of(message):
    return _clean(message.get("Subject") or "no subject", 100)


def body_of(message):
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        text = part.get_content()
    except (LookupError, ValueError):
        return ""
    if part.get_content_subtype() == "html":
        text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return " ".join(text.split())[:4000]


def unread_count(key, login):
    with inbox(key, login) as connection:
        return len(_search(connection, "UNSEEN"))


def unread(key, login, limit=3):
    """(how many, [(sender, subject)] newest first)."""
    with inbox(key, login) as connection:
        ids = _search(connection, "UNSEEN")
        newest = []
        for uid in reversed(ids[-limit:]):
            message = _fetch(connection, uid, "BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)]")
            newest.append((sender_of(message), subject_of(message)))
        return len(ids), newest


def unread_messages(key, login, limit=15):
    """The newest unread emails with the start of each, for judging which matter."""
    with inbox(key, login) as connection:
        found = []
        for uid in reversed(_search(connection, "UNSEEN")[-limit:]):
            message = _fetch(connection, uid, "BODY.PEEK[]<0.20000>")
            found.append({"from": sender_of(message), "subject": subject_of(message), "body": body_of(message)[:300]})
        return found


def latest(key, login, sender=""):
    """The newest email (optionally from someone), as a dict, or None."""
    wanted = re.sub(r"[^\w@.+ -]", "", sender.encode("ascii", "ignore").decode()).strip()
    if sender and not wanted:
        return None
    with inbox(key, login) as connection:
        ids = _search(connection, "FROM", f'"{wanted}"') if wanted else _search(connection, "ALL")
        if not ids:
            return None
        # Only the first 200 KB, so a huge attachment isn't downloaded.
        message = _fetch(connection, ids[-1], "BODY.PEEK[]<0.200000>")
        date = message.get("Date")
        when = getattr(date, "datetime", None)
        return {
            "from": sender_of(message), "subject": subject_of(message), "body": body_of(message),
            "time": when.timestamp() if when else 0,
        }
