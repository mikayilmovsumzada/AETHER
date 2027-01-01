"""Agent sessiyalarını yaddaşda izləyir və CLI hadisələrini ötürür."""

import json
import os
import signal
import subprocess
import time
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from . import claude_work, codex_work, direct, discovery, read_cli, worktree, write_cli
from .errors import AetherError

_runs = {}
_lock = Lock()


@dataclass
class _Run:
    info: dict
    process: subprocess.Popen
    log: list = field(default_factory=list)
    stopping: bool = False
    session: write_cli.Session | None = None

    def record(self, event_type, **fields):
        self.log.append({
            "seq": len(self.log) + 1,
            "ts": time.time(),
            "run_id": self.info["run_id"],
            "type": event_type,
            **fields,
        })


def start(provider, model, effort, prompt, cwd, mode="read"):
    """Agent prosesini başladır və sessiyanın ID-sini qaytarır."""
    if mode not in ("read", "write", "work") or (mode == "write" and provider != "codex"):
        raise AetherError("unsupported_mode", "Bu agent seçilmiş rejimi dəstəkləmir.")
    if not isinstance(prompt, str) or not prompt.strip():
        raise AetherError("invalid_prompt", "Tapşırıq boş ola bilməz.")
    try:
        prompt.encode("utf-8")
    except UnicodeError:
        raise AetherError("invalid_prompt", "Tapşırığı UTF-8 formatına çevirmək olmur.") from None
    try:
        working_dir = Path(cwd).absolute()
        if not working_dir.is_dir() or working_dir.resolve(strict=True) != working_dir:
            raise NotADirectoryError
    except (OSError, TypeError, ValueError, RuntimeError):
        raise AetherError("invalid_cwd", "İş qovluğu mövcud deyil və ya açıla bilmir.") from None

    executable, load_models = read_cli.selection(provider)
    if not executable:
        raise AetherError("unavailable_provider", "Agentin CLI aləti əlçatan deyil.")
    models = load_models()
    if not models:
        raise AetherError("unavailable_provider", "Agentin model kataloqu əlçatan deyil.")
    selected = next((entry for entry in models if entry["id"] == model), None)
    if selected is None:
        raise AetherError("invalid_model", "Bu model provayderin kataloqunda yoxdur.")
    if effort not in (selected["efforts"] or [""]):
        raise AetherError("invalid_effort", "Bu səy səviyyəsi seçilmiş modeldə mövcud deyil.")

    read_cli.preflight(provider, working_dir)
    run_id = uuid4().hex
    work = None
    if mode == "work" and not discovery.supports_work(provider, executable):
        raise AetherError("unsupported_mode", "Bu CLI versiyasında iş rejimi yoxlanmayıb.")
    keeps_out = mode == "work" and provider == "claude" and claude_work.ClaudeWork.keeps_out
    before = direct.snapshot(working_dir, collect=mode == "work", closed=[] if keeps_out else None)
    if mode == "write":
        if not discovery.supports_write(executable):
            raise AetherError("unsupported_mode", "Yazma üçün Git və Codex app-server tələb olunur.")
        try:
            work = worktree.create(working_dir, run_id)
        except (OSError, ValueError, RuntimeError):
            raise AetherError("worktree_failed", "Git iş nüsxəsini yaratmaq mümkün olmadı.") from None
        working_dir = work.cwd
        args = write_cli.arguments(executable)
    elif mode == "work":
        args = (codex_work.arguments(executable) if provider == "codex"
                else claude_work.arguments(executable, model, effort))
    else:
        args = read_cli.arguments(provider, executable, model, effort, working_dir)

    process_options = (
        {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt"
        else {"start_new_session": True}
    )
    if os.name == "nt" and provider == "codex" and "CODEX_WINDOWS_REGISTERED_CORE" in os.environ:
        # Birbaşa başladılan CLI Desktop paketinin proses kimliyini daşımır.
        environment = os.environ.copy()
        del environment["CODEX_WINDOWS_REGISTERED_CORE"]
        process_options["env"] = environment
    try:
        process = subprocess.Popen(
            args,
            cwd=working_dir,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **process_options,
        )
    except (OSError, ValueError):
        if work:
            work.remove_if_clean()
        raise AetherError("start_failed", "Agentin CLI prosesini başlatmaq mümkün olmadı.") from None

    run = _Run({
        "run_id": run_id, "provider": provider, "model": model, "effort": effort,
        "status": "running", "started": time.time(), "finished": None,
        "cwd": str(working_dir), "title": model,
    }, process)
    if mode in ("write", "work"):
        if work:
            run.session = write_cli.Session(run, _lock, work)
        else:
            adapter = codex_work.CodexWork if provider == "codex" else claude_work.ClaudeWork
            run.session = adapter(run, _lock)
        worker = Thread(target=_collect_write, args=(run, prompt, before), daemon=True)
    else:
        worker = Thread(target=_collect, args=(run, read_cli.payload(provider, prompt, working_dir)), daemon=True)
    with _lock:
        _runs[run_id] = run
        run.record("started", provider=provider, model=model, effort=effort, mode=mode)
        try:
            worker.start()
        except RuntimeError:
            del _runs[run_id]
            _terminate(process)
            process.stdin.close()
            process.stdout.close()
            process.wait()
            if work:
                work.remove_if_clean()
            raise AetherError("start_failed", "Agentin hadisə axınını başlatmaq mümkün olmadı.") from None
    return run_id


def events(run_id, after=0):
    """Verilən sıra nömrəsindən sonrakı hadisələri qaytarır."""
    if type(after) is not int or after < 0:
        raise AetherError("invalid_sequence", "Hadisə nömrəsi mənfi olmayan tam ədəd olmalıdır.")
    with _lock:
        return deepcopy(_get_run(run_id).log[after:])


def runs():
    """Sessiyaları ən yenisindən başlayaraq qaytarır."""
    with _lock:
        return [run.info.copy() for run in reversed(_runs.values())]


def approve(run_id, approval_id, allow):
    """Yalnız göstərilən aktiv sorğuya bir dəfə cavab verir."""
    if type(allow) is not bool or not isinstance(approval_id, str):
        raise AetherError("invalid_approval", "Təsdiq üçün sorğu ID-si və bəli/xeyr cavabı lazımdır.")
    with _lock:
        session = _get_run(run_id).session
    if session is None:
        raise AetherError("unknown_approval", "Bu təsdiq sorğusu aktiv deyil.")
    session.respond(approval_id, allow)


def stop(run_id):
    """Davam edən sessiyanın proses ağacını dayandırır."""
    with _lock:
        run = _get_run(run_id)
        if run.info["finished"] is not None or run.stopping:
            return
        if run.session:
            if run.session.applying:
                raise AetherError("applying", "Təsdiqlənmiş dəyişiklik tətbiq olunur.")
            run.session.cancel()
        run.stopping = True
    if run.process.poll() is None:
        _terminate(run.process)


def _get_run(run_id):
    run = _runs.get(run_id) if isinstance(run_id, str) else None
    if run is None:
        raise AetherError("unknown_run", "Agent sessiyası tapılmadı.")
    return run


def _send_prompt(stream, prompt, sent):
    try:
        with stream:
            stream.write(prompt)
        sent.set()
    except OSError:
        pass


def _collect(run, prompt):
    process = run.process
    provider = run.info["provider"]
    sent = Event()
    writer = Thread(target=_send_prompt, args=(process.stdin, prompt, sent), daemon=True)
    result = None
    has_text = False
    try:
        writer.start()
        with process.stdout as output:
            for line in output:
                try:
                    record = json.loads(line.decode("utf-8-sig", errors="replace"))
                except (ValueError, RecursionError):
                    continue
                if not isinstance(record, dict):
                    continue
                for event_type, fields in read_cli.parse(provider, record, has_text, run.info["cwd"]):
                    if event_type == "result":
                        result = fields
                    else:
                        has_text = has_text or event_type == "text"
                        with _lock:
                            if not run.stopping:
                                run.record(event_type, **fields)
    except (OSError, RuntimeError):
        result = None
        _terminate(process)
    finally:
        return_code = process.wait()
        if writer.ident is not None:
            writer.join()
        else:
            process.stdin.close()
            process.stdout.close()

    _finish(run, return_code == 0 and sent.is_set() and result and result["ok"],
            result["usage"] if result else None)


def _collect_write(run, prompt, before):
    session = run.session
    process = run.process
    success = False
    error = "Agent sessiyası uğursuz başa çatdı."
    try:
        try:
            success = session.execute(prompt)
        finally:
            with _lock:
                session.pending.clear()
            process.stdin.close()
            process.stdout.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                _terminate(process)
                process.wait()
        success = success and process.returncode == 0
        if session.work and success and not run.stopping:
            session.review()
    except AetherError as exc:
        success = False
        error = exc.message
    except (OSError, ValueError, EOFError, KeyError, TypeError, AttributeError, RuntimeError):
        success = False
    finally:
        if process.poll() is None:
            _terminate(process)
            process.wait()
        if session.work:
            session.work.remove_if_clean()
        else:
            try:
                for path, change in direct.changes(session.cwd, before, [] if session.keeps_out else None):
                    with _lock:
                        run.record("file", path=path, change=change)
            except AetherError as exc:
                success = False
                error = exc.message
        _finish(run, success, session.usage, error)


def _finish(run, success, usage, error="Agent sessiyası uğursuz başa çatdı."):
    with _lock:
        if run.session:
            run.session.cancel()
            run.session = None
        if run.stopping:
            status = "stopped"
        elif success:
            status = "ok"
        else:
            status = "failed"
            run.record("error", message=error)
        run.info.update(status=status, finished=time.time())
        run.record("finished", status=status, usage=usage)


def _terminate(process):
    try:
        if os.name == "nt":
            taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
            result = subprocess.run(
                [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=5,
            )
            if result.returncode == 0:
                return
        else:
            os.killpg(process.pid, signal.SIGKILL)
            return
    except (KeyError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        process.kill()
    except OSError:
        pass
