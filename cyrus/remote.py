"""Remote control between your own paired computers, over Tailscale only.

    python -m cyrus.remote pair THIS-NAME OTHER-NAME OTHER-TAILSCALE-IP   # asks for a shared phrase
    python -m cyrus.remote list
    python -m cyrus.remote unpair OTHER-NAME

The listener is off until you say "turn on remote control" and is off again after a restart.
Every request is signed (HMAC) with a secret the two computers share. The target decides for
itself how risky a request is and never trusts the sender's word: only requests it judges harmless
and that the sender's user approved run straight away. Everything else waits for a spoken yes
on the target's own screen. Only plugin rules run: no Claude, no models, no shell.
"""
import difflib
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import chain, config
from . import plugins as loader

PAIRS_FILE = Path.home() / ".config" / "cyrus" / "remote.json"  # secrets: outside the project
PORT = 8765
MAX_AGE = 60  # seconds a signed request stays valid
MAX_BODY = 4096
MAX_TEXT = 300
MAX_PENDING = 5
PENDING_FOR = 300  # seconds a risky request waits for a yes
ITERATIONS = 200_000
TAILNET = ipaddress.ip_network("100.64.0.0/10")

HARMLESS_KIND = "harmless"
RISKY_KIND = "risky"
# Plugins that may run once the sender's user approved. Anything else, or anything unmatched, is risky.
HARMLESS_PLUGINS = {"apps", "volume", "brightness", "clock", "weather", "media", "workspace"}
# A plugin declaring any of these is never harmless, even if it is on the list above.
DANGEROUS = {
    "install-software", "write-settings", "system-settings", "write-code", "filesystem",
    "mail-read", "calendar-read", "drive-read", "drive-write", "power-off", "suspend",
}
DENIED = (401, "denied", "Not allowed.")

_lock = threading.Lock()
_seen = {}  # nonce -> time, to refuse a replayed request
_pending = []  # (time, sender, text): risky requests waiting for a yes on this computer
_loaded = None
_server = None


def _plugins():
    global _loaded
    if _loaded is None:
        _loaded = loader.load_all(config.PLUGIN_DIR)[0]
    return _loaded


def match(text, plugins):
    """The first plugin whose pattern fits the whole sentence, as (plugin, args), like the router."""
    for plugin in plugins.values():
        for pattern in plugin.patterns:
            if m := pattern.fullmatch(text):
                return plugin, m.groupdict()
    return None


def classify(text, plugins=None):
    """HARMLESS_KIND only for one plain request that a listed, safe plugin handles. Else RISKY_KIND."""
    plugins = _plugins() if plugins is None else plugins
    text = text.strip().rstrip(".?!")
    if not text or chain.needs_claude(text):
        return RISKY_KIND
    found = match(text, plugins)
    if not found:
        return RISKY_KIND
    plugin = found[0]
    if plugin.name not in HARMLESS_PLUGINS or plugin.confirm or not plugin.claude:
        return RISKY_KIND
    if DANGEROUS & set(plugin.permissions):
        return RISKY_KIND
    return HARMLESS_KIND


def execute(text, confirmed=False):
    """Run one sentence by plugin rules only. Never the remote plugin itself, never chained."""
    from .router import Router

    text = text.strip().rstrip(".?!")
    plugins = _plugins()
    found = None if chain.needs_claude(text) else match(text, plugins)
    if not found or found[0].name == "remote":
        return "I can't do that remotely."
    return Router(plugins)._run(found[0].name, found[1], text, confirmed=confirmed)


# --- pairing -----------------------------------------------------------------------------

def pairs():
    try:
        data = json.loads(PAIRS_FILE.read_text())
        return {"name": str(data.get("name", "")), "devices": dict(data.get("devices", {}))}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"name": "", "devices": {}}


def device_name():
    return pairs()["name"] or socket.gethostname().split(".")[0].lower()


def pair(me, other, address, phrase):
    """Both computers run this with the same phrase, so they derive the same secret. Nothing is printed."""
    me, other = me.strip().lower(), other.strip().lower()
    if not me or not other or me == other:
        raise ValueError("Give two different device names.")
    if len(phrase) < 12:
        raise ValueError("Use a pairing phrase of at least 12 characters.")
    if ipaddress.ip_address(address) not in TAILNET:
        raise ValueError("That is not a Tailscale address.")
    salt = ("cyrus-remote:" + ":".join(sorted([me, other]))).encode()
    secret = hashlib.pbkdf2_hmac("sha256", phrase.encode(), salt, ITERATIONS)
    data = pairs()
    data["name"] = me
    data["devices"][other] = {"secret": secret.hex(), "address": address}
    PAIRS_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(PAIRS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)


