from cyrus import accounts, llm, mail, memory


def pick(account):
    """The connected accounts the user meant."""
    connected = accounts.load()
    name = account.lower().replace(" ", "")
    if name in ("icloud", "apple"):
        return {k: v for k, v in connected.items() if k == "icloud"}
    if name in ("school", "gmail", "google"):
        return {k: v for k, v in connected.items() if k == "school"}
    return connected


def list_unread(chosen):
    parts = []
    for key, login in chosen.items():
        label = accounts.ACCOUNTS[key][0]
        try:
            count, newest = mail.unread(key, login)
        except mail.ERRORS:
            parts.append(f"I couldn't reach your {label} mail.")
            continue
        if not count:
            parts.append(f"Nothing new in {label}.")
            continue
        items = " ".join(f"{who}: {subject}." for who, subject in newest)
        parts.append(f"{count} unread in {label}. Newest: {items}")
    return " ".join(parts)


def read_latest(chosen, sender):
    found, failed = [], []
    for key, login in chosen.items():
        try:
            if message := mail.latest(key, login, sender):
                found.append(message)
        except mail.ERRORS:
            failed.append(accounts.ACCOUNTS[key][0])
    if not found:
        if failed:
            return f"I couldn't reach your {' or '.join(failed)} mail."
        return f"No email from {sender}." if sender else "Your inbox is empty."
    message = max(found, key=lambda m: m["time"])
    header = f"From {message['from']}: {message['subject']}."
    try:
        return f"{header} {llm.summarize_email(message)}"
    except llm.Unavailable:
        return f"{header} I couldn't summarize it right now."


def important(chosen):
    messages, failed = [], []
    for key, login in chosen.items():
        try:
            messages += mail.unread_messages(key, login)
        except mail.ERRORS:
            failed.append(accounts.ACCOUNTS[key][0])
    note = f" I couldn't reach your {' or '.join(failed)} mail." if failed else ""
    if not messages:
        return note.strip() or "No unread email, so nothing important."
    try:
        return llm.important_emails(messages, memory.facts()) + note
    except llm.Unavailable:
        return "I couldn't sort through them right now."


def run(account="", sender="", latest="", important_only=""):
    chosen = pick(account or "")
    if not chosen:
        return "That email isn't connected yet."
    if sender or latest:
        return read_latest(chosen, (sender or "").strip())
    if important_only:
        return important(chosen)
    return list_unread(chosen)
