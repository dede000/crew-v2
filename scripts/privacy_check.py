"""Keep private data out of this public repository.

Scans file content, commit identities, commit messages and their trailers, and
pull request text. A finding names the place and the rule, never the matched
text, because CI logs are public.

Usage:
    privacy_check.py staged                 staged files and the commit identity
    privacy_check.py message FILE           a commit message (the commit-msg hook)
    privacy_check.py range REV [REV...]     commits and blobs in a rev-list range
    privacy_check.py history                every commit and blob reachable from HEAD
    privacy_check.py pre-push               the outgoing commits (reads the hook's stdin)
    privacy_check.py text NAME...           the environment variables NAME... as text

Private terms are read from the PRIVACY_TERMS environment variable (one term per
line), else from the file named by CREW_V2_PRIVATE_TERMS, else from
~/.config/crew-v2/private-terms.txt. With --require-terms, missing terms fail.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

ZERO_SHA = "0" * 40

# Commit identities and trailer addresses must be GitHub noreply addresses.
NOREPLY_RE = re.compile(r"^(?:\d+\+)?[A-Za-z0-9-]+(?:\[bot\])?@users\.noreply\.github\.com$")
GITHUB_WEB_FLOW = "noreply@github.com"

# The local part must hold a letter or digit: "+@pytest.mark.parametrize" in a patch is a decorator.
EMAIL_RE = re.compile(
    r"(?=[A-Za-z0-9._%+-]*[A-Za-z0-9])[A-Za-z0-9._%+-]+"
    r"@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})"
)
# Domains reserved for examples (RFC 2606, RFC 6761) and GitHub's noreply domains.
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "users.noreply.github.com")
ALLOWED_EMAIL_SUFFIXES = (".example", ".invalid", ".test", ".localhost")
ALLOWED_EMAILS = (GITHUB_WEB_FLOW,)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9_-]{16,}")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("slack-token", re.compile(r"\bxox[abpors]-[A-Za-z0-9-]{10,}")),
)

IPV4_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?![\w.])")
# Networks a document may name: loopback, unspecified and the documentation ranges.
ALLOWED_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in ("127.0.0.0/8", "0.0.0.0/32", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)
LOCAL_HOST_RE = re.compile(
    # Not followed by a call or a longer name, so Python's threading.local() and
    # file names such as settings.local.json pass.
    r"\b[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:local|lan|internal|home\.arpa|ts\.net)(?![\w(-]|\.\w)",
    re.IGNORECASE,
)

DEFAULT_TERMS_FILE = Path.home() / ".config" / "crew-v2" / "private-terms.txt"


@dataclass(frozen=True)
class Finding:
    where: str
    rule: str

    def __str__(self) -> str:
        return f"{self.where}: {self.rule}"


@dataclass(frozen=True)
class Terms:
    terms: tuple[str, ...]
    source: str | None

    @classmethod
    def load(cls, environ: dict[str, str] | None = None) -> Terms:
        env = os.environ if environ is None else environ
        if env.get("PRIVACY_TERMS", "").strip():
            return cls(_parse_terms(env["PRIVACY_TERMS"]), "PRIVACY_TERMS")
        path = Path(env["CREW_V2_PRIVATE_TERMS"]) if env.get("CREW_V2_PRIVATE_TERMS") else None
        path = path or DEFAULT_TERMS_FILE
        if path.is_file():
            return cls(_parse_terms(path.read_text(encoding="utf-8")), str(path))
        return cls((), None)


def _parse_terms(text: str) -> tuple[str, ...]:
    lines = (line.strip() for line in text.splitlines())
    return tuple(line.casefold() for line in lines if line and not line.startswith("#"))


def email_allowed(address: str) -> bool:
    address = address.lower()
    if address in ALLOWED_EMAILS or NOREPLY_RE.match(address):
        return True
    domain = address.rsplit("@", 1)[1]
    return domain in ALLOWED_EMAIL_DOMAINS or domain.endswith(ALLOWED_EMAIL_SUFFIXES)


def identity_allowed(address: str) -> bool:
    address = address.lower()
    return address == GITHUB_WEB_FLOW or NOREPLY_RE.match(address) is not None


def _ip_allowed(text: str) -> bool:
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return True  # not an address, e.g. a four-part version number above 255
    return any(ip in net for net in ALLOWED_NETWORKS)


def scan_line(line: str, terms: Terms) -> Iterator[str]:
    """Yield the rule names a single line breaks."""
    for match in EMAIL_RE.finditer(line):
        if not email_allowed(match.group(0)):
            yield "e-mail address outside the allowed domains"
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(line):
            yield f"secret shape ({name})"
    for match in IPV4_RE.finditer(line):
        if not _ip_allowed(match.group(1)):
            yield "IP address outside the documentation ranges"
    if LOCAL_HOST_RE.search(line):
        yield "local hostname"
    folded = line.casefold()
    for index, term in enumerate(terms.terms, start=1):
        if term in folded:
            yield f"private term #{index}"


def scan_text(where: str, text: str, terms: Terms) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        findings.extend(Finding(f"{where}:{number}", rule) for rule in scan_line(line, terms))
    return findings


def scan_identity(where: str, name: str, email: str, terms: Terms) -> list[Finding]:
    findings: list[Finding] = []
    if not identity_allowed(email):
        findings.append(Finding(where, "identity e-mail is not a GitHub noreply address"))
    findings.extend(Finding(where, rule) for rule in scan_line(name, terms))
    return findings


TRAILER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):\s*(.*)$")


def scan_message(where: str, message: str, terms: Terms) -> list[Finding]:
    """The whole message, plus a stricter rule for addresses in trailers."""
    findings = scan_text(where, message, terms)
    for number, line in enumerate(message.splitlines(), start=1):
        match = TRAILER_RE.match(line)
        if not match:
            continue
        for address in EMAIL_RE.finditer(match.group(2)):
            if not identity_allowed(address.group(0)):
                rule = f"trailer {match.group(1)} names an address that is not noreply"
                findings.append(Finding(f"{where}:{number}", rule))
    return findings


# --- git -------------------------------------------------------------------


def git(*args: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=input_bytes, capture_output=True, check=True).stdout


def _decode(data: bytes) -> str | None:
    if b"\0" in data[:8192]:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def scan_commits(revs: Sequence[str], terms: Terms) -> list[Finding]:
    fmt = "%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e"
    out = git("log", f"--format={fmt}", *revs, "--").decode("utf-8", errors="replace")
    findings: list[Finding] = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, an, ae, cn, ce, body = record.split("\x1f", 5)
        short = sha[:12]
        findings += scan_identity(f"commit {short} author", an, ae, terms)
        findings += scan_identity(f"commit {short} committer", cn, ce, terms)
        findings += scan_message(f"commit {short} message", body, terms)
    return findings


def _blobs(revs: Sequence[str]) -> list[tuple[str, str]]:
    """(blob sha, a path it appears at) for every blob in the rev-list range."""
    listing = git("rev-list", "--objects", *revs, "--").decode("utf-8", errors="replace")
    candidates: list[tuple[str, str]] = []
    for line in listing.splitlines():
        sha, _, path = line.partition(" ")
        if path:
            candidates.append((sha, path))
    if not candidates:
        return []
    query = "".join(f"{sha}\n" for sha, _ in candidates).encode()
    types = git("cat-file", "--batch-check=%(objecttype)", input_bytes=query).decode().split()
    return [c for c, kind in zip(candidates, types, strict=True) if kind == "blob"]


def _place(path: str, suffix: str, terms: Terms) -> tuple[str, list[Finding]]:
    """Where to report a file's findings, and the findings for its path.

    A path that breaks a rule is withheld from every finding, so the report
    does not publish what the rule caught.
    """
    path_rules = list(scan_line(path, terms))
    if not path_rules:
        return f"{path}{suffix}", []
    where = f"(path withheld){suffix}"
    return where, [Finding(where, f"file path: {rule}") for rule in path_rules]


def scan_blobs(revs: Sequence[str], terms: Terms) -> list[Finding]:
    findings: list[Finding] = []
    for sha, path in _blobs(revs):
        where, path_findings = _place(path, f" (blob {sha[:12]})", terms)
        findings += path_findings
        text = _decode(git("cat-file", "blob", sha))
        if text is not None:
            findings += scan_text(where, text, terms)
    return findings


def scan_range(revs: Sequence[str], terms: Terms) -> list[Finding]:
    return scan_commits(revs, terms) + scan_blobs(revs, terms)


def scan_staged(terms: Terms) -> list[Finding]:
    findings: list[Finding] = []
    for var, label in (("GIT_AUTHOR_IDENT", "author"), ("GIT_COMMITTER_IDENT", "committer")):
        ident = git("var", var).decode().strip()
        match = re.match(r"^(.*) <([^>]*)>", ident)
        name, email = (match.group(1), match.group(2)) if match else (ident, "")
        findings += scan_identity(f"commit {label}", name, email, terms)
    names = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split(b"\0")
    for raw in names:
        if not raw:
            continue
        path = raw.decode("utf-8", errors="replace")
        where, path_findings = _place(path, " (staged)", terms)
        findings += path_findings
        text = _decode(git("show", f":{path}"))
        if text is not None:
            findings += scan_text(where, text, terms)
    return findings


def pre_push_ranges(stdin_lines: Iterable[str]) -> list[list[str]]:
    """Rev-list arguments for each ref a push sends, from the pre-push hook's stdin."""
    ranges: list[list[str]] = []
    for line in stdin_lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, _remote_ref, remote_sha = parts
        if local_sha == ZERO_SHA:
            continue  # a deletion sends nothing
        if remote_sha == ZERO_SHA:
            ranges.append([local_sha, "--not", "--remotes"])
        else:
            ranges.append([f"{remote_sha}..{local_sha}"])
    return ranges


