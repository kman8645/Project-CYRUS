"""Google Drive, Docs and Sheets. Reads files, and makes edits you've said yes to.

Nothing here can delete or share a file. (If you signed in before the "drive" scope was
needed for rename and move, run the sign-in again.) Sign in once with:  .venv/bin/python -m cyrus.gdrive
"""
import base64
import difflib
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Holds the sign-in. Outside the project, readable only by you.
FILE = Path.home() / ".config" / "cyrus" / "google.json"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE = "https://www.googleapis.com/drive/v3/files"
SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
DOCS = "https://docs.googleapis.com/v1/documents"
SCOPES = " ".join(
    # "drive" (not drive.file) is the narrowest scope that lets us rename and move existing files.
    "https://www.googleapis.com/auth/" + s for s in ("drive", "documents", "spreadsheets")
)
FOLDER = "application/vnd.google-apps.folder"
DOC ="application/vnd.google-apps.document"
SHEET = "application/vnd.google-apps.spreadsheet"
ERRORS = (OSError, ValueError, KeyError)  # urllib's errors are OSErrors
_access = {"token": "", "until": 0.0}


def settings():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def connected():
    return "refresh_token" in settings()


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = FILE.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f)
    temp.replace(FILE)


def _token_request(fields):
    request = urllib.request.Request(TOKEN_URL, urllib.parse.urlencode(fields).encode())
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def _access_token():
    if time.time() < _access["until"]:
        return _access["token"]
    s = settings()
    reply = _token_request({
        "client_id": s["client_id"], "client_secret": s["client_secret"],
        "refresh_token": s["refresh_token"], "grant_type": "refresh_token",
    })
    _access.update(token=reply["access_token"], until=time.time() + reply.get("expires_in", 3600) - 60)
    return _access["token"]


def call(url, params=None, body=None, method=None, raw=False):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"authorization": f"Bearer {_access_token()}"}
    if body is not None:
        headers["content-type"] = "application/json"
        body = json.dumps(body).encode()
    request = urllib.request.Request(url, body, headers, method=method)
    with urllib.request.urlopen(request, timeout=20) as response:
        data = response.read(5_000_000)
    return data.decode("utf-8", "replace") if raw else json.loads(data)


# --- reading ---

def files():
    """Docs and Sheets, most recently changed first."""
    reply = call(DRIVE, {
        "q": f"trashed = false and (mimeType = '{DOC}' or mimeType = '{SHEET}')",
        "orderBy": "modifiedTime desc", "pageSize": 200, "fields": "files(id,name,mimeType)",
    })
    return reply.get("files", [])


def _words(name):
    skip = {"my", "the", "a", "google", "doc", "docs", "document", "sheet", "sheets", "spreadsheet", "file"}
    # "A.T.L.A.S" is said "atlas"
    name = re.sub(r"(?<=\b\w)\.(?=\w\b)", "", name.lower())
    return [w for w in re.findall(r"[a-z0-9]+", name) if w not in skip]


def find(spoken, items):
    """The file the user most likely means, or None."""
    wanted = _words(spoken)
    if not wanted:
        return None
    # "my parts spreadsheet" should prefer a sheet, "the plan doc" a document
    kind = SHEET if re.search(r"sheet", spoken, re.I) else DOC if re.search(r"\bdoc", spoken, re.I) else None
    items = sorted(items, key=lambda f: kind is not None and f["mimeType"] != kind)  # keeps recency
    joined = " ".join(wanted)
    for item in items:
        if " ".join(_words(item["name"])) == joined:
            return item
    for item in items:
        have = _words(item["name"])
        if all(any(w in h or difflib.SequenceMatcher(None, w, h).ratio() >= 0.8 for h in have) for w in wanted):
            return item
    return None


def read(item):
    """The file as text. For a spreadsheet, its first tab as CSV."""
    kind = "text/csv" if item["mimeType"] == SHEET else "text/plain"
    return call(f"{DRIVE}/{urllib.parse.quote(item['id'])}/export", {"mimeType": kind}, raw=True)


# --- small edits (only ever run after a spoken yes) ---

def value(text):
    """"5" is a number; everything else is text. Never a formula."""
    text = text.strip()
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d*\.\d+", text):
        return float(text)
    return text


def cell(sheet_id, ref):
    reply = call(f"{SHEETS}/{urllib.parse.quote(sheet_id)}/values/{ref}")
    rows = reply.get("values") or [[""]]
    return str(rows[0][0])


