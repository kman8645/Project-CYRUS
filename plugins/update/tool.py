from cyrus import update


def prepare():
    """Look at origin first, so the question says what would be pulled."""
    try:
        found = update.plan()
    except ValueError as e:
        return str(e), None
    if not found.behind and not found.public:
        return "I'm already up to date.", None
    return f"{update.describe(found)} Pull it?", {}


def run():
    return update.pull()
