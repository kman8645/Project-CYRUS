from . import config, plugins
from .router import Router
from .unlock import is_locked


def main():
    loaded, errors = plugins.load_all(config.PLUGIN_DIR)
    for error in errors:
        print(f"Skipped plugin {error}")
    router = Router(loaded, locked=is_locked)
    print(f"CYRUS online. Tools: {', '.join(loaded)}. Type 'quit' to exit.")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if text.strip().lower() in ("quit", "exit"):
            break
        if reply := router.handle(text):
            print(reply)
        if router.shutdown:
            break


main()
