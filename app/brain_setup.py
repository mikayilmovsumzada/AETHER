"""Puts the brain of this computer in its place: the engine (llama.cpp) and Gemma 4.  GEMMA-QUR.bat, or  python -B app/brain_setup.py [--yes]

Every file comes from its maker's own page, at a fixed version, and is used only if its SHA-256 is the one written here.
A download that was cut goes on from where it stopped. What is already in ~/.aether/brain is never replaced or deleted.
No other package and no other part of AETHER is needed.
"""
import hashlib
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HOME = Path.home() / ".aether" / "brain"  # the same as in local.py
MODEL = "gemma-4-E4B-q4_0.gguf"
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b13751/"
GEMMA = ("https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf/resolve/4b4a2c1d584be7264f87aac328a1bc739ce81b6c/gemma-4-E4B_q4_0-it.gguf",
         5154941280, "676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee")
CUDA = [(LLAMA + "llama-b13751-bin-win-cuda-12.4-x64.zip", 394329441, "951dc88ab646d9ffd723afe531027d291a3e738dae0c7402ae6f0c99bfb25188"),
        (LLAMA + "cudart-llama-bin-win-cuda-12.4-x64.zip", 391443627, "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6")]
CPU = [(LLAMA + "llama-b13751-bin-win-cpu-x64.zip", 27796475, "504738c571cbdaed69e8ac227e0dc8f4b618741fb63989da823f6d7faffac9d5")]
DRIVER = 528  # the oldest NVIDIA driver on Windows that runs CUDA 12
RUNTIME = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
TRIES, PAUSE = 5, 3  # tries in a row that bring nothing, seconds between them
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Stop(Exception):
    """Said to the person as it is."""


