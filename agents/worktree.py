"""Detached Git worktrees and review of a fixed patch before applying it."""

import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from .errors import AetherError
from .read_cli import redact

_PROJECT = Path(__file__).resolve().parents[1]
_APPLY_LOCK = Lock()
_CHANGES = {"A": "created", "M": "edited", "D": "deleted"}


def _git(folder, *args, data=None):
    # Avoid inherited repository/index overrides and checkout hooks.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", "--literal-pathspecs",
             "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false",
             "-c", "submodule.recurse=false", *args],
            cwd=folder, env=env, input=data, stdin=subprocess.DEVNULL if data is None else None,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise AetherError("git_failed", "Git əməliyyatı alınmadı. Repozitoriyanı yoxlayın.") from None


def _git_path(folder, option):
    raw = _git(folder, "rev-parse", "--path-format=absolute", option)
    return Path(raw.decode("utf-8").rstrip("\r\n")).resolve(strict=True)


def _check_path(root, name):
    # files imports agents.errors, so load its path policy only when needed.
    from files.service import _parts, _unsafe

    parts = _parts(name)
    if not parts or "/".join(parts) != name or redact(name) != name:
        raise AetherError("unsafe_path", "Fayl yolu təhlükəsiz deyil.")
    current = root
    for part in parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if _unsafe(info):
            raise AetherError("unsafe_path", "Keçidlə fayl dəyişikliyinə icazə verilmir.")
    return current


@contextmanager
def _line_endings(source, changes):
    """Preserve LF checkouts even when Git for Windows defaults to CRLF."""
    edited = [name for name, kind in changes.items() if kind == "edited"]
    rules = []
    if edited:
        for entry in _git(source, "ls-files", "--eol", "-z", "--", *edited).split(b"\0"):
            if not entry:
                continue
            info, name = entry.decode("utf-8").split("\t", 1)
            if "w/lf" in info.split() and "eol=" not in info:
                pattern = "/" + name.replace("[", "\\[")
                rules.append(json.dumps(pattern, ensure_ascii=False) + " eol=lf\n")
    if not rules:
        yield ()
        return
    # Both check and apply use these temporary rules. Repository attributes take precedence.
    with tempfile.TemporaryDirectory(dir=_PROJECT / "data") as temp:
        attributes = Path(temp) / "attributes"
        attributes.write_text("".join(rules), encoding="utf-8", newline="\n")
        yield ("-c", f"core.attributesFile={attributes.as_posix()}")


