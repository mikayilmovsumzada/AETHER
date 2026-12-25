"""Arxa plan izləyicisi: iş qovluğunda fayl yarananda, dəyişəndə və ya silinəndə xəritəni yeniləyir.

Onlayn nüsxəni də (beyin.nexusweb.az) yeniləyir: iş bitib yarım saat sakitlik olanda, ən çoxu üç saatdan bir.
Windows tapşırığı (\\NexusWeb\\SecondBrain) bunu giriş edəndə gizli başladır. Yalnız fayl adlarına, ölçülərinə
və tarixlərinə baxır, dəyişiklik görəndə build.py-ı işə salır. Dayandırmaq üçün: EMRLER.txt.
"""
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import build
import endir

HERE = Path(__file__).resolve().parent
LOG = HERE / "izle.log"
EVERY = 3        # seconds between looks
NAMES_WAIT = 9   # files appear or go: rebuild when the names stand still, or after this long at the latest
EDITS_WAIT = 60  # only contents change (a render, for example): wait for quiet, but not longer than this
RETRY = 60       # pause after a failed build
CALM, APART = 30 * 60, 3 * 3600  # online copy: after this long without changes, and this far apart
changed = time.time()  # last change seen


def log(text):
    try:
        if LOG.exists() and LOG.stat().st_size > 60_000:
            LOG.write_text("\n".join(LOG.read_text(encoding="utf-8").splitlines()[-200:]) + "\n", encoding="utf-8")
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%d.%m.%Y %H:%M:%S}  {text}\n")
    except OSError:
        pass


def look():
    """Names, sizes and dates of everything the map shows, plus the map's own source."""
    seen, stack = {}, [str(build.ROOT)]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for e in entries:
                    try:
                        if e.is_dir():
                            if not build.skip(e.name) and Path(e.path) != build.DATA:
                                stack.append(e.path)
                        else:
                            s = e.stat()
                            seen[e.path] = (s.st_size, s.st_mtime_ns)
                    except OSError:
                        continue
        except OSError:
            continue
    for p in [HERE / "build.py", *(HERE / "src").glob("*.*")]:
        try:
            seen[str(p)] = (p.stat().st_size, p.stat().st_mtime_ns)
        except OSError:
            continue
    return seen


def rebuild():
    r = subprocess.run(
        [sys.executable, "-B", str(HERE / "build.py")], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=180, env={**os.environ, "PYTHONUTF8": "1"}, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["naməlum xəta"])[-1])


def share():
    """Keeps the online copy up to date. yukle.py decides what may go and whether anything is new."""
    last = sent = 0.0
    while True:
        time.sleep(60)
        if changed <= sent or time.time() - changed < CALM or time.time() - last < APART or not (HERE / "online" / "onlayn.json").exists():
            continue
        last = time.time()
        try:
            r = subprocess.run(
                [sys.executable, "-B", str(HERE / "yukle.py"), "--ozu"], cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=3 * 3600, env={**os.environ, "PYTHONUTF8": "1"}, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            )
            for line in r.stdout.splitlines():
                if line.startswith(("  ", "Bitdi")):
                    log("onlayn: " + line.strip())
            if not r.returncode:
                sent = last
            else:
                log("onlayn nüsxə yenilənmədi: " + (r.stderr.strip().splitlines() or ["naməlum xəta"])[-1])
        except Exception as e:
            log(f"onlayn nüsxə yenilənmədi: {e}")


def main():
    global changed
    log("izləyici başladı")
    threading.Thread(target=share, daemon=True).start()
    try:
        endir.start()
    except OSError as e:
        log(f"endirmə başlamadı: {e}")
    done, before, since, wait_until = None, None, 0.0, 0.0
    while True:
        now = look()
        if before is not None and now != before:
            changed = time.time()
        if now != done:
            since = since or time.monotonic()
            waited, names = time.monotonic() - since, done is None or now.keys() != done.keys()
            quiet = before is not None and (now.keys() == before.keys() if names else now == before)
            settled = done is None or quiet or waited > (NAMES_WAIT if names else EDITS_WAIT)
            if settled and time.monotonic() >= wait_until:
                try:
                    rebuild()
                    if done is not None:
                        added, gone = len(now.keys() - done.keys()), len(done.keys() - now.keys())
                        if added or gone:
                            log(f"xəritə yeniləndi: {added} yeni, {gone} silinmiş fayl")
                    done, since = now, 0.0
                except Exception as e:  # keep watching whatever happens; try again later
                    log(f"xəta: {e}")
                    wait_until = time.monotonic() + RETRY
        else:
            since = 0.0
        before = now
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
