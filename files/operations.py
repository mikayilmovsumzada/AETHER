"""Review changes in memory, apply them once, and restore saved originals on request."""

import codecs
import json
import os
import re
import stat
import sys
from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

from agents.errors import AetherError
from agents.read_cli import _CREDENTIAL, _PRIVATE_KEY, _TOKEN, redact
from . import service
from .transfer import transfer, verify_bytes

_plans = {}
_lock = Lock()
_TRASH = ("data", "trash")
_MASTER_TRASH = (*_TRASH, "master")


@dataclass(frozen=True)
class _Op:
    kind: str
    path: tuple
    to: tuple = ()
    text: str = ""

    @property
    def case_rename(self):
        return (self.kind == "rename" and self.to != self.path
                and self.to[-1].casefold() == self.path[-1].casefold())

    def describe(self, include_text=False):
        result = {"op": self.kind, "path": "/".join(self.path)}
        if self.to:
            result["to"] = "/".join(self.to)
        if include_text and self.kind == "write":
            result["text"] = self.text
        return result


def _path(value):
    parts = tuple(service._parts(value))
    if not parts:
        raise AetherError("protected_path", "Kök və daxili məlumat qovluğu qorunur.")
    return parts


def _protect(root_id, root, parts):
    if root_id == service._primary():
        if parts[0].casefold() == "data":
            raise AetherError("protected_path", "AETHER-in daxili məlumat qovluğu qorunur.")
        return
    aether = service._root(service._primary())
    target = root.joinpath(*parts)
    if target.is_relative_to(aether) or aether.is_relative_to(target):
        raise AetherError("protected_path", "AETHER fayllarını yalnız aether bölməsindən dəyişmək olar.")


def _parse(item):
    if not isinstance(item, dict):
        raise AetherError("invalid_op", "Əməliyyat düzgün göstərilməyib.")
    kind = item.get("op")
    path = _path(item.get("path"))
    if kind in ("mkdir", "delete") and set(item) == {"op", "path"}:
        return _Op(kind, path)
    if kind == "write" and set(item) == {"op", "path", "text"}:
        text = item["text"]
        if not isinstance(text, str) or "\0" in text:
            raise AetherError("invalid_text", "Yalnız adi mətn yazıla bilər.")
        try:
            text.encode("utf-8")
        except UnicodeError:
            raise AetherError("invalid_text", "Mətn UTF-8 formatına çevrilmir.") from None
        return _Op(kind, path, text=text)
    if kind == "rename" and set(item) == {"op", "path", "name"}:
        name = item["name"]
        if not isinstance(name, str) or "/" in name or "\\" in name or name in ("", "."):
            raise AetherError("invalid_path", "Yeni fayl adını göstərin.")
        return _Op(kind, path, _path("/".join((*path[:-1], name))))
    if kind in ("move", "rename") and set(item) == {"op", "path", "to"}:
        to = _path(item["to"])
        if kind == "move" or to[:-1] == path[:-1]:
            return _Op(kind, path, to)
    raise AetherError("invalid_op", "Əməliyyat və ya onun sahələri düzgün deyil.")


def _secrets(text):
    """Keep every occurrence, including significant trailing whitespace."""
    for pattern in (_PRIVATE_KEY, _CREDENTIAL, _TOKEN):
        for match in pattern.finditer(text):
            yield match.group(), match.start()


def _previous_text(root_id, source):
    if not source or source[0] != "file":
        return ""
    origin = source[1]
    if isinstance(origin, _Op):
        return origin.text
    try:
        return service.read(root_id, "/".join(origin), sys.maxsize)["text"]
    except AetherError as exc:
        if exc.code != "not_text":
            raise
        return ""


