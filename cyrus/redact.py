"""Hides passwords and keys in the work the CYRUS window shows. It goes by what they
look like, so it's a safety net, not a guarantee."""
import re

HIDDEN = "[hidden]"
_VALUE = r"""("[^"\n]*"?|'[^'\n]*'?|[^\s"',;&]+)"""
_NAMES = r"(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|psk)"

_RULES = [(re.compile(pattern, flags), replacement) for pattern, replacement, flags in (
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", HIDDEN, re.S),
    # Well-known key formats.
    (r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}"
     r"|ya29\.[\w-]+|xox[abprs]-[\w-]{10,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+)", HIDDEN, 0),
    (r"\b((?:authorization|cookie)[\"']?\s*:\s*)[^\n\"']+", rf"\1{HIDDEN}", re.I),
    (r"\b(bearer\s+)[\w.~+/=-]{8,}", rf"\1{HIDDEN}", re.I),
    # --password x, curl -u name:x, nmcli ... password x, https://name:x@host
    (rf"(--(?:password|passphrase|token|secret|api-key)(?:=|\s+)){_VALUE}", rf"\1{HIDDEN}", re.I),
    (r"(\s(?:-u|--user)\s+[\"']?[^\s:\"']+:)[^\s\"']+", rf"\1{HIDDEN}", 0),
    (rf"(\bnmcli\b[^\n]*\spassword\s+){_VALUE}", rf"\1{HIDDEN}", re.I),
    (r"(://[^/\s:@]*:)[^/\s@]+@", rf"\1{HIDDEN}@", 0),
    # Private calendar links.
    (r"(/private-)[0-9a-f]{16,}", rf"\1{HIDDEN}", 0),
    (r"(/published/\d+/)[^\s\"']+", rf"\1{HIDDEN}", 0),
    # password=x, "api_key": "x", TOKEN: x
    (rf"({_NAMES}[\w-]*[\"']?[ \t]*[:=]+\s*){_VALUE}", rf"\1{HIDDEN}", re.I),
    (rf"(\b(?:password|passphrase)\s+is\s+){_VALUE}", rf"\1{HIDDEN}", re.I),
)]

# Files and commands whose whole contents are likely to be secret.
_SENSITIVE = re.compile(
    r"\.config/cyrus|accounts\.json|api_key|calendar_links|\.env\b|\.ssh\b|id_rsa|id_ed25519|\.netrc"
    r"|credential|\.aws\b|\.gnupg|keyring|cookies|password|passwd|secret|token|/etc/shadow|\.pem\b|\.key\b"
    r"|\bpass\s+show\b|\bprintenv\b|--show-secrets|\bwl-paste\b|\bcliphist\b",
    re.I,
)


def redact(text):
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


def sensitive(args):
    """Whether a tool call is reading or writing something that's probably secret."""
    return any(_SENSITIVE.search(str(args.get(k, ""))) for k in ("file_path", "path", "command", "pattern", "glob"))
