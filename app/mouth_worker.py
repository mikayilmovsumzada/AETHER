"""The process behind mouth.py, run by the voice's own Python: one line of JSON comes in, a line and a WAV file go out.

`python mouth_worker.py <home>` serves. `python mouth_worker.py <home> make "Etherion 1.1" "male, low pitch" 13` makes a new voice, with `ru` at the end the way it speaks Russian.
"""
import io
import json
import os
import sys
import wave
from pathlib import Path

# Everything is on the disk already: nothing is asked from the internet, no extra code is fetched.
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_HUB_KERNELS="0", HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1")

RATE = 24000
STEPS = 16  # 32 sounds the same and takes twice as long
METAL = 0.6  # how strong the light metallic effect is, 0 to 1 (0.45 was too little for the user, 0.8 blurs words)
LOUD = 0.11  # the same loudness for every sentence
SAMPLE = "Salam, mən sizin köməkçinizəm. Bu gün fayllarınıza baxdım, hər şey qaydasındadır. İstəsəniz, birlikdə davam edək."

SAMPLES = {  # the same words in the other languages: a voice speaks like the sample it was given, so each language has its own
    "en": ("Hello, I am your assistant. I looked through your files today, and everything is in order. If you like, we can go on together.", "Hello, I am your assistant. I looked through your files today, and everything is in order. If you like, we can go on together."),
    "tr": ("Merhaba, ben sizin asistanınızım. Bugün dosyalarınıza baktım, her şey yolunda. İsterseniz birlikte devam edelim.", "Merhaba, ben sizin asistanınızım. Bugün dosyalarınıza baktım, her şey yolunda. İsterseniz birlikte devam edelim."),
    "ru": ("Здравствуйте, я ваш помощник. Сегодня я просмотрел ваши файлы, всё в порядке. Если хотите, давайте продолжим вместе.", "Здравствуйте, я ваша помощница. Сегодня я просмотрела ваши файлы, всё в порядке. Если хотите, давайте продолжим вместе."),
    "de": ("Hallo, ich bin Ihr Assistent. Ich habe mir heute Ihre Dateien angesehen, alles ist in Ordnung. Wenn Sie möchten, machen wir zusammen weiter.", "Hallo, ich bin Ihre Assistentin. Ich habe mir heute Ihre Dateien angesehen, alles ist in Ordnung. Wenn Sie möchten, machen wir zusammen weiter."),
    "fr": ("Bonjour, je suis votre assistant. J'ai regardé vos fichiers aujourd'hui, tout est en ordre. Si vous voulez, continuons ensemble.", "Bonjour, je suis votre assistante. J'ai regardé vos fichiers aujourd'hui, tout est en ordre. Si vous voulez, continuons ensemble."),
    "es": ("Hola, soy su asistente. Hoy he revisado sus archivos y todo está en orden. Si quiere, seguimos juntos.", "Hola, soy su asistente. Hoy he revisado sus archivos y todo está en orden. Si quiere, seguimos juntos."),
}


def metal(y, k=METAL):
    """A lower double under the voice, a short metal tube, a slow tremble and a small steel room."""
    import librosa
    import numpy as np
    from scipy.signal import butter, fftconvolve, lfilter, sosfilt
    n = len(y)
    low = librosa.effects.pitch_shift(y, sr=RATE, n_steps=-5, n_fft=1024)[:n]
    x = y + 0.55 * k * np.pad(low, (0, n - len(low)))

    def tube(ms, g):
        back = np.zeros(int(RATE * ms / 1000) + 1)
        back[0], back[-1] = 1, -g
        return lfilter([1], back, x) * (1 - g)

    x = (1 - 0.55 * k) * x + 1.1 * k * (0.5 * tube(3.7, 0.62) + 0.5 * tube(5.9, 0.55))
    x = (1 - 0.35 * k) * x + 0.5 * k * x * np.sin(2 * np.pi * 52 * np.arange(n) / RATE)
    m = int(RATE * 0.16)
    room = sosfilt(butter(2, [900, 6500], "band", fs=RATE, output="sos"), np.random.default_rng(7).standard_normal(m) * np.exp(-np.arange(m) / (RATE * 0.035)))
    return x + 0.28 * k * fftconvolve(x, room / np.sqrt((room ** 2).sum()))[:n]


def level(x):
    """Brings the spoken part to one loudness and rounds the peaks off."""
    import numpy as np
    x = np.nan_to_num(np.asarray(x, np.float64))
    loud = np.abs(x) > 0.1 * max(1e-6, np.abs(x).max())
    x = x * LOUD / max(1e-6, float(np.sqrt(np.mean(x[loud] ** 2))) if loud.any() else 1)
    return np.tanh(x * 1.2) / 1.2


def wav(x):
    import numpy as np
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


