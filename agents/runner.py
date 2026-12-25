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

from . import read_cli
from .errors import AetherError

_runs = {}
_lock = Lock()


@dataclass
class _Run:
    info: dict
    process: subprocess.Popen
    log: list = field(default_factory=list)
    stopping: bool = False

    def record(self, event_type, **fields):
        self.log.append({
            "seq": len(self.log) + 1,
            "ts": time.time(),
            "run_id": self.info["run_id"],
            "type": event_type,
            **fields,
        })


def start(provider, model, effort, prompt, cwd, mode="read"):
    """Yalnız oxuma icazəsi ilə prosesi başladır və sessiyanın ID-sini qaytarır."""
    if mode != "read":
        raise AetherError("unsupported_mode", "Hazırda yalnız oxuma rejimi mövcuddur.")
    if not isinstance(prompt, str) or not prompt.strip():
        raise AetherError("invalid_prompt", "Tapşırıq boş ola bilməz.")
    try:
        prompt_bytes = prompt.encode("utf-8")
    except UnicodeError:
        raise AetherError("invalid_prompt", "Tapşırığı UTF-8 formatına çevirmək olmur.") from None
    try:
        working_dir = Path(cwd).resolve(strict=True)
        if not working_dir.is_dir():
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
            read_cli.arguments(provider, executable, model, effort),
            cwd=working_dir,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **process_options,
        )
    except (OSError, ValueError):
        raise AetherError("start_failed", "Agentin CLI prosesini başlatmaq mümkün olmadı.") from None

    run_id = uuid4().hex
    run = _Run({
        "run_id": run_id, "provider": provider, "model": model, "effort": effort,
        "status": "running", "started": time.time(), "finished": None,
        "cwd": str(working_dir), "title": model,
    }, process)
    with _lock:
        _runs[run_id] = run
        run.record("started", provider=provider, model=model, effort=effort, mode=mode)
        try:
            Thread(target=_collect, args=(run, prompt_bytes), daemon=True).start()
        except RuntimeError:
            del _runs[run_id]
            _terminate(process)
            process.stdin.close()
            process.stdout.close()
            process.wait()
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


def stop(run_id):
    """Davam edən sessiyanın proses ağacını dayandırır."""
    with _lock:
        run = _get_run(run_id)
        if run.info["finished"] is not None or run.stopping:
            return
        run.stopping = True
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
                for event_type, fields in read_cli.parse(provider, record, has_text):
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

    with _lock:
        if run.stopping:
            status = "stopped"
        elif return_code == 0 and sent.is_set() and result and result["ok"]:
            status = "ok"
        else:
            status = "failed"
            run.record("error", message="Agent sessiyası uğursuz başa çatdı.")
        run.info.update(status=status, finished=time.time())
        run.record("finished", status=status, usage=result["usage"] if result else None)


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
