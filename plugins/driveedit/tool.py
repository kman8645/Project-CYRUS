"""Edits happen in two steps: prepare() says exactly what will change, run() does it after a yes."""
import re

from cyrus import gdrive

CELL = re.compile(r"[A-Z]{1,2}[1-9][0-9]{0,4}")


def prepare(file="", action="", text="", cell="", find=""):
    """(question to ask, arguments to run if yes), or (why not, None)."""
    if not gdrive.connected():
        return "Google Drive isn't connected yet.", None
    action, text, cell = action.lower().strip(), text.strip(), cell.upper().strip()
    if action not in ("add_row", "set_cell", "add_line", "replace"):
        return "I can add a row, change a cell, add a line, or replace words. Nothing else.", None
    if not text:
        return "What should I put in it?", None
    try:
        item = gdrive.find(file, gdrive.files())
        if not item:
            return f"I couldn't find a file called {file}.", None
        needs_sheet = action in ("add_row", "set_cell")
        if item["mimeType"] != (gdrive.SHEET if needs_sheet else gdrive.DOC):
            return f"{item['name']} isn't a {'spreadsheet' if needs_sheet else 'document'}.", None
        name = item["name"]
        if action == "add_row":
            values = [v.strip() for v in text.split("|")]
            question = f"Add a row to {name} saying: {', '.join(values)}."
        elif action == "set_cell":
            if not CELL.fullmatch(cell):
                return "Which cell? Say something like B 4.", None
            old = gdrive.cell(item["id"], cell) or "empty"
            question = f"In {name}, change cell {cell} from {old} to {text}."
        elif action == "add_line":
            question = f"Add this to the end of {name}: {text}."
        else:
            if not find.strip():
                return "Replace which words?", None
            question = f"In {name}, replace every {find} with {text}."
    except gdrive.ERRORS:
        return "I couldn't reach Google Drive.", None
    # The file is pinned by id, so a yes changes exactly the file that was read out.
    pinned = {"file": name, "action": action, "text": text, "cell": cell, "find": find, "file_id": item["id"]}
    return f"{question} Say yes to save it.", pinned


def run(file="", action="", text="", cell="", find="", file_id=""):
    if not file_id:
        return "I need to check that change with you first."
    try:
        if action == "add_row":
            gdrive.add_row(file_id, [v.strip() for v in text.split("|")])
        elif action == "set_cell" and CELL.fullmatch(cell):
            gdrive.set_cell(file_id, cell, text)
        elif action == "add_line":
            gdrive.add_line(file_id, text)
        elif action == "replace":
            count = gdrive.replace(file_id, find, text)
            return f"Replaced {count} in {file}." if count else f"I didn't find {find} in {file}."
        else:
            return "I can't make that change."
    except gdrive.ERRORS as e:
        if getattr(e, "code", None) == 403:
            return f"Google won't let me edit {file}. You may only have view access."
        return "Google didn't accept the change."
    return f"Saved to {file}."