def size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def card():
    """The NVIDIA card and its driver's main version, or nothing."""
    try:
        done = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=30, creationflags=HIDDEN)
        name, driver = done.stdout.strip().splitlines()[0].rsplit(",", 1)
        return name.strip(), int(driver.strip().split(".")[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url, full, sha, target, say=print):
    """Downloads to target.part and gives it its name only when it is whole and right."""
    if target.is_file() and target.stat().st_size == full and digest(target) == sha:
        return
    part, empty, shown = target.with_name(target.name + ".part"), 0, 0.0
    while (have := part.stat().st_size if part.is_file() else 0) != full:
        if have > full:
            part.unlink()
            continue
        try:
            ask = urllib.request.Request(url, headers={"User-Agent": "AETHER", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(ask, timeout=60) as page, open(part, "ab" if page.status == 206 else "wb") as out:
                if page.status != 206:
                    have = 0
                start, got = have, have
                while piece := page.read(1 << 20):
                    out.write(piece)
                    got += len(piece)
                    if time.monotonic() - shown > 1:
                        shown = time.monotonic()
                        say(f"\r  {got * 100 // full:3}%  {size(got)} / {size(full)}   ", end="", flush=True)
            empty = 0 if got > start else empty + 1
            why = "bağlantı kəsildi"
        except (urllib.error.URLError, OSError, ValueError) as e:  # a cut connection, a timeout, no internet
            if isinstance(e, OSError) and getattr(e, "errno", None) == 28:
                raise Stop("Diskdə yer bitdi. Yer açıb faylı yenidən işə salın, qaldığı yerdən davam edəcək.") from None
            now = part.stat().st_size if part.is_file() else 0
            empty, why = 0 if now > have else empty + 1, getattr(e, "reason", None) or e
        if empty >= TRIES:
            raise Stop(f"Endirmək alınmadı ({why}). İnterneti yoxlayıb faylı yenidən işə salın, qaldığı yerdən davam edəcək.")
        if empty:
            time.sleep(PAUSE)
    say("\r  100%  endi, yoxlanır...            ", flush=True)
    if digest(part) != sha:
        part.unlink()
        raise Stop("Enən fayl gözlənilən fayl deyil, ona görə silindi. Yenidən yoxlayın.")
    part.replace(target)


def works(engine):
    """Whether the engine starts here. Without Microsoft's C++ runtime it does not."""
    try:
        return subprocess.run([str(engine / "llama-server.exe"), "--version"], capture_output=True, timeout=120, creationflags=HIDDEN).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def place(home, archives, say=print):
    """The engine is put together beside its place, so a half one is never left there."""
    engine, new = home / "engine", home / "engine.new"
    if new.exists():
        shutil.rmtree(new)  # ours, from a run that was cut
    say("Mühərrik açılır...")
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            z.extractall(new)
    if not (new / "llama-server.exe").is_file():
        raise Stop("Arxivdə llama-server.exe tapılmadı.")
    if engine.exists():
        engine.rmdir()  # empty: checked in need()
    new.replace(engine)


def need(home, gpu):
    """What is missing here: the engine's archives and whether the model is."""
    engine, model = home / "engine", home / "models" / MODEL
    archives = []
    if not (engine / "llama-server.exe").is_file():
        if engine.exists() and (not engine.is_dir() or any(engine.iterdir())):
            raise Stop(f"{engine} boş deyil, amma içində llama-server.exe yoxdur. Onun adını dəyişib faylı yenidən işə salın.")
        archives = CUDA if gpu and gpu[1] >= DRIVER else CPU
    if model.exists() and model.stat().st_size != GEMMA[1]:
        raise Stop(f"{model} var, amma ölçüsü fərqlidir. Onun adını dəyişib faylı yenidən işə salın.")
    return archives, not model.exists()


def run(home=HOME, yes=False, say=print, ask=input):
    if platform.system() != "Windows" or platform.machine().upper() != "AMD64":
        raise Stop("Bu qurucu yalnız 64-bitlik (x64) Windows üçündür.")
    gpu = card()
    archives, model = need(home, gpu)
    say("AETHER: lokal beyin (Gemma 4)\n")
    if gpu and gpu[1] >= DRIVER:
        say(f"Videokart: {gpu[0]}")
    elif gpu:
        say(f"Videokart: {gpu[0]}, amma drayveri köhnədir ({gpu[1]}). Mühərrik prosessorda işləyəcək, cavablar yavaş olacaq.\n"
            "Sürətli olsun deyə əvvəl NVIDIA drayverini yeniləyib bu faylı yenidən işə salın.")
    else:
        say("NVIDIA videokartı tapılmadı. Mühərrik prosessorda işləyəcək, cavablar yavaş olacaq.")
    files = [*archives, *([GEMMA] if model else [])]
    if files:
        load = home / "dl"
        left = sum(n for _, n, _ in files)
        room = left + (2 * sum(n for _, n, _ in archives)) + 500_000_000  # the archives and what comes out of them
        base = next(p for p in (home, *home.parents) if p.exists())
        free = shutil.disk_usage(base).free + (sum(p.stat().st_size for p in load.glob("*") if p.is_file()) if load.is_dir() else 0)
        if free < room:
            raise Stop(f"Diskdə yer çatmır: {size(room)} lazımdır, {size(free)} var.")
        say(f"\nEndiriləcək: {size(left)}")
        if archives:
            say("  llama.cpp mühərriki, github.com/ggml-org (MIT)")
        if model:
            say("  Gemma 4 E4B modeli, huggingface.co/google (Apache-2.0)")
        say(f"Yeri: {home}\n")
        if not yes and ask("Başlamaq üçün Enter basın, imtina üçün pəncərəni bağlayın. ").strip():
            raise Stop("Heç nə endirilmədi.")
        load.mkdir(parents=True, exist_ok=True)
        got = []
        for url, full, sha in files:
            name = url.rsplit("/", 1)[1]
            say(f"{name} ({size(full)})")
            fetch(url, full, sha, load / name, say)
            got.append(load / name)
        if archives:
            place(home, got[:len(archives)], say)
            for archive in got[:len(archives)]:
                archive.unlink()
        if model:
            (home / "models").mkdir(exist_ok=True)
            got[-1].rename(home / "models" / MODEL)
        try:
            load.rmdir()
        except OSError:
            pass  # something else is there: not ours
    if not works(home / "engine"):
        raise Stop(f"Fayllar yerindədir, amma mühərrik açılmadı. Çox vaxt Microsoft Visual C++ Runtime çatmır.\nOnu Microsoft-dan endirib qurun, sonra bu faylı yenidən işə salın: {RUNTIME}")
    say("\nHazırdır. AETHER açıqdırsa, bağlayıb yenidən açın.\n"
        "Gemma özü seçilir. Seçilməsə: «Yaddaş» pəncərəsi, «Beyin» siyahısı, Gemma 4.")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    try:
        run(yes="--yes" in sys.argv[1:])
    except Stop as e:
        sys.exit(f"\n{e}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nDayandırıldı. Yenidən işə salanda qaldığı yerdən davam edəcək.")
    except OSError as e:
        sys.exit(f"\nAlınmadı: {e}")


if __name__ == "__main__":
    main()
