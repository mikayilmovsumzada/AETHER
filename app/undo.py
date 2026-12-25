"""Taking back what one working agent did to a folder.

Before and after such a run the folder's files are kept in the folder's own Git, under refs/aether/<key>/. No branch, index or
file of the person is touched and an ordinary push does not send these refs. Taking a run back changes only the files that run
changed, and only where nobody has changed them since. What Git ignores (films, renders, packages) and closed files (keys, .env)
are not kept, so they cannot be brought back.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

KEPT = 20  # runs per repository that can still be taken back
LARGE = 100 << 20  # a bigger file is left out: it would make the repository heavy
KEY = re.compile(r"job-[0-9a-f]{32}")


class Failed(Exception):
    """Git could not do it."""


def git(folder, *args, data=None, index=None):
    # An agent may have written in this folder: no hooks, no file watcher and nothing inherited from the outside.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    for who in ("AUTHOR", "COMMITTER"):
        env.update({f"GIT_{who}_NAME": "AETHER", f"GIT_{who}_EMAIL": "aether@localhost"})
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        return subprocess.run(["git", "--no-optional-locks", "--literal-pathspecs", "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", *args],
                              cwd=folder, env=env, input=data, stdin=subprocess.DEVNULL if data is None else None, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        raise Failed from None


def kept(folder):
    """Whether the folder belongs to a Git repository, so that a run in it can be taken back."""
    try:
        return git(folder, "rev-parse", "--is-inside-work-tree").strip() == b"true"
    except Failed:
        return False


def place(folder, above, name):
    """The file's full path, or None when it is closed, outside or behind a link. `above`: the folder's own place in the map."""
    from agents.errors import AetherError
    from files.service import _parts, _unsafe

    try:
        parts = _parts("/".join([*above, name]))[len(above):]
    except AetherError:
        return None
    if not parts or "/".join(parts) != name:
        return None
    here = Path(folder)
    for part in parts:
        here = here / part
        try:
            if _unsafe(here.lstat()):
                return None
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return here


def hashes(folder, above, names, write=False):
    """name -> Git's name for the exact bytes on disk (no line-ending changes). Files that cannot be kept are left out."""
    good = []
    for name in names:
        path = place(folder, above, name)
        try:
            if path is None or not path.is_file() or path.stat().st_size > LARGE:
                continue
            with path.open("rb"):  # another program may hold it
                good.append(name)
        except OSError:
            continue
    if not good:
        return {}
    out = git(folder, "hash-object", *(["-w"] if write else []), "--no-filters", "--stdin-paths", data="".join(n + "\n" for n in good).encode())
    return dict(zip(good, out.decode().split(), strict=True))


def tree(folder, ref):
    """name -> blob of a kept point."""
    found = {}
    for line in git(folder, "ls-tree", "-r", "-z", "--full-tree", ref).decode().split("\0"):
        if line:
            info, name = line.split("\t", 1)
            found[name] = info.split()[2]
    return found


def has(folder, key, side):
    try:
        return bool(git(folder, "rev-parse", "--verify", "--quiet", f"refs/aether/{key}/{side}^{{commit}}"))
    except Failed:
        return False


def keep(folder, above, key, side):
    """Keeps the folder as it is now. side: "before" or "after" the run, or "late": its end was missed."""
    names = {n for n in git(folder, "ls-files", "-z", "-c", "-o", "--exclude-standard").decode().split("\0") if n and not n.endswith("/")}
    if side != "before":  # a file the agent has just told Git to ignore did not disappear
        names |= set(tree(folder, f"refs/aether/{key}/before"))
    found = hashes(folder, above, sorted(names), write=True)
    where = git(folder, "rev-parse", "--absolute-git-dir").decode().rstrip("\r\n")
    with tempfile.TemporaryDirectory() as temp:
        index, own = Path(temp, "index"), (f"--git-dir={where}", f"--work-tree={folder}")
        git(folder, *own, "update-index", "-z", "--index-info", data="".join(f"100644 {blob}\t{name}\0" for name, blob in found.items()).encode(), index=index)
        made = git(folder, *own, "write-tree", index=index).decode().strip()
    point = git(folder, "commit-tree", made, "-m", f"AETHER: {key} {side}").decode().strip()
    git(folder, "update-ref", f"refs/aether/{key}/{side}", point)
    if side == "before":
        thin(folder, key)


def thin(folder, new):
    """Forgets the oldest runs; Git itself clears their files away later."""
    refs = git(folder, "for-each-ref", "--sort=-creatordate", "--format=%(refname)", "refs/aether/").decode().split()
    keys = list(dict.fromkeys([new, *(r.split("/")[2] for r in refs)]))
    for ref in refs:
        if ref.split("/")[2] in keys[KEPT:]:
            git(folder, "update-ref", "-d", ref)


def plan(folder, above, key, end="after"):
    """What taking the run back would do now: (steps, names somebody has changed since). A step: (name, what, blob to have, blob expected)."""
    before, after = tree(folder, f"refs/aether/{key}/before"), tree(folder, f"refs/aether/{key}/{end}")
    names = sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n))
    now, steps, changed = hashes(folder, above, names), [], []
    for name in names:
        path = place(folder, above, name)
        there = now.get(name)
        if path is None or (there is None and path.exists()):  # a link, a folder or a busy file stands there now
            changed.append(name)
        elif there == before.get(name):
            continue  # it is already as it was
        elif there != after.get(name):
            changed.append(name)
        else:
            what = "remove" if name not in before else "restore" if name in after else "return"
            steps.append((name, what, before.get(name), there))
    return steps, changed


def back(folder, above, key, end="after"):
    """Does the plan. Every file is looked at once more just before it is changed. Returns (done, not done)."""
    steps, left = plan(folder, above, key, end)
    done = []
    for name, what, blob, expected in steps:
        try:
            data = git(folder, "cat-file", "blob", blob) if blob else None
            path = place(folder, above, name)
            if path is None or hashes(folder, above, [name]).get(name) != expected or (expected is None and path.exists()):
                left.append(name)
                continue
            if data is None:
                path.unlink()  # its contents stay in the point after the run
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                handle, temp = tempfile.mkstemp(prefix=".aether-", dir=path.parent)
                try:
                    with os.fdopen(handle, "wb") as f:
                        f.write(data)
                    os.replace(temp, path)
                except BaseException:
                    Path(temp).unlink(missing_ok=True)
                    raise
            done.append((name, what))
        except (OSError, Failed):
            left.append(name)
    return done, sorted(left)
