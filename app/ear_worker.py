"""The process behind ear.py: sound comes in through stdin, one line of JSON goes out for each piece.

data/ear/model is Whisper taught Azerbaijani (hasan0v/whisper-turbo-az-ct2, Apache-2.0), data/ear/cuda NVIDIA's library that lets
it run on the graphics card. Without the card it runs on the processor, without the model the general small one does the work.
"""
import json
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[1] / "data" / "ear"
# How a conversation begins in each language, so that names are written as they are.
BEGINS = {"az": "Söhbət Azərbaycan dilindədir.", "en": "The conversation is in English.", "tr": "Konuşma Türkçe.", "ru": "Разговор на русском языке.", "de": "Das Gespräch ist auf Deutsch.", "fr": "La conversation est en français.", "es": "La conversación es en español."}


def choices(home, lang="az"):
    """What to try, best first: model, device, number format."""
    if lang != "az":  # the taught one hears Azerbaijani in everything
        yield "medium", "cuda", "int8_float16"
        yield "small", "cuda", "int8_float16"
        yield "small", "cpu", "int8"
        return
    own = str(home / "model")
    if (home / "model" / "model.bin").is_file():
        yield own, "cuda", "int8_float16"
        yield own, "cpu", "int8"
    yield "small", "cpu", "int8"


def load(home=HOME, lang="az"):
    import ctypes
    import numpy as np
    from faster_whisper import WhisperModel
    for name in ("cublasLt64_12.dll", "cublas64_12.dll"):  # loaded by full path, so that no other folder can offer its own
        if (home / "cuda" / name).is_file():
            try:
                ctypes.WinDLL(str(home / "cuda" / name))
            except OSError:
                pass
    for name, device, kind in choices(home, lang):
        try:
            model = WhisperModel(name, device=device, compute_type=kind, cpu_threads=min(8, os.cpu_count() or 4), local_files_only=True)
            # The card's library is only asked for at the first sound, so a missing one shows here and not to the person.
            list(model.transcribe(np.zeros(16000, np.float32), language=lang, beam_size=1, without_timestamps=True)[0])
            return model, f"{Path(name).name} {device}"
        except Exception:
            continue
    return None, ""


def main():
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # nothing a library prints may get between the answers
    try:
        import numpy as np
        model, name = load()
    except Exception:
        model, name = None, ""
    now = "az"
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return
        head = json.loads(line)
        raw = sys.stdin.buffer.read(head["size"])
        lang = head.get("lang") if head.get("lang") in BEGINS else "az"
        if (lang == "az") != (now == "az"):  # the other languages share one model
            model = None  # its place on the card is free before the next one comes
            try:
                model, name = load(lang=lang)
            except Exception:
                model, name = None, ""
        now = lang
        if model is None:
            answer = {"error": "missing"}
        else:
            try:
                sound = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
                sound = sound * min(20.0, 0.8 / max(1e-4, float(np.quantile(np.abs(sound), 0.999))))  # a quiet microphone is made louder
                sound = np.clip(sound, -1, 1)
                parts, _ = model.transcribe(sound, language=lang, beam_size=5 if name.endswith("cuda") else 2, vad_filter=True, condition_on_previous_text=False,
                                            initial_prompt=f"{BEGINS[lang]} {head['names']}.")
                # Whisper makes words up out of noise; it is unsure of them.
                answer = {"text": " ".join(p.text.strip() for p in parts if not (p.no_speech_prob > 0.6 and p.avg_logprob < -0.7) and p.avg_logprob > -1.3).strip()}
            except Exception:
                answer = {"error": "failed"}
        out.write(json.dumps(answer) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
