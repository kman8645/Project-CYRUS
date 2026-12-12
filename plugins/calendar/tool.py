from cyrus import calendar_feed


def run(day="today"):
    if not calendar_feed.connected():
        return "No calendar connected yet."
    try:
        return calendar_feed.summary(day or "today")
    except ImportError:
        return "The calendar libraries aren't installed."
    except Exception:  # the network and calendar libraries raise many kinds
        return "I couldn't read your calendar."
