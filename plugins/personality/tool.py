from cyrus import personality


def run(new="", tweak="", reset=""):
    if reset:
        personality.reset()
        return "Back to my usual charming self."
    if new:
        personality.replace(new.strip())
        return "Done. New personality loaded."
    if tweak:
        personality.adjust(f"Be {tweak.strip()}.")
        return f"Got it. I'll be {tweak.strip()}."
    return "Change it how?"
