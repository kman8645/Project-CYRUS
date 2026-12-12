from datetime import datetime


def greeting(now=None):
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return "Good morning."
    if 12 <= hour < 17:
        return "Good afternoon."
    return "Good evening."
