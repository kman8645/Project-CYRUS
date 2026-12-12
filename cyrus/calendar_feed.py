"""Reads your calendar: iCloud with an app password, or any private .ics link. Read-only."""
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import accounts

# One link per line. The link is a secret, so it lives outside the project.
LINKS_FILE = Path.home() / ".config" / "cyrus" / "calendar_links"
MAX_BYTES = 5_000_000
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def links():
    try:
        lines = LINKS_FILE.read_text().split()
    except OSError:
        return []
    lines = [x.replace("webcal://", "https://", 1) for x in lines]
    return [x for x in lines if x.startswith("https://")]


def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return response.read(MAX_BYTES)


def connected():
    return bool(links() or "icloud" in accounts.load())


def _icloud(login):
    import caldav  # imported here so CYRUS works without it

    return caldav.DAVClient(
        url="https://caldav.icloud.com/", username=login["email"], password=login["password"], timeout=15
    )


def count_icloud_calendars(login):
    with _icloud(login) as client:
        return len(client.principal().calendars())


def icloud_data(login, start, days):
    """The .ics text of each iCloud event in the range. Only ever searches."""
    first = datetime.combine(start, time.min).astimezone()
    found, worked, error = [], False, None
    with _icloud(login) as client:
        for calendar in client.principal().calendars():
            try:
                results = calendar.search(start=first, end=first + timedelta(days=days), event=True, expand=False)
                found += [item.data for item in results]
                worked = True
            except Exception as e:  # reminder lists refuse event searches
                error = e
    if error and not worked:
        raise OSError("couldn't read iCloud calendar") from error
    return found


def day_range(day, today=None):
    """(first date, number of days, spoken label) for "today", "friday", "this week"..."""
    today = today or date.today()
    text = (day or "today").lower().strip()
    if "week" in text:
        return today, 7, "this week"
    if text == "tomorrow":
        return today + timedelta(days=1), 1, "tomorrow"
    if text in WEEKDAYS:
        return today + timedelta(days=(WEEKDAYS.index(text) - today.weekday()) % 7), 1, f"on {text.title()}"
    return today, 1, "today"


def events(data, start, days):
    """[(start datetime, all day?, title)] from the text of an .ics file, repeats included."""
    # Imported here so the rest of CYRUS works without these installed.
    import icalendar
    import recurring_ical_events

    calendar = icalendar.Calendar.from_ical(data)
    first = datetime.combine(start, time.min).astimezone()
    found = []
    for event in recurring_ical_events.of(calendar).between(first, first + timedelta(days=days)):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        when = event["DTSTART"].dt
        all_day = not isinstance(when, datetime)
        when = datetime.combine(when, time.min).astimezone() if all_day else when.astimezone()
        title = " ".join(str(event.get("SUMMARY", "Untitled")).split())[:100]
        found.append((when, all_day, title))
    return sorted(found)


def summary(day="today"):
    """A spoken summary. Raises if the calendar can't be read."""
    start, days, label = day_range(day)
    found = []
    for link in links():
        found += events(fetch(link), start, days)
    if login := accounts.load().get("icloud"):
        for data in icloud_data(login, start, days):
            found += events(data, start, days)
    found = list(set(found))  # the same calendar may be connected both ways
    if not found:
        return f"Nothing on your calendar {label}."
    parts = []
    for when, all_day, title in sorted(found)[:8]:
        moment = "all day" if all_day else "at " + when.strftime("%-I:%M %p")
        if days > 1:
            moment = when.strftime("%A ") + moment
        parts.append(f"{title}, {moment}.")
    extra = f" Plus {len(found) - 8} more." if len(found) > 8 else ""
    return f"{len(found)} thing{'s' if len(found) > 1 else ''} {label}. " + " ".join(parts) + extra
