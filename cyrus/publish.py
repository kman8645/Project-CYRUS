"""Build a clean copy of the committed code to share, and check it for personal strings.

    python -m cyrus.app publish [--target DIR] [--init | --release REPO] [--no-personal-list]

Only the committed HEAD is used (git archive), never the working tree, so untracked and
ignored files such as data/ can't leak. Nothing is pushed and the network is never used.
The exclude list is the owner's private file: it is always left out of the copy.
Every file in the copy is scanned, including this module and its test, so the patterns
below are written with [x] classes that don't match themselves.
"""
import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from . import config

EXCLUDE_FILE = "share-exclude.txt"
PERSONAL_FILE = "personal-strings.txt"
NO_FILE_WARNING = ("No personal-strings.txt found: only generic checks ran. Put names, handles and "
                   "email addresses to look for, one per line, in ~/.config/cyrus/personal-strings.txt")


def spelled(word):
    """The text, also with dots, dashes, underscores or spaces between its characters."""
    chars = [c for c in word if not c.isspace()]
    start = r"(?<!\w)" if chars[0].isalnum() or chars[0] == "_" else ""
    end = r"(?!\w)" if chars[-1].isalnum() or chars[-1] == "_" else ""
    return start + r"[.\-_ ]*".join(re.escape(c) for c in chars) + end


# Key patterns and personal-looking addresses (matched ignoring case).
GENERIC = [
    r"[\w.+-]*@(?:icloud|me|gmail|mac)\.com\b",  # a personal address, not the word iCloud
    "sk-an[t]-", "gh[o]_", "gh[p]_", "PRIVATE[ ]KEY",
    r"[A-Za-z0-9+/]{64,}={0,2}",  # a long base64 body, as in a key file
]
# The detection pattern in redact.py spells out a key header. Only that regex fragment is ignored there.
DETECTION_FRAGMENT = ("cyrus/redact.py", "[A-Z ]*PRIVATE" + " KEY")


def personal_path():
    return Path(os.environ.get("CYRUS_PERSONAL_STRINGS") or os.path.expanduser("~/.config/cyrus/" + PERSONAL_FILE))


def file_strings():
    """The lines of the personal strings file (blank lines and # comments ignored), or None if missing."""
    try:
        text = personal_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines = (line.strip() for line in text.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def machine_strings():
    """Strings taken from this machine: home folder, login name, git email."""
    found = []
    home = os.path.expanduser("~").rstrip("/")
    if len(home) >= 4:
        found.append(home)
    try:
        login = getpass.getuser()
    except Exception:
        login = ""
    if len(login) >= 4:
        found.append(login)
    try:
        email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip()
    except OSError:
        email = ""
    if email:
        found.append(email)
        if len(email.split("@")[0]) >= 4:
            found.append(email.split("@")[0])
    return found


def build_pattern():
    parts = [f"(?:{p})" for p in GENERIC]
    parts += [spelled(s) for s in (file_strings() or []) + machine_strings() if s.strip()]
    return re.compile("|".join(parts), re.IGNORECASE)
INIT_ENV = {"GIT_AUTHOR_NAME": "CYRUS", "GIT_AUTHOR_EMAIL": "cyrus@localhost",
            "GIT_COMMITTER_NAME": "CYRUS", "GIT_COMMITTER_EMAIL": "cyrus@localhost"}


def git(repo, *args, **kwargs):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, **kwargs)


def excluded_paths(repo):
    """The lines of share-exclude.txt as committed in HEAD."""
    text = git(repo, "show", f"HEAD:{EXCLUDE_FILE}").stdout
    lines = (line.strip() for line in text.splitlines())
    return [line.strip("/") for line in lines if line and not line.startswith("#")]


