"""Move trash payloads without exposing an incomplete copy."""

import errno
import os
import shutil
import stat
import tempfile
from pathlib import Path

from agents.errors import AetherError
from . import service

_BLOCK = 1024 * 1024


def _mismatch():
    raise AetherError("copy_failed", "Nüsxə orijinalla eyni deyil. Mənbə saxlanıldı.")


def verify_bytes(path, original):
    with service._at(path.parent, (path.name,)) as (_, fd, info):
        if info.st_size != len(original):
            _mismatch()
        with open(fd, "rb", closefd=False) as saved:
            for start in range(0, len(original), _BLOCK):
                if saved.read(_BLOCK) != original[start:start + _BLOCK]:
                    _mismatch()


def _copy_file(fd, destination):
    with open(fd, "rb", closefd=False) as source:
        with destination.open("xb") as output:
            shutil.copyfileobj(source, output, _BLOCK)
            output.flush()
            os.fsync(output.fileno())
        source.seek(0)
        with service._at(destination.parent, (destination.name,)) as (_, saved_fd, _):
            with open(saved_fd, "rb", closefd=False) as saved:
                while True:
                    block = source.read(_BLOCK)
                    if saved.read(_BLOCK) != block:
                        _mismatch()
                    if not block:
                        break


def _copy_tree(source, destination, removed, parts=()):
    with service._at(source.parent, (source.name,)) as (_, fd, info):
        if stat.S_ISDIR(info.st_mode):
            destination.mkdir()
            with service._at(destination, (), mutation=True):
                names = os.listdir(source if os.name == "nt" else fd)
                for name in names:
                    if service._invalid_name(name) or service._closed((*parts, name)):
                        raise AetherError("closed", "Qovluqda qorunan fayl var.")
                    _copy_tree(source / name, destination / name, removed, (*parts, name))
                if set(os.listdir(destination)) != set(names):
                    _mismatch()
        else:
            _copy_file(fd, destination)
        removed.append((parts, info))


def _remove_verified(source, destination, entries):
    # Remove only the exact items copied, children first. Never recursively delete a live tree.
    removed = []
    try:
        for parts, info in entries:
            path = source.joinpath(*parts)
            with service._at(source.parent, (source.name, *parts)[:-1], mutation=True):
                current = path.lstat()
                if service._unsafe(current) or not os.path.samestat(current, info):
                    _mismatch()
                if stat.S_ISDIR(info.st_mode):
                    path.rmdir()
                else:
                    if (current.st_size, current.st_mtime_ns) != (info.st_size, info.st_mtime_ns):
                        _mismatch()
                    path.unlink()
                removed.append((parts, info))
    except (AetherError, OSError):
        # If a later removal fails, put back earlier items without replacing a new occupant.
        for parts, info in reversed(removed):
            path = source.joinpath(*parts)
            with service._at(source.parent, (source.name, *parts)[:-1], mutation=True):
                if stat.S_ISDIR(info.st_mode):
                    path.mkdir()
                else:
                    with service._at(destination, parts) as (_, fd, _):
                        _copy_file(fd, path)
        raise


def transfer(source, destination, recheck):
    """Use an atomic rename on one volume. Otherwise stage and verify on the target volume."""
    if os.path.lexists(destination):
        raise AetherError("exists", "Hədəf artıq mövcuddur.")
    recheck()
    try:
        os.rename(source, destination)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:
            raise
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".aether-") as temp:
        staged = Path(temp) / destination.name
        entries = []
        _copy_tree(source, staged, entries)
        recheck()
        if os.path.lexists(destination):
            raise AetherError("exists", "Hədəf artıq mövcuddur.")
        os.rename(staged, destination)
        _remove_verified(source, destination, entries)
