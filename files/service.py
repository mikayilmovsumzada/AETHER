"""İcazəli qovluqların siyahısı, qovluğa baxış və mətn oxuma."""

import hashlib
import ntpath
import os
import re
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path

from agents.errors import AetherError

_ROOTS = {"aether": Path(__file__).resolve().parents[1]}
_CLOSED_NAMES = {
    ".git", ".ssh", ".gnupg", ".netrc", ".npmrc", ".pypirc", "burpro",
    "acar.txt", "auth.json", "credentials.json", "credentials", "secrets.json",
    "token.json", "tokens.json", ".git-credentials", ".credentials.json", "client_secret.json",
    ".pgpass", ".htpasswd", ".my.cnf", ".vault-token", ".dockerconfigjson", "kubeconfig",
    "serviceaccountkey.json", "terraform.tfstate", "token.txt", "passwords.txt", "parol.txt", "acarlar.txt",
}
_CLOSED_EXTENSIONS = re.compile(
    r"\.(?:env|db\d*|sqlite\d*|duckdb|mdb|accdb|kdbx?|key|pem|pfx|p12|p8|ovpn|tfstate|jks|keystore|ppk|gpg|asc)"
    r"(?:[.-]|$)"
)


def _primary():
    return next(iter(_ROOTS))


def _master():
    # The panel can replace this file while the service is running. Never cache its contents.
    try:
        with _target(_primary(), ("cortex", "root.txt")) as (_, fd, info):
            if not stat.S_ISREG(info.st_mode) or info.st_size > 131_072:
                return None
            with open(fd, "rb", closefd=False) as stream:
                value = stream.read(131_073).decode("utf-8-sig").strip()
        path = Path(value)
        if not path.is_absolute() or any(c in value for c in "\0\r\n"):
            return None
        resolved = path.resolve(strict=True)
        if (path != resolved or not resolved.is_dir() or resolved == _ROOTS[_primary()]
                or resolved.parent == resolved or Path.home().resolve().is_relative_to(resolved)):
            return None
        for folder in (resolved, *resolved.parents):
            if folder.name and (_closed(folder.parts) or _invalid_name(folder.name) or _unsafe(folder.lstat())):
                return None
        key = os.path.normcase(str(resolved)).encode("utf-8")
        return "master-" + hashlib.sha256(key).hexdigest()[:16], resolved
    except (AetherError, OSError, RuntimeError, ValueError):
        return None


def _root(root_id):
    if isinstance(root_id, str):
        if root_id in _ROOTS:
            return _ROOTS[root_id]
        if re.fullmatch(r"master-[0-9a-f]{16}", root_id):
            master = _master()
            if master and master[0] == root_id:
                return master[1]
    raise AetherError("unknown_root", "İcazəli qovluq tapılmadı və ya dəyişib.")


def roots():
    primary = _ROOTS[_primary()]
    entries = [{"id": _primary(), "path": str(primary), "writable": os.access(primary, os.W_OK)}]
    master = _master()
    if master:
        key, folder = master
        entries.append({"id": key, "path": str(folder),
                        "writable": not folder.is_relative_to(primary) and os.access(folder, os.W_OK)})
    return entries