def _refuse_new_secrets(text, previous):
    """Each old match can justify one occurrence, in any order."""
    text = re.sub(r"\r\n?", "\n", text)
    known = first = None
    for value, offset in _secrets(text):
        if known is None:  # Only read the original when there is something to compare.
            old = re.sub(r"\r\n?", "\n", previous())
            known = Counter(key for key, _ in _secrets(old))
        if known[value]:
            known[value] -= 1
        elif first is None or offset < first:
            first = offset
    if first is not None:
        line = text.count("\n", 0, first) + 1
        raise AetherError("new_secret", "Açara və ya parola oxşayan yeni mətn yazmaq olmaz "
                                        f"(sətir {line}). Faylda əvvəldən olanlar qala bilər.")


def _stamp(info):
    identity = (info.st_dev, info.st_ino)
    if stat.S_ISDIR(info.st_mode):
        return ("dir", *identity)
    return ("file", *identity, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _selection_stamp(root_id):
    if root_id == service._primary():
        return None
    with service._target(service._primary(), ("cortex", "root.txt")) as (_, _, info):
        return _stamp(info)


def _snapshot(root_id, ops):
    """Record identities of ancestors and all entries affected by directory moves."""
    state = {}
    expanded = set()
    root = service._root(root_id)

    def visit(path, recursive=False):
        if path in state and (not recursive or path in expanded):
            return
        if path:
            visit(path[:-1])
            if path[:-1] not in state:
                return
        try:
            with service._at(root, path) as (target, fd, info):
                state[path] = _stamp(info)
                if recursive and stat.S_ISDIR(info.st_mode):
                    expanded.add(path)
                    for name in os.listdir(target if os.name == "nt" else fd):
                        if service._invalid_name(name) or service._closed((*path, name)):
                            raise AetherError("closed", "Qovluqda qorunan fayl var.")
                        visit((*path, name), True)
        except AetherError as exc:
            if not path or exc.code != "not_found":
                raise
            # An 8.3 alias or a spelling with different case may still exist.
            with service._at(root, path[:-1]) as (parent, _, _):
                if os.path.lexists(parent / path[-1]):
                    raise AetherError("invalid_path", "Siyahıdakı tam addan istifadə edin.") from None

    if any(op.kind in ("delete", "write") for op in ops):
        try:
            trash = _TRASH if root_id == service._primary() else _MASTER_TRASH
            with service._target(service._primary(), trash) as (_, _, info):
                if not stat.S_ISDIR(info.st_mode):
                    raise AetherError("not_directory", "Zibil qovluğu əlçatan deyil.")
        except AetherError as exc:
            if exc.code != "not_found":
                raise
    for op in ops:
        visit(op.path, op.kind in ("delete", "move", "rename"))
        if op.to and not op.case_rename:
            visit(op.to)
    return state


def _advance(state, op, warnings):
    """Simulate ordered changes, including parents created earlier in this plan."""
    source = state.get(op.path)
    target = op.to or op.path
    if state.get(target[:-1], (None,))[0] != "dir":
        raise AetherError("not_directory", "Hədəf qovluğu mövcud deyil.")
    if op.kind == "write":
        if source:
            if source[0] != "file":
                raise AetherError("not_file", "Qovluğun üzərinə mətn yazıla bilməz.")
            warnings.append(f"Faylın məzmunu əvəz olunacaq — {redact('/'.join(op.path))}")
        state[op.path] = ("file", op)
        return
    if (op.kind == "mkdir" or op.to) and target in state:
        raise AetherError("exists", "Hədəfdə bu adda fayl və ya qovluq var.")
    if op.kind == "mkdir":
        state[op.path] = ("dir",)
        return
    if not source:
        raise AetherError("not_found", "Mənbə tapılmadı.")
    if op.kind == "delete":
        warnings.append(f"Zibil qovluğuna köçürüləcək — {redact('/'.join(op.path))}")
    if op.to[:len(op.path)] == op.path:
        raise AetherError("invalid_path", "Qovluq öz daxilinə köçürülə bilməz.")
    for path in list(state):
        if path[:len(op.path)] != op.path:
            continue
        stamp = state.pop(path)
        if op.to:
            new_path = op.to + path[len(op.path):]
            if service._closed(new_path):
                raise AetherError("closed", "Qorunan yola köçürmək olmaz.")
            state[new_path] = stamp


def propose(root_id, ops):
    """Validate the entire plan without creating any files or directories."""
    if not isinstance(ops, list) or not ops:
        raise AetherError("invalid_ops", "Əməliyyat siyahısı boş və ya yanlışdır.")
    operations = tuple(_parse(item) for item in ops)
    with _lock:
        root = service._root(root_id)
        selection = _selection_stamp(root_id)
        for op in operations:
            _protect(root_id, root, op.path)
            if op.to:
                _protect(root_id, root, op.to)
        before = _snapshot(root_id, operations)
        if not os.access(root, os.W_OK):
            raise AetherError("read_only", "Bu qovluğa yazmaq olmur.")
        # Moves carry the original path or latest write along with the file.
        state = {path: (stamp[0], path) for path, stamp in before.items()}
        warnings = []
        for op in operations:
            if op.kind == "write":
                _refuse_new_secrets(op.text, lambda: _previous_text(root_id, state.get(op.path)))
            _advance(state, op, warnings)
        plan_id = uuid4().hex
        _plans[plan_id] = root_id, root, selection, operations, before
    return {"plan_id": plan_id, "ops": [op.describe(True) for op in operations], "warnings": warnings}


def _stale():
    raise AetherError("stale_plan", "Plan hazırlandıqdan sonra fayl və ya qovluq dəyişib.")


def _formatted(text, original):
    """Use the original UTF-8 signature and line separators for edited text."""
    try:
        old_text = original.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AetherError("not_text", "Fayl UTF-8 mətn formatında deyil.") from None
    if "\0" in old_text:
        raise AetherError("not_text", "Fayl UTF-8 mətn formatında deyil.")
    endings = re.findall(r"\r\n?|\n", old_text)
    if endings:
        separators = iter(endings)
        after_cr = -1

        def separator(match):
            nonlocal after_cr
            ending = next(separators, endings[-1])
            # Adjacent CR and LF from two separate lines must not collapse into one.
            if match.start() == after_cr and ending == "\n":
                ending = "\r\n"
            after_cr = match.end() if ending == "\r" else -1
            return ending

        text = re.sub(r"\r\n?|\n", separator, text)
    # Check the final text against the actual bytes, even if metadata did not change.
    _refuse_new_secrets(text, lambda: old_text)
    prefix = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    return prefix + text.encode("utf-8")


def _origin(root_id, root):
    info = root.stat()
    return {"id": root_id, "path": str(root), "device": str(info.st_dev), "inode": str(info.st_ino)}


def _trash_path(stack, root_id, op, plan_id, index):
    primary = service._primary()
    folder = service._root(primary)
    master = root_id != primary
    parts = (*(_MASTER_TRASH if master else _TRASH), plan_id, str(index))
    for depth, name in enumerate(parts, 1):
        folder = folder / name
        folder.mkdir(exist_ok=depth < len(parts))
        stack.enter_context(service._target(primary, parts[:depth], mutation=True))
    if master:
        meta = folder.parent / "root.json"
        origin = _origin(root_id, service._root(root_id))
        if not os.path.lexists(meta):
            _publish(meta, json.dumps(origin, ensure_ascii=False).encode("utf-8"))
        if _read_origin(parts[:-1]) != origin:
            _stale()
    # Save only the original relative name. The payload may itself be a directory.
    with (folder.parent / f"{index}.path").open("xb") as record:
        record.write("/".join(op.path).encode("utf-8"))
        record.flush()
        os.fsync(record.fileno())
    return folder / op.path[-1]


def _publish(path, payload, replace=None):
    # Never expose a partial backup as a recoverable original.
    temporary = path.with_name(f".aether-{uuid4().hex}.tmp")
    stream = temporary.open("xb")
    try:
        with stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        (replace or _rename)(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _write(root_id, op, path, expected, backup):
    if not expected:
        _publish(path, op.text.encode("utf-8"))
        return
    with service._target(root_id, op.path) as (_, fd, info):
        if _stamp(info) != expected:
            _stale()
        with open(fd, "rb", closefd=False) as stream:
            original = stream.read()
        payload = _formatted(op.text, original)
        def verified(temporary, destination):
            verify_bytes(temporary, original)
            _rename(temporary, destination)

        _publish(backup, original, verified if root_id != service._primary() else None)

    def replace(temporary, destination):
        with service._target(root_id, op.path) as (_, _, info):
            if _stamp(info) != expected:
                _stale()
        os.replace(temporary, destination)

    _publish(path, payload, replace)


def _rename(source, destination):
    if os.path.lexists(destination):
        raise AetherError("exists", "Hədəf artıq mövcuddur.")
    os.rename(source, destination)


def _execute(root_id, op, state, plan_id, index):
    result = op.describe()
    with ExitStack() as stack:
        parent, _, _ = stack.enter_context(service._target(root_id, op.path[:-1], mutation=True))
        source = parent / op.path[-1]
        if op.to:
            destination, _, _ = stack.enter_context(service._target(root_id, op.to[:-1], mutation=True))
        current = _snapshot(root_id, [op])
        if any(state.get(path) != stamp for path, stamp in current.items()):
            _stale()
        if any(path[:len(op.path)] == op.path and path not in current for path in state):
            _stale()
        backup = None
        if op.kind == "delete" or (op.kind == "write" and op.path in state):
            backup = _trash_path(stack, root_id, op, plan_id, index)
            result["trash"] = backup.relative_to(service._root(service._primary())).as_posix()
        if op.kind == "write":
            _write(root_id, op, source, state.get(op.path), backup)
        elif op.kind == "mkdir":
            source.mkdir()
        elif op.kind == "delete":
            if root_id == service._primary():
                _rename(source, backup)
            else:
                def unchanged():
                    if _snapshot(root_id, [op]) != current:
                        _stale()

                transfer(source, backup, unchanged)
        elif op.case_rename and os.name == "nt":
            target = destination / op.to[-1]
            if os.path.lexists(target) and not os.path.samestat(source.lstat(), target.lstat()):
                raise AetherError("exists", "Hədəf artıq mövcuddur.")
            os.rename(source, target)
        else:
            _rename(source, destination / op.to[-1])
    return result


def apply(plan_id):
    """Consume a reviewed plan once. Stop on the first failure and report the remaining work."""
    with _lock:
        plan = _plans.pop(plan_id, None) if isinstance(plan_id, str) else None
        if plan is None:
            raise AetherError("unknown_plan", "Plan tapılmadı və ya artıq istifadə olunub.")
        root_id, root, selection, operations, state = plan
        done = []
        failed = []
        try:
            for index, op in enumerate(operations):
                try:
                    selected = service._root(root_id)
                    stamp = _selection_stamp(root_id)
                except AetherError:
                    _stale()
                if selected != root or stamp != selection:
                    _stale()
                if index == 0 and _snapshot(root_id, operations) != state:
                    _stale()
                _protect(root_id, root, op.path)
                if op.to:
                    _protect(root_id, root, op.to)
                done.append(_execute(root_id, op, state, plan_id, index))
                if index + 1 < len(operations):
                    _advance(state, op, [])
                    if op.kind != "delete":
                        path = op.to or op.path
                        with service._target(root_id, path) as (_, _, info):
                            state[path] = _stamp(info)
        except (AetherError, OSError) as exc:
            code = getattr(exc, "code", "access_denied")
            message = getattr(exc, "message", "Fayl əməliyyatı alınmadı.")
            for op in operations[len(done):]:
                failed.append({**op.describe(), "code": code, "message": message})
                code, message = "skipped", "Əvvəlki xəta səbəbindən icra olunmadı."
        return {"done": done, "failed": failed}


def _metadata(folder, name):
    with service._target(service._primary(), (*folder, name)) as (_, fd, info):
        if not stat.S_ISREG(info.st_mode) or info.st_size > 131_072:
            raise AetherError("invalid_trash", "Bərpa məlumatı yanlışdır.")
        with open(fd, "rb", closefd=False) as stream:
            return stream.read().decode("utf-8")


def _read_origin(folder):
    try:
        data = json.loads(_metadata(folder, "root.json"))
        if isinstance(data, dict) and all(isinstance(data.get(k), str) for k in ("id", "path", "device", "inode")):
            return data
    except (AetherError, ValueError, RecursionError):
        pass
    raise AetherError("invalid_trash", "Bərpa üçün mənbə qovluğunun məlumatı tapılmadı və ya yanlışdır.")


def _check_origin(origin, expected):
    primary = service._primary()
    if origin is None:
        if expected is None or expected == primary:
            return primary
    else:
        master = service._master()
        if master and expected in (None, master[0]) and origin == _origin(*master):
            return master[0]
    raise AetherError("root_changed", "Əsas qovluq dəyişib. Bərpa üçün əvvəlki qovluğu seçin.")


def _restore_entry(root_id, origin, folder, index):
    primary = service._primary()
    destination = _path(_metadata(folder, index + ".path"))
    root = service._root(root_id)
    _protect(root_id, root, destination)
    source = (*folder, index, destination[-1])
    op = _Op("move", source, destination if origin is None else ())
    state = _snapshot(primary, [op])
    if source not in state:
        return None  # already restored or the original operation never finished
    if origin is None:
        _advance(state.copy(), op, [])
        _execute(primary, op, state, None, None)
    else:
        for path in state:
            if path[:len(source)] == source and service._closed(destination + path[len(source):]):
                raise AetherError("closed", "Qorunan yola bərpa etmək olmaz.")
        with (service._target(primary, source[:-1], mutation=True) as (saved, _, _),
              service._target(root_id, destination[:-1], mutation=True) as (parent, _, _)):
            def unchanged():
                _check_origin(origin, root_id)
                if _snapshot(primary, [op]) != state:
                    _stale()

            transfer(saved / source[-1], parent / destination[-1], unchanged)
    return {"path": "/".join(destination), "trash": "/".join(source)}


def restore(plan_id, root_id=None):
    """Only restore to the original, currently selected directory. Never follow a saved path as a root."""
    if not isinstance(plan_id, str) or not re.fullmatch("[0-9a-f]{32}", plan_id):
        raise AetherError("unknown_plan", "Bərpa planı tapılmadı.")
    with _lock, ExitStack() as stack:
        for base in (_MASTER_TRASH, _TRASH):
            folder = (*base, plan_id)
            try:
                path, fd, info = stack.enter_context(service._target(service._primary(), folder, mutation=True))
                break
            except AetherError as exc:
                if exc.code != "not_found":
                    raise
        else:
            raise AetherError("unknown_plan", "Bərpa planı tapılmadı.")
        if not stat.S_ISDIR(info.st_mode):
            raise AetherError("invalid_trash", "Bərpa qovluğu tapılmadı.")
        origin = _read_origin(folder) if base == _MASTER_TRASH else None
        selected = _check_origin(origin, root_id)
        names = os.listdir(path if os.name == "nt" else fd)
        indices = {name.partition(".")[0] for name in names if re.fullmatch(r"[0-9]+(?:\.path)?", name)}
        done, failed = [], []
        for index in sorted(indices, key=int):
            try:
                if index + ".path" not in names:
                    raise AetherError("missing_metadata", "Əvvəlki yer qeydə alınmayıb.")
                entry = _restore_entry(selected, origin, folder, index)
                if entry:
                    done.append(entry)
            except (AetherError, OSError, UnicodeError) as exc:
                failed.append({"step": int(index), "code": getattr(exc, "code", "invalid_trash"),
                               "message": getattr(exc, "message", "Bərpa mümkün olmadı.")})
        return {"done": done, "failed": failed}