def build(repo, target, exclude):
    """Extract HEAD into target without the excluded paths. Returns {excluded entry: files left out}."""
    left_out = {}
    exclude = [*exclude, EXCLUDE_FILE]
    with subprocess.Popen(["git", "-C", str(repo), "archive", "--format=tar", "HEAD"],
                          stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for member in tar:
                name = member.name.rstrip("/")
                entry = next((e for e in exclude if name == e or name.startswith(e + "/")), None)
                if entry:
                    left_out[entry] = left_out.get(entry, 0) + member.isfile()
                else:
                    tar.extract(member, target, filter="data")
    if proc.returncode:
        raise RuntimeError("git archive failed")
    return left_out


def scan(folder):
    """(file, line number, what matched) for every personal string or key pattern."""
    hits = []
    pattern = build_pattern()
    for path in sorted(Path(folder).rglob("*")):
        rel = path.relative_to(folder).as_posix()
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:8192]:
            continue
        for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            if rel == DETECTION_FRAGMENT[0]:
                line = line.replace(DETECTION_FRAGMENT[1], "")
            hits += [(rel, number, m.group(0)) for m in pattern.finditer(line)]
    return hits


def init_repo(folder):
    """A fresh history: one commit by a neutral author. No remote, no push."""
    env = {**os.environ, **INIT_ENV, "GIT_CONFIG_NOSYSTEM": "1"}
    git(folder, "init", "-q", "-b", "master")
    git(folder, "add", "-f", "-A")
    git(folder, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
        "commit", "-q", "-m", "Initial release", env=env)