def _closed(parts):
    name = parts[-1].casefold()
    return (
        name.startswith((".env", ".dev.vars", "credentials.", ".credentials.", "secrets.", ".secrets."))
        or (name.startswith(("client_secret_", "service-account")) and name.endswith(".json"))
        or name in _CLOSED_NAMES
        or name.partition(".")[0] in {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
        or bool(_CLOSED_EXTENSIONS.search(name))
        or (name == "private" and len(parts) > 1 and parts[-2].casefold() == ".ai-context")
    )


def _invalid_name(name):
    return name == ".." or ":" in name or "\\" in name or ntpath.isreserved(name)


def _parts(path):
    if not isinstance(path, str) or path.startswith(("/", "\\")):
        raise AetherError("invalid_path", "Nisbi fayl yolu göstərin.")
    parts = []
    for name in path.replace("\\", "/").split("/"):
        if name in ("", "."):
            continue
        if _invalid_name(name):
            raise AetherError("invalid_path", "Bu fayl yoluna icazə verilmir.")
        parts.append(name)
        if _closed(parts):
            raise AetherError("closed", "Bu ada yalnız siyahıda baxmaq olar.")
    return parts


def _unsafe(info):
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    if stat.S_ISDIR(info.st_mode):
        return False
    return not stat.S_ISREG(info.st_mode) or info.st_nlink != 1


if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _create_file = _kernel.CreateFileW
    _create_file.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    _create_file.restype = wintypes.HANDLE
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    _GENERIC_READ = 0x80000000
    _SHARE_READ = 1
    _SHARE_WRITE = 2
    _OPEN_EXISTING = 3
    _OPEN_REPARSE_POINT = 0x00200000
    _BACKUP_SEMANTICS = 0x02000000

    def _open_component(path, parent, *, mutation=False):
        # Only allow the listed spelling, so 8.3 aliases cannot hide a protected name.
        if parent is not None and path.name not in os.listdir(path.parent):
            raise FileNotFoundError
        # Windows reopens a rename destination's parent for FILE_WRITE_DATA.
        # Keep delete sharing disabled so the pinned directory cannot be renamed.
        share = _SHARE_READ | _SHARE_WRITE if mutation else _SHARE_READ
        handle = _create_file(
            str(path), _GENERIC_READ, share, None, _OPEN_EXISTING,
            _OPEN_REPARSE_POINT | _BACKUP_SEMANTICS, None,
        )
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        except OSError:
            _kernel.CloseHandle(handle)
            raise
else:
    def _open_component(path, parent):
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        return os.open(path if parent is None else path.name, flags, dir_fd=parent)


def _open_checked(stack, path, parent=None, *, mutation=False):
    if os.name == "nt" and mutation:
        fd = _open_component(path, parent, mutation=True)
    else:
        fd = _open_component(path, parent)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if _unsafe(info):
        raise AetherError("closed", "Bu fayla və ya keçidə giriş bağlıdır.")
    return fd, info


def _target(root_id, parts, *, mutation=False):
    return _at(_root(root_id), parts, mutation=mutation)


@contextmanager
def _at(root, parts, *, mutation=False):
    try:
        with ExitStack() as stack:
            path = root
            fd, info = _open_checked(stack, root, mutation=mutation)
            for name in parts:
                if not stat.S_ISDIR(info.st_mode):
                    raise NotADirectoryError
                path = path / name
                fd, info = _open_checked(stack, path, fd, mutation=mutation)
            yield path, fd, info
    except FileNotFoundError:
        raise AetherError("not_found", "Fayl və ya qovluq tapılmadı.") from None
    except NotADirectoryError:
        raise AetherError("not_directory", "Göstərilən yol qovluq deyil.") from None
    except (OSError, ValueError, OverflowError):
        raise AetherError("access_denied", "Fayla və ya qovluğa giriş mümkün olmadı.") from None


def tree(root_id, path=""):
    """Bir səviyyəni göstərir. Bağlı faylların ölçüsünü və tarixini gizlədir."""
    parts = _parts(path)
    entries = []
    with _target(root_id, parts) as (directory, fd, info):
        if not stat.S_ISDIR(info.st_mode):
            raise NotADirectoryError
        with os.scandir(directory if os.name == "nt" else fd) as children:
            for child in children:
                child_parts = [*parts, child.name]
                closed = _closed(child_parts) or _invalid_name(child.name)
                is_dir = False
                size = modified = None
                try:
                    # DirEntry.stat() on Windows does not report the hard link count.
                    metadata = os.lstat(child.path) if os.name == "nt" else child.stat(follow_symlinks=False)
                    is_dir = stat.S_ISDIR(metadata.st_mode)
                    closed = closed or _unsafe(metadata)
                    if not closed:
                        size = None if is_dir else metadata.st_size
                        modified = metadata.st_mtime
                except OSError:
                    closed = True
                entries.append({
                    "name": child.name, "path": "/".join(child_parts), "dir": is_dir,
                    "size": size, "modified": modified, "closed": closed,
                })
    return sorted(entries, key=lambda item: (not item["dir"], item["name"].casefold()))


def read(root_id, path, limit=200_000):
    """UTF-8 mətninin ilk limit simvolunu qaytarır."""
    if type(limit) is not int or limit < 0:
        raise AetherError("invalid_limit", "Simvol limiti mənfi olmayan tam ədəd olmalıdır.")
    with _target(root_id, _parts(path)) as (_, fd, info):
        if not stat.S_ISREG(info.st_mode):
            raise AetherError("not_file", "Oxumaq üçün fayl seçin.")
        try:
            with open(fd, "r", encoding="utf-8-sig", closefd=False) as stream:
                text = stream.read(min(limit, info.st_size) + 1)
        except UnicodeDecodeError:
            raise AetherError("not_text", "Fayl UTF-8 mətn formatında deyil.") from None
        if "\x00" in text:
            raise AetherError("not_text", "Fayl UTF-8 mətn formatında deyil.")
        return {"text": text[:limit], "truncated": len(text) > limit}
