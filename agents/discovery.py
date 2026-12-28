"""Quraşdırılmış CLI-ləri və onların yerli model kataloqlarını tapır."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def providers():
    """Model sorğusu göndərmədən provayderləri və seçimlərini qaytarır."""
    results = []
    for provider_id, name, find_cli, load_models in (
        ("claude", "Claude Code", _find_claude, _claude_models),
        ("codex", "Codex", _find_codex, _codex_models),
    ):
        models = []
        executable = find_cli()
        if executable:
            models = load_models()
            if models and supports_work(provider_id, executable):
                for model in models:
                    model["work"] = True
            if provider_id == "codex" and models and supports_write(executable):
                for model in models:
                    model["write"] = True
            reason = "" if models else "Yerli model kataloqunda uyğun model tapılmadı."
        else:
            reason = f"{name} CLI tapılmadı."
        results.append({
            "id": provider_id,
            "name": name,
            "available": bool(models),
            # The modes that keep out of protected files by themselves.
            "closes": ["work"] if provider_id == "claude" and any(m.get("work") for m in models) else [],
            "reason": reason,
            "models": models,
        })
    results.append({
        "id": "antigravity",
        "name": "Antigravity",
        "available": False,
        "closes": [],
        "reason": "Antigravity adapteri hələ hazır deyil.",
        "models": [],
    })
    return results


# Only enable direct writes for versions with a verified permission protocol.
_WORK_VERSIONS = {
    "codex": b"codex-cli 0.180.0-alpha.5.1",
    "claude": b"2.1.319 (Claude Code)",
}


def supports_work(provider, executable):
    if provider not in _WORK_VERSIONS or os.name != "nt":
        return False
    try:
        result = subprocess.run(
            [executable, "--version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return result.returncode == 0 and result.stdout.strip() == _WORK_VERSIONS[provider]
    except (OSError, subprocess.SubprocessError):
        return False


def supports_write(executable):
    if not shutil.which("git"):
        return False
    try:
        result = subprocess.run(
            [executable, "app-server", "--help"], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.returncode == 0 and b"--stdio" in result.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _find_claude():
    path = shutil.which("claude")
    if path:
        return path
    suffix = ".exe" if os.name == "nt" else ""
    executable = Path.home() / ".local" / "bin" / f"claude{suffix}"
    return str(executable) if executable.is_file() else None


def _find_codex():
    path = shutil.which("codex")
    if path or sys.platform != "win32":
        return path

    powershell = shutil.which("powershell.exe")
    if not powershell:
        return None
    command = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "Get-AppxPackage -Name OpenAI.Codex | ForEach-Object { "
        "Join-Path $_.InstallLocation 'app\\resources\\codex.exe' }"
    )
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for line in result.stdout.splitlines():
            executable = Path(line.lstrip("\ufeff").strip())
            if executable.is_absolute() and executable.is_file():
                return str(executable)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def _read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _claude_models():
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    directory = home / "cache" / "model-catalog"
    try:
        # Claude Code yüklədiyi kataloqu hesab və müştəri üzrə saxlayır.
        path = max(directory.glob("*-ccd.json"), key=lambda file: file.stat().st_mtime_ns)
    except (OSError, ValueError):
        return []
    catalog = _read_json(path).get("catalog")
    config = catalog.get("config") if isinstance(catalog, dict) else None
    entries = config.get("models") if isinstance(config, dict) else None
    if not isinstance(entries, list):
        return []

    models = []
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or entry.get("disabled")
            or entry.get("section") == "deprecated"
        ):
            continue
        runtime = entry.get("runtime")
        if not isinstance(runtime, dict):
            runtime = {}
        thinking = entry.get("thinking")
        no_effort = isinstance(thinking, dict) and thinking.get("type") == "none"
        model = _model(
            entry.get("id"),
            runtime.get("effort_levels", [] if no_effort else None),
            runtime.get("default_effort", ""),
        )
        if model:
            models.append(model)
    return models


def _codex_models():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    entries = _read_json(home / "models_cache.json").get("models")
    if not isinstance(entries, list):
        return []

    models = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("visibility") != "list":
            continue
        levels = entry.get("supported_reasoning_levels")
        if not isinstance(levels, list):
            continue
        efforts = [level.get("effort") for level in levels if isinstance(level, dict)]
        model = _model(entry.get("slug"), efforts, entry.get("default_reasoning_level"))
        if model:
            models.append(model)
    return models


def _model(model_id, efforts, default_effort):
    if not isinstance(model_id, str) or not model_id or not isinstance(efforts, list):
        return None
    efforts = list(dict.fromkeys(effort for effort in efforts if isinstance(effort, str) and effort))
    if default_effort is None and not efforts:
        default_effort = ""
    if (efforts and default_effort not in efforts) or (not efforts and default_effort != ""):
        return None
    return {
        "id": model_id,
        "efforts": efforts,
        "default_effort": default_effort,
        "write": False,
        "work": False,
    }
