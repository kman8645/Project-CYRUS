from datetime import datetime

from cyrus import accounts, calendar_feed, config, mail, reminders
from cyrus.greeting import greeting
from cyrus.plugins import load_plugin


def ask(name, **args):
    try:
        return load_plugin(config.PLUGIN_DIR / name).run(**args)
    except Exception:
        return f"No {name} report."


def unread_total():
    total = 0
    for key, login in accounts.load().items():
        try:
            total += mail.unread_count(key, login)
        except mail.ERRORS:
            pass
    return total


def run():
    now = datetime.now()
    parts = [greeting(now), now.strftime("It's %-I:%M, %A %B %-d."), ask("weather"), ask("system", what="battery")]
    if calendar_feed.connected():
        parts.append(ask("calendar", day="today"))
    if count := unread_total():
        parts.append(f"{count} unread email{'s' if count > 1 else ''}.")
    items = reminders.pending()
    if items:
        first = items[0]
        when = datetime.fromtimestamp(first["due"]).strftime("%-I:%M %p")
        parts.append(f"{len(items)} reminder{'s' if len(items) > 1 else ''}. Next: {first['message'] or 'timer'} at {when}.")
    else:
        parts.append("No reminders.")
    return " ".join(parts)
