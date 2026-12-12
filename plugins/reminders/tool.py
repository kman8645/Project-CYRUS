from datetime import datetime, timedelta

from cyrus import reminders

WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
         "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30}
SECONDS = {"second": 1, "minute": 60, "hour": 3600}


def clock(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%-I:%M %p")


def run(amount=None, unit="minutes", at=None, message="", action=None):
    if action and action.lower() in ("list", "show", "what are"):
        items = reminders.pending()
        if not items:
            return "Nothing scheduled."
        return " ".join(f"{i['message'] or 'Timer'} at {clock(i['due'])}." for i in items[:5])
    if action and action.lower() in ("cancel", "clear"):
        count = reminders.cancel_all()
        return f"Cancelled {count}." if count else "Nothing to cancel."
    message = (message or "").strip()
    if at:
        now = datetime.now()
        hour, minute = (int(x) for x in str(at).split(":"))
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
        seconds = (due - now).total_seconds()
    else:
        text = str(amount or "").lower()
        number = WORDS.get(text) or (int(text) if text.isdigit() else 0)
        seconds = number * SECONDS.get(str(unit).lower().rstrip("s"), 0)
    if not 0 < seconds <= 7 * 86400:
        return "When should that be?"
    item = reminders.add(seconds, message)
    return f"{'Reminder' if message else 'Timer'} set for {clock(item['due'])}."
