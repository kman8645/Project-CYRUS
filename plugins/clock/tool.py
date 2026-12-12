from datetime import datetime


def run(what="time"):
    now = datetime.now()
    if what.lower() == "date":
        return now.strftime("%A, %B %-d.")
    return now.strftime("%-I:%M %p.")