def strip_comments(message: str) -> str:
    """Drop the lines git itself removes from a commit message."""
    return "\n".join(line for line in message.splitlines() if not line.startswith("#"))


# --- command line ----------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--require-terms", action="store_true", help="fail without private terms")
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("staged")
    sub.add_parser("history")
    sub.add_parser("pre-push")
    message = sub.add_parser("message")
    message.add_argument("file")
    rng = sub.add_parser("range")
    rng.add_argument("revs", nargs="+")
    text = sub.add_parser("text")
    text.add_argument("names", nargs="+")
    args = parser.parse_args(argv)

    terms = Terms.load()
    if terms.source is None:
        if args.require_terms:
            print("privacy: no private terms found", file=sys.stderr)
            return 2
        print("privacy: warning: no private terms loaded; generic rules only", file=sys.stderr)

    findings: list[Finding]
    if args.mode == "staged":
        findings = scan_staged(terms)
    elif args.mode == "message":
        body = strip_comments(Path(args.file).read_text(encoding="utf-8"))
        findings = scan_message("commit message", body, terms)
    elif args.mode == "range":
        findings = scan_range(args.revs, terms)
    elif args.mode == "history":
        findings = scan_range(["HEAD"], terms)
    elif args.mode == "pre-push":
        findings = []
        for revs in pre_push_ranges(sys.stdin):
            findings += scan_range(revs, terms)
    else:
        findings = []
        for name in args.names:
            findings += scan_message(name, os.environ.get(name, ""), terms)

    for finding in findings:
        print(f"privacy: {finding}", file=sys.stderr)
    if findings:
        print(f"privacy: {len(findings)} finding(s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