def finish(raw, effect):
    """A sound made elsewhere (app/feeling.py) gets the effect and the loudness of our own ones."""
    import numpy as np
    sound = np.frombuffer(raw[:len(raw) // 2 * 2], "<i2") / 32768
    return wav(level(metal(sound) if effect else sound))


def joined(sounds):
    """Parts of one sentence without the silence around them, equally loud, a short breath between them."""
    import numpy as np
    out = []
    for y in sounds:
        y = np.nan_to_num(np.asarray(y, np.float64))
        top = max(1e-6, float(np.abs(y).max()))
        on = np.flatnonzero(np.abs(y) > 0.03 * top)
        y = y[max(0, on[0] - RATE // 30):on[-1] + RATE // 20] if len(on) else y
        y = y * LOUD / max(1e-6, float(np.sqrt(np.mean(y[np.abs(y) > 0.1 * top] ** 2))) if len(on) else 1)
        edge = np.minimum(1, np.minimum(np.arange(len(y)), np.arange(len(y))[::-1]) / (RATE * 0.008))  # no click at the seam
        out += [y * edge, np.zeros(RATE // 25)]
    return np.concatenate(out[:-1])


class Voice:
    def __init__(self, home):
        import torch
        from omnivoice import OmniVoice
        if not torch.cuda.is_available():
            raise RuntimeError("no graphics card")  # the processor would need longer than the sentence lasts
        self.torch, self.home, self.known = torch, Path(home), {}
        self.model = OmniVoice.from_pretrained(str(self.home / "model"), device_map="cuda:0", dtype=torch.float16)

    def prompt(self, name, lang="az"):
        """The sample the voice follows. With the Azerbaijani one it had an Azerbaijani accent in every language (voices/<language>/ holds the others)."""
        from omnivoice.models.omnivoice import VoiceClonePrompt
        path = self.home / "voices" / lang / f"{name}.pt"
        path = path if path.exists() else self.home / "voices" / f"{name}.pt"
        key = name, lang, path.stat().st_mtime_ns
        if key not in self.known:
            self.known = {**self.known, key: VoiceClonePrompt.load(str(path))}
        return self.known[key]

    def say(self, text, name, effect, lang="az"):
        self.torch.manual_seed(7)  # the same sentence always sounds the same
        sound = self.model.generate(text=text, voice_clone_prompt=self.prompt(name, lang), language=lang, num_step=STEPS)[0]
        return wav(level(metal(sound) if effect else sound))

    def mixed(self, parts, name, effect):
        """A sentence with words of other languages: every part is made in its own language, then they are joined."""
        self.torch.manual_seed(7)
        texts = [t if k == len(parts) - 1 or t[-1] in ",;:" else t.rstrip(".") + "," for k, (t, _) in enumerate(parts)]  # it goes on: the voice must not fall as at an end
        sound = joined(self.model.generate(text=texts, voice_clone_prompt=[self.prompt(name, lang) for _, lang in parts], language=[lang for _, lang in parts], num_step=STEPS))
        return wav(level(metal(sound) if effect else sound))

    def make(self, name, about, seed, lang="az"):
        import soundfile
        self.torch.manual_seed(seed)
        path = self.home / "voices" / ("" if lang == "az" else lang) / f"{name}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        said = SAMPLE if lang == "az" else SAMPLES[lang]["female" in about]
        soundfile.write(path, self.model.generate(text=said, instruct=about, language=lang, num_step=32)[0], RATE)
        self.model.create_voice_clone_prompt(ref_audio=str(path), ref_text=said).save(str(path.with_suffix(".pt")))


def main():
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # nothing a library prints may get between the answers
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(out.fileno(), os.O_BINARY)
    try:
        voice = Voice(sys.argv[1])
        for path in sorted((Path(sys.argv[1]) / "voices").glob("*.pt"))[:1]:
            voice.say("Salam.", path.stem, True)  # the first sentence is slow, so it is this one
    except Exception:
        voice = None
    for line in sys.stdin.buffer:
        try:
            order, sound, answer = json.loads(line), b"", {"error": "missing"}
            if "pcm" in order:
                sound = finish(sys.stdin.buffer.read(order["pcm"]), order["metal"])
                answer = {"size": len(sound)}
            elif voice and "parts" in order:
                sound = voice.mixed(order["parts"], order["voice"], order["metal"])
                answer = {"size": len(sound)}
            elif voice:
                sound = voice.say(order["text"], order["voice"], order["metal"], order.get("lang", "az"))
                answer = {"size": len(sound)}
        except Exception:
            sound, answer = b"", {"error": "failed"}
        out.write(json.dumps(answer).encode() + b"\n" + sound)
        out.flush()


if __name__ == "__main__":
    if sys.argv[2:3] == ["make"]:
        Voice(sys.argv[1]).make(sys.argv[3], sys.argv[4], int(sys.argv[5]), *sys.argv[6:7])
    else:
        main()