@dataclass(frozen=True)
class Worktree:
    source: Path
    root: Path
    cwd: Path
    base: str

    def remove_if_clean(self):
        # Preserve partial results, including ignored and untracked files.
        try:
            if (_git(self.root, "rev-parse", "HEAD").decode().strip() == self.base
                    and not _git(self.root, "status", "--porcelain", "--ignored", "-z")):
                _git(self.source, "worktree", "remove", str(self.root))
        except AetherError:
            pass

    def undo_applied_patch(self, changes, patch):
        """Only undo the reviewed diff in the disposable copy. Never force removal."""
        try:
            if (self.root.parent != _PROJECT / "data" / "worktrees"
                    or self.root.resolve(strict=True) != self.root
                    or _git(self.root, "rev-parse", "HEAD").decode().strip() != self.base
                    or _git(self.root, "ls-files", "--others", "-z")
                    or _git(self.root, "diff", "--cached", "--ita-invisible-in-index", "--name-only")
                    or self.review() != (changes, patch)):
                return
            _git(self.root, "apply", "--reverse", "--whitespace=nowarn", "-", data=patch)
            created = [name for name, kind in changes.items() if kind == "created"]
            if created:
                _git(self.root, "restore", "--staged", "--", *created)
        except (AetherError, OSError, ValueError):
            # Cleanup failure must not turn a successful application into a failed run.
            pass

    def review(self):
        """Build a diff from the original commit, including newly created files."""
        if (self.root.resolve(strict=True) != self.root
                or _git_path(self.root, "--show-toplevel") != self.root
                or _git_path(self.root, "--git-common-dir") != _git_path(self.source, "--git-common-dir")):
            raise AetherError("invalid_worktree", "İş nüsxəsinin yolu dəyişib.")
        new = _git(self.root, "ls-files", "--others", "--exclude-standard", "-z")
        names = [name.decode("utf-8") for name in new.split(b"\0") if name]
        for name in names:
            _check_path(self.root, name)
        if names:
            _git(self.root, "add", "--intent-to-add", "--", *names)
        diff = ("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color")
        records = _git(self.root, *diff, "--name-status", "-z", self.base, "--")
        fields = records.decode("utf-8").split("\0")[:-1]
        changes = {}
        for code, name in zip(fields[::2], fields[1::2], strict=True):
            path = _check_path(self.root, name)
            if code not in _CHANGES or not path.is_relative_to(self.cwd):
                raise AetherError("unsafe_patch", "Dəyişiklik seçilmiş qovluqdan kənara çıxır.")
            changes[name] = _CHANGES[code]
        if not changes:
            return {}, b""
        patch = _git(self.root, *diff, "--src-prefix=a/", "--dst-prefix=b/", "--binary",
                     "--full-index", self.base, "--", *changes)
        if len(patch) > 200_000 or b"\nGIT binary patch\n" in patch:
            raise AetherError("unsafe_patch", "Dəyişiklik tam mətn kimi göstərilə bilmir.")
        text = patch.decode("utf-8")
        if not patch or redact(text) != text:
            raise AetherError("unsafe_patch", "Dəyişikliyi təhlükəsiz göstərmək mümkün olmadı.")
        return changes, patch

    def apply(self, changes, patch):
        # Apply only reviewed bytes. Reject overlaps with local edits or another run.
        with _APPLY_LOCK:
            if (self.source.resolve(strict=True) != self.source
                    or _git(self.source, "rev-parse", "HEAD").decode().strip() != self.base):
                raise AetherError("stale_patch", "Əsas nüsxənin Git versiyası dəyişib.")
            for name, change in changes.items():
                path = _check_path(self.source, name)
                if change == "created" and path.exists():
                    raise AetherError("stale_patch", "Əsas nüsxədə eyni adlı fayl var.")
            if _git(self.source, "diff", "--name-only", "--no-ext-diff", "--no-textconv",
                    self.base, "--", *changes):
                raise AetherError("stale_patch", "Əsas nüsxədə həmin fayllar artıq dəyişib.")
            with _line_endings(self.source, changes) as config:
                options = (*config, "apply", "--whitespace=nowarn")
                _git(self.source, *options, "--check", "-", data=patch)
                _git(self.source, *options, "-", data=patch)
        self.undo_applied_patch(changes, patch)


def create(cwd, run_id):
    parent = _PROJECT / "data" / "worktrees"
    if not cwd.is_relative_to(_PROJECT) or cwd.is_relative_to(parent):
        raise AetherError("invalid_cwd", "Yazma rejimi yalnız AETHER daxilində işləyir.")
    source = _git_path(cwd, "--show-toplevel")
    common = _git_path(cwd, "--git-common-dir")
    if not source.is_relative_to(_PROJECT) or not common.is_relative_to(_PROJECT):
        raise AetherError("invalid_cwd", "Git qovluğu AETHER daxilində olmalıdır.")
    base = _git(source, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    for entry in _git(source, "ls-tree", "-r", "-z", base).split(b"\0"):
        if entry:
            metadata, name = entry.split(b"\t", 1)
            if not metadata.startswith((b"100644 ", b"100755 ")):
                raise AetherError("unsafe_path", "Git nüsxəsində keçid və ya alt modul var.")
            _check_path(source, name.decode("utf-8"))
    for folder in (parent.parent, parent):
        folder.mkdir(exist_ok=True)
        if folder.resolve(strict=True) != folder:
            raise AetherError("unsafe_path", "İş nüsxəsi üçün qovluq təhlükəsiz deyil.")
    target = parent / run_id
    if os.path.lexists(target):
        raise AetherError("invalid_worktree", "İş nüsxəsi artıq mövcuddur.")
    _git(source, "worktree", "add", "--detach", str(target), base)
    work = Worktree(source, target, target / cwd.relative_to(source), base)
    if not work.cwd.is_dir() or work.cwd.resolve() != work.cwd:
        work.remove_if_clean()
        raise AetherError("invalid_cwd", "Seçilmiş qovluq Git versiyasında yoxdur.")
    return work
