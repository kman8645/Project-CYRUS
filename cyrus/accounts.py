"""Mail and calendar logins. Set them up in a terminal with:  .venv/bin/python -m cyrus.accounts

Uses app passwords, stored outside the project in a file only you can read.
"""
import getpass
import json
import os
from pathlib import Path

FILE = Path.home() / ".config" / "cyrus" / "accounts.json"

# key: (spoken name, IMAP server, where to get an app password)
ACCOUNTS = {
    "icloud": ("iCloud", "imap.mail.me.com", "account.apple.com > Sign-In and Security > App-Specific Passwords"),
    "school": ("school", "imap.gmail.com", "myaccount.google.com/apppasswords (signed in to your school account)"),
}


def load():
    try:
        data = json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if k in ACCOUNTS}


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = FILE.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f)
    temp.replace(FILE)


def main():
    from . import calendar_feed, mail

    data = load()
    print("Connect your accounts to CYRUS. It only reads; it never sends or deletes.")
    print("Use APP PASSWORDS, not your normal ones. Typing stays hidden.\n")
    for key, (label, _, where) in ACCOUNTS.items():
        print(f"--- {label} mail" + (" and calendar" if key == "icloud" else "") + (" (already connected)" if key in data else ""))
        print(f"Get an app password at: {where}")
        address = input("Email address (Enter to skip): ").strip()
        if not address:
            print()
            continue
        password = getpass.getpass("App password: ").replace(" ", "").strip()
        login = {"email": address, "password": password}
        try:
            count = mail.unread_count(key, login)
        except mail.ERRORS as e:
            print(f"Couldn't sign in, so nothing was saved: {e}\n")
            continue
        data[key] = login
        save(data)
        print(f"Mail works: {count} unread.")
        if key == "icloud":
            try:
                print(f"Calendar works: found {calendar_feed.count_icloud_calendars(login)} calendars.")
            except Exception as e:  # the library raises many kinds
                print(f"Mail is saved, but the calendar failed: {type(e).__name__}")
        print()
    print("Connected: " + (", ".join(ACCOUNTS[k][0] for k in data) or "nothing yet"))


if __name__ == "__main__":
    main()
