"""Check staged additions locally, or each new commit in CI. Never print matched data."""
import re
import subprocess
import sys

RULES = {
    "personal mailbox": rb"[a-z0-9._%+-]+@(?:gmail|googlemail|outlook|hotmail|icloud|protonmail)\.com\b",
    "forwarding destination": rb"\b(?:forward(?:_?to|_?address|_?email|ing)?|redirect_?to)\b[^\n]{0,100}@[a-z0-9.-]+\.[a-z]{2,}",
    "private key": rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    "credential": rb"\b(?:gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{40,}|sk-[a-z0-9_-]{24,})\b",
    "deployment ID": rb"(?:deployment|worker[_ -]?version|pages[_ -]?deployment)[^\n]{0,50}[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}",
}
PRIVATE = re.compile(
    rb"(?:^|/)(?:\.env(?:\..+)?|\.dev\.vars(?:\..+)?|[^/]+\.(?:key|p12|pfx))$"
    rb"|^(?:maintenance|operations)/(?:.*/)?(?:runtime|private)/"
    rb"|(?:^|/)runtime/(?:candidate|baseline)\.(?:m?js|zip)$", re.I
)


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def scan(*refs):
    options = ("--no-renames", "--no-ext-diff", "--no-textconv", "--diff-filter=AMT")
    paths = git("diff", *options, "--name-only", "-z", *refs).split(b"\0")
    findings = set()
    for path in paths:
        if PRIVATE.search(path) and not path.lower().endswith((b".example", b".sample", b".template")):
            findings.add("private file or runtime snapshot")
    diff = git("diff", *options, "--no-color", "-U0", *refs)
    additions = b"\n".join(line[1:] for line in diff.split(b"\n")
                           if line.startswith(b"+") and not line.startswith(b"+++ b/"))
    for label, pattern in RULES.items():
        if re.search(pattern, additions, re.I):
            findings.add(label)
    return findings


def check():
    if len(sys.argv) == 1:
        return scan("--cached")
    base, head = sys.argv[1:]
    if not all(re.fullmatch(r"[0-9a-f]{40}", arg) for arg in (base, head)):
        raise ValueError()
    findings = set()
    for commit in git("rev-list", base + ".." + head).decode().splitlines():
        parent = git("rev-list", "--parents", "-1", commit).decode().split()[1:]
        before = parent[0] if parent else "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        findings.update(scan(before, commit))
    return findings


if __name__ == "__main__":
    try:
        issues = check()
    except (ValueError, subprocess.CalledProcessError):
        sys.exit("Privacy check incomplete. Verify Git history and comparison range.")
    if issues:
        sys.exit("Review locally before publishing: " + ", ".join(sorted(issues)))
    print("Privacy check passed.")