def add_row(sheet_id, values):
    call(
        f"{SHEETS}/{urllib.parse.quote(sheet_id)}/values/A1:append",
        {"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
        {"values": [[value(v) for v in values]]},
    )


def set_cell(sheet_id, ref, text):
    call(
        f"{SHEETS}/{urllib.parse.quote(sheet_id)}/values/{ref}",
        {"valueInputOption": "RAW"}, {"values": [[value(text)]]}, method="PUT",
    )


def _doc_update(doc_id, request):
    return call(f"{DOCS}/{urllib.parse.quote(doc_id)}:batchUpdate", body={"requests": [request]})


def add_line(doc_id, text):
    _doc_update(doc_id, {"insertText": {"endOfSegmentLocation": {}, "text": "\n" + text}})


def replace(doc_id, old, new):
    """How many places changed."""
    reply = _doc_update(doc_id, {"replaceAllText": {"containsText": {"text": old, "matchCase": False}, "replaceText": new}})
    return reply.get("replies", [{}])[0].get("replaceAllText", {}).get("occurrencesChanged", 0)


# --- typed CYRUS only: create, rename and move (still no delete or sharing) ---

def create(kind, title, text=""):
    """A new doc or sheet in My Drive, optionally with a first line or row. Returns its name."""
    mime = SHEET if kind == "sheet" else DOC
    made = call(DRIVE, {"fields": "id,name"}, {"name": title, "mimeType": mime}, method="POST")
    if text and mime == DOC:
        _doc_update(made["id"], {"insertText": {"endOfSegmentLocation": {}, "text": text}})
    elif text:
        add_row(made["id"], [v.strip() for v in text.split("|")])
    return made["name"]


def rename(item, name):
    call(f"{DRIVE}/{urllib.parse.quote(item['id'])}", {"fields": "id"}, {"name": name}, method="PATCH")


def folders():
    reply = call(DRIVE, {
        "q": f"trashed = false and mimeType = '{FOLDER}'",
        "orderBy": "modifiedTime desc", "pageSize": 200, "fields": "files(id,name,mimeType)",
    })
    return reply.get("files", [])


def find_folder(spoken):
    """A folder by its spoken name ("my drive" is the top level), or None."""
    spoken = re.sub(r"\bfolder\b", "", spoken, flags=re.I).strip()
    if spoken.lower() in ("my drive", "drive", "root", "the top"):
        return {"id": "root", "name": "My Drive", "mimeType": FOLDER}
    return find(spoken, folders())


def move(item, folder):
    old = call(f"{DRIVE}/{urllib.parse.quote(item['id'])}", {"fields": "parents"}).get("parents", [])
    call(
        f"{DRIVE}/{urllib.parse.quote(item['id'])}",
        {"addParents": folder["id"], "removeParents": ",".join(old), "fields": "id"}, {}, method="PATCH",
    )


# --- one-time sign in ---

def sign_in(client_id, client_secret):
    """Google's sign-in for desktop apps: your browser sends a code back to this computer."""
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if query.get("state") == state:
                result.update(query)
            self.send_response(200)
            self.send_header("content-type", "text/plain")
            self.end_headers()
            self.wfile.write(b"You can close this tab and go back to the terminal.")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 5
    redirect = f"http://127.0.0.1:{server.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent",
    })
    print("\nOpening your browser. Sign in with your PERSONAL Google account and allow access.")
    print(f"If nothing opens, paste this into your browser:\n{url}\n")
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 300
    while not result and time.time() < end:
        server.handle_request()
    server.server_close()
    if "code" not in result:
        raise ValueError(result.get("error", "timed out waiting for the browser"))
    reply = _token_request({
        "client_id": client_id, "client_secret": client_secret, "code": result["code"],
        "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect,
    })
    save({"client_id": client_id, "client_secret": client_secret, "refresh_token": reply["refresh_token"]})


def main():
    downloads = sorted(Path.home().glob("Downloads/client_secret*.json"), key=lambda p: p.stat().st_mtime)
    if len(sys.argv) > 1:
        path = Path(sys.argv[1]).expanduser()
    elif downloads:
        path = downloads[-1]
    else:
        sys.exit("No client_secret file in Downloads. Follow the Google Drive steps in README.md first.")
    print(f"Using {path}")
    try:
        client = json.loads(path.read_text())["installed"]
        sign_in(client["client_id"], client["client_secret"])
        count = len(files())
    except ERRORS as e:
        sys.exit(f"That didn't work: {e}")
    print(f"Connected. CYRUS can see {count} docs and sheets.")
    print(f"You can delete the downloaded file now: {path}")


if __name__ == "__main__":
    main()