def release_problem(dest, source):
    """Why dest can't take a release commit, or None if it can."""
    try:
        top = git(dest, "rev-parse", "--show-toplevel").stdout.strip()
        if Path(top).resolve() != Path(dest).resolve():
            return f"{dest} isn't the top folder of a git repository."
        if Path(top).resolve() == Path(source).resolve():
            return f"{dest} is this project's own repository, not a public clone."
        git(dest, "rev-parse", "--verify", "-q", "HEAD")
        branch = git(dest, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
        if branch != "master":
            return f"{dest} has {branch} checked out, not master."
        if git(dest, "status", "--porcelain", "--untracked-files=all").stdout.strip():
            return f"{dest} has uncommitted changes."
    except (subprocess.CalledProcessError, OSError):
        return f"{dest} isn't a git repository with a commit on a branch."
    return None


def release_message(source, dest):
    """'Update' plus the one-line summaries of the source commits since the last release, if cheap."""
    try:
        stamp = git(dest, "log", "-1", "--format=%ct", "HEAD").stdout.strip()
        subjects = git(source, "log", "-n", "30", "--format=%s", f"--since={stamp} +0000", "HEAD").stdout.splitlines()
    except (subprocess.CalledProcessError, OSError):
        subjects = []
    subjects = [s.strip() for s in subjects if s.strip()]
    return "Update" + ("\n\n" + "\n".join(f"- {s}" for s in subjects) if subjects else "")


def tree_files(root):
    """Relative paths of every file and symlink under root, ignoring any .git folder."""
    found = set()
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git" and not os.path.islink(os.path.join(folder, d))]
        for name in files + [d for d in os.listdir(folder) if os.path.islink(os.path.join(folder, d))]:
            found.add(Path(folder, name).relative_to(root).as_posix())
    return found


def same_file(a, b):
    if os.path.islink(a) or os.path.islink(b):
        return os.path.islink(a) and os.path.islink(b) and os.readlink(a) == os.readlink(b)
    return (Path(a).read_bytes() == Path(b).read_bytes()
            and (os.stat(a).st_mode & 0o111) == (os.stat(b).st_mode & 0o111))


def sync_tree(copy, dest):
    """Make dest's working tree match copy exactly (never touching .git)."""
    new, old = tree_files(copy), tree_files(dest)
    for rel in old - new:
        os.remove(Path(dest, rel))
    for folder, _dirs, _files in os.walk(dest, topdown=False):
        if Path(folder) != Path(dest) and ".git" not in Path(folder).relative_to(dest).parts and not os.listdir(folder):
            os.rmdir(folder)
    for rel in sorted(new):
        src, dst = Path(copy, rel), Path(dest, rel)
        if (dst.exists() or dst.is_symlink()) and same_file(src, dst):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            os.remove(dst)
        if src.is_symlink():
            os.symlink(os.readlink(src), dst)
        else:
            shutil.copy2(src, dst)


def release(copy, source, dest):
    """One ordinary commit on top of dest's history. No remote, no push. Returns an exit code."""
    message = release_message(source, dest)
    if build_pattern().search(message):
        print("Not releasing: the proposed commit message contains a personal string.")
        return 1
    sync_tree(copy, dest)
    env = {**os.environ, **INIT_ENV, "GIT_CONFIG_NOSYSTEM": "1"}
    git(dest, "add", "-f", "-A")
    changes = [line.split("\t")[0][:1] for line in
               git(dest, "diff", "--cached", "--no-renames", "--name-status").stdout.splitlines() if line]
    if not changes:
        print("Nothing changed since the last release. No commit made.")
        return 0
    git(dest, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
        "commit", "-q", "-m", message, env=env)
    commit = git(dest, "rev-parse", "HEAD").stdout.strip()
    print(f"Release commit {commit}: {changes.count('A')} added, {changes.count('M')} changed, "
          f"{changes.count('D')} removed. Nothing was pushed.")
    return 0


def main(args, repo=None):
    parser = argparse.ArgumentParser(prog="publish")
    parser.add_argument("--target", help="an empty folder to build the copy in")
    parser.add_argument("--init", action="store_true",
                        help="first release only: if the scan is clean, start a fresh git history")
    parser.add_argument("--release", metavar="REPO",
                        help="a local clone of the public repository: add one commit with the clean copy")
    parser.add_argument("--no-personal-list", action="store_true",
                        help="allow --init or --release without a personal-strings.txt")
    options = parser.parse_args(args)
    repo = repo or config.ROOT
    if options.init and options.release:
        print("Use either --init (the very first release) or --release REPO, not both.")
        return 2
    listed = file_strings()
    if not listed:
        print(NO_FILE_WARNING)
        if (options.init or options.release) and not options.no_personal_list:
            print("Not publishing without a personal strings file. "
                  "Add one, or pass --no-personal-list to accept only the generic checks.")
            return 2
    if options.release:
        problem = release_problem(Path(options.release), repo)
        if problem:
            print(f"Not releasing: {problem}")
            return 2
    target = Path(options.target) if options.target else None
    if target and target.exists() and (not target.is_dir() or any(target.iterdir())):
        print(f"{target} isn't empty.")
        return 2
    try:
        exclude = excluded_paths(repo)
        if target:
            target.mkdir(parents=True, exist_ok=True)
        else:
            target = Path(tempfile.mkdtemp(prefix="cyrus-share-"))
        left_out = build(repo, target, exclude)
    except (subprocess.CalledProcessError, RuntimeError, tarfile.TarError, OSError) as error:
        print(f"Couldn't build the copy: {error}")
        return 2
    print(f"Clean copy: {target}")
    print("Left out: " + (", ".join(f"{e} ({n} files)" for e, n in left_out.items()) or "nothing"))
    hits = scan(target)
    for rel, number, found in hits:
        print(f"HIT {rel}:{number}: {found}")
    if hits:
        print(f"{len(hits)} hit(s). Fix them before sharing.")
        return 1
    print("No personal strings found.")
    if options.release:
        try:
            return release(target, repo, Path(options.release))
        except (subprocess.CalledProcessError, OSError) as error:
            print(f"Couldn't make the release commit: {error}")
            return 2
    if options.init:
        try:
            init_repo(target)
        except (subprocess.CalledProcessError, OSError) as error:
            print(f"Couldn't start the repository: {error}")
            return 2
        print("Started a fresh git history with one commit, 'Initial release'. Nothing was pushed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