def unpair(other):
    data = pairs()
    if data["devices"].pop(other.strip().lower(), None) is None:
        return False
    fd = os.open(PAIRS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    return True


def resolve(spoken):
    """The paired device a spoken name means, allowing for misheard words. None if there isn't one."""
    names = {n.replace(" ", ""): n for n in pairs()["devices"]}
    wanted = "".join(c for c in spoken.lower() if c.isalnum())
    if wanted in names:
        return names[wanted]
    close = difflib.get_close_matches(wanted, names, n=1, cutoff=0.75)
    return names[close[0]] if close else None


# --- the sending side --------------------------------------------------------------------

def sign(secret, body):
    return hmac.new(secret, body, hashlib.sha256).hexdigest()


def send(name, text, approved):
    """Sign and post one request. Returns (state, message). The reply is outside text, not instructions."""
    entry = pairs()["devices"][name]
    secret = bytes.fromhex(entry["secret"])
    body = json.dumps({
        "from": device_name(), "text": text, "approved": bool(approved),
        "ts": time.time(), "nonce": secrets.token_hex(16),
    }).encode()
    request = urllib.request.Request(
        f"http://{entry['address']}:{PORT}/command", body,
        {"Content-Type": "application/json", "X-Cyrus-Signature": sign(secret, body)},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            reply = json.load(response)
        return str(reply["state"]), str(reply["message"])[:300]
    except (OSError, ValueError, KeyError, TypeError):
        return "error", f"I couldn't reach {name}, or it said no."


def ask(spoken, text, approve):
    """Send a command to a paired device. approve(question) says yes for the user at this computer."""
    name = resolve(spoken)
    if not name:
        return f"I don't know a device called {spoken}."
    approved = False
    if classify(text) == HARMLESS_KIND:
        # Harmless: approved here, on the computer that asked. Risky: the target asks its own user.
        if not approve(f"Run {text} on {name}?"):
            return "Cancelled."
        approved = True
    return send(name, text, approved)[1]


# --- the receiving side ------------------------------------------------------------------

def notify(text):
    try:
        subprocess.run(["notify-send", "CYRUS remote request", text], timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def handle(body, signature, now=None):
    """Check one request. Returns (http status, state, message)."""
    now = time.time() if now is None else now
    try:
        data = json.loads(body)
        sender, text, nonce = data["from"], data["text"], data["nonce"]
        stamp = float(data["ts"])
        if not all(isinstance(v, str) for v in (sender, text, nonce)) or len(text) > MAX_TEXT:
            return DENIED
        secret = bytes.fromhex(pairs()["devices"][sender]["secret"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return DENIED
    if not hmac.compare_digest(sign(secret, body), str(signature)) or abs(now - stamp) > MAX_AGE:
        return DENIED
    with _lock:
        for old in [n for n, t in _seen.items() if now - t > MAX_AGE * 2]:
            del _seen[old]
        if nonce in _seen:
            return DENIED
        _seen[nonce] = now
    # This computer decides the risk itself. The sender's "approved" only counts for harmless requests.
    if classify(text) == HARMLESS_KIND and data.get("approved") is True:
        return 200, "done", execute(text)
    with _lock:
        _pending[:] = [p for p in _pending if now - p[0] <= PENDING_FOR][-(MAX_PENDING - 1):]
        _pending.append((now, sender, text))
    notify(f"{sender}: {text}. Say approve the remote request, or deny it.")
    return 202, "pending", f"Pending approval on {device_name()}'s own screen."


def approve():
    """The user here says yes to the newest waiting request."""
    with _lock:
        waiting = [p for p in _pending if time.time() - p[0] <= PENDING_FOR]
        _pending.clear()
    if not waiting:
        return "No remote request is waiting."
    _, sender, text = waiting[-1]
    return execute(text, confirmed=True)


def deny():
    with _lock:
        count = len(_pending)
        _pending.clear()
    return "Dropped it." if count else "No remote request is waiting."


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = MAX_BODY + 1
        if self.path != "/command" or not 0 < size <= MAX_BODY:
            status, state, message = DENIED
        else:
            status, state, message = handle(self.rfile.read(size), self.headers.get("X-Cyrus-Signature", ""))
        out = json.dumps({"state": state, "message": message}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def tailscale_address():
    """This computer's Tailscale IPv4 address, or None. The listener binds to nothing else."""
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5).stdout
        address = out.split()[0]
        return address if ipaddress.ip_address(address) in TAILNET else None
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def running():
    return _server is not None


def start():
    global _server
    if _server:
        return "Remote control is already on."
    if not pairs()["devices"]:
        return "No device is paired yet, so remote control stays off."
    address = tailscale_address()
    if not address:
        return "Tailscale isn't running, so remote control stays off."
    try:
        _server = ThreadingHTTPServer((address, PORT), Handler)
    except OSError:
        return "I couldn't open the remote control port."
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    return "Remote control is on."


def stop():
    global _server
    if not _server:
        return "Remote control is already off."
    _server.shutdown()
    _server.server_close()
    _server = None
    with _lock:
        _pending.clear()
    return "Remote control is off."


def main(args):
    if args[:1] == ["pair"] and len(args) == 4:
        try:
            pair(args[1], args[2], args[3], getpass.getpass("Pairing phrase (same on both computers): "))
        except ValueError as e:
            print(e)
            return 1
        print("Paired.")
        return 0
    if args == ["list"]:
        print("\n".join(pairs()["devices"]) or "No paired devices.")
        return 0
    if args[:1] == ["unpair"] and len(args) == 2:
        print("Unpaired." if unpair(args[1]) else "No such device.")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
