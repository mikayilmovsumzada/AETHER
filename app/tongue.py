"""Languages: the one IDENTITY speaks, and the foreign words inside it, each said the way its own people say it.

Tried on this computer (2026-12-30, Whisper as the judge): in an Azerbaijani sentence the voice reads `bug` as «buq», spelled `baq` it was heard as
«bax», and with the English phonemes `[B AH1 G]` it is right. For Russian, German, French and Spanish words phonemes do not exist: such a part is
made apart in its own language and joined in (mouth_worker.py). Arabic and Persian were not understandable, so they are not offered.

A foreign word travels to the page as `⟨bugları=[B AH1 G] ları⟩` or `⟨Guten Morgen=de⟩`: what is written, and how it is said (web/voice.js).
"""
import re

LANGS = {  # code: its name in Azerbaijani, in itself and in English, and what is said when it is chosen
    "az": ("Azərbaycan", "Azərbaycanca", "Azerbaijani", "Oldu, yenə Azərbaycan dilində danışıram."),
    "en": ("ingilis", "English", "English", "All right, I will speak English from now on."),
    "tr": ("türk", "Türkçe", "Turkish", "Tamam, artık Türkçe konuşuyorum."),
    "ru": ("rus", "Русский", "Russian", "Хорошо, теперь я говорю по-русски."),
    "de": ("alman", "Deutsch", "German", "Gut, ab jetzt spreche ich Deutsch."),
    "fr": ("fransız", "Français", "French", "D'accord, je parle français maintenant."),
    "es": ("ispan", "Español", "Spanish", "De acuerdo, ahora hablo español."),
}
INLINE = ("az", "en", "tr")  # the voice says these inside an Azerbaijani sentence without a seam

PHONES = set("AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split())
STRESSED = {p for p in PHONES if p[0] in "AEIOU"}


def phones(text):
    """`B AH1 G-ları` as `[B AH1 G] ları`, or nothing when these are not English phonemes."""
    body, _, end = text.strip().strip("[]").partition("-")
    sounds = body.split()
    if not sounds or not all(s in PHONES or s[:-1] in STRESSED and s[-1] in "012" for s in sounds) or not any(s[-1] in "012" for s in sounds):
        return ""
    if not re.fullmatch(r"[^\W\d_]{1,12}", end):
        end = ""
    # Heard on five words with six endings: «pushun», «pushı» must be joined, «push da», «push lar» apart, or the ending is lost.
    return f"[{' '.join(sounds)}]" + (end if end[:1].lower() in tuple("aeəıioöuü") else f" {end}").rstrip()


# ---------- which language the person wants ----------
NAMED = {"az": r"azerbaycan(?:ca| dilin\w*| dili)|azerice|azeri|azerbaijani|po-azerbaydzhanski|по-азербайджански", "en": r"ingilis(?:ce| dilin\w*| dili)|english|ingilizce|по-английски", "tr": r"turk(?:ce| dilin\w*| dili)|turkish|по-турецки",
         "ru": r"rus(?:ca| dilin\w*| dili)|russian|по-русски", "de": r"alman(?:ca| dilin\w*| dili)|german|deutsch|по-немецки", "fr": r"fransiz(?:ca| dilin\w*| dili)|french|francais|по-французски", "es": r"ispan(?:ca| dilin\w*| dili)|spanish|espanol|по-испански"}
SPEAK = r"(?:danis|danisin|danisaq|danisarsan|cavab ver|cavab verin|kec|kecin|kecek|davam et|davam edek|konus|konusalim)"
BEFORE = r"(?:(?:bundan sonra|indi|artiq|yene|gel|gelin|menimle|mene|bizimle|yaxsi|zehmet olmasa|sen|identity|hemise|yalniz|ancaq|please|now|lets|simdi|пожалуйста|теперь|давай) )*"
SPOKEN = r"(?:(?:speak|talk|answer|switch to|reply)(?: to me| with me)?(?: in)?|говори|отвечай|sprich|parle|habla)(?: en| auf| со мной)?"


def bare(text):
    said = text.lower().replace("i̇", "i").translate(str.maketrans("əışçğöüñ", "eiscgoun"))
    return " ".join(re.sub(r"[^\w\s-]", " ", said).split())


def wished(text):
    """The language of an order like «ingiliscə danış» or `speak Azerbaijani`, or nothing."""
    said = bare(text)
    for code, name in NAMED.items():
        if re.fullmatch(rf"{BEFORE}(?:{name}) {SPEAK}(?: zehmet olmasa)?|{BEFORE}{SPOKEN} (?:{name})(?: please| now| bitte| пожалуйста)?|(?:dili|dilini) (?:{name}) (?:et|ele|deyis)", said):
            return code
    return ""


def asked(text):
    """The language in which the person wants to hear some words: «sabahın xeyir almanca necə deyilir?»."""
    said = bare(text)
    found = [code for code, name in NAMED.items() if code != "az" and re.search(rf"\b(?:{name})\b", said)]
    return found[0] if len(found) == 1 else ""


def rule(lang):
    """What a brain is told about its language; nothing for Azerbaijani, its instructions are written for that."""
    if lang == "az":
        return ""
    name = LANGS[lang][2]
    return (f"\n\nDİL: istifadəçi {LANGS[lang][0]} dilini seçib. LANGUAGE: the person has chosen {name}. Everything you say to the person must be in natural, correct {name}, whatever language they write in and "
            f"although these instructions, the notes and the results are in Azerbaijani. This is stronger than every rule above that says Azerbaijani. Keep AETHER, IDENTITY and file names as they are.")


# ---------- foreign words in what it says ----------
SCRIPTS = (("ru", re.compile("[а-яё]", re.I)), ("de", re.compile("[ßä]", re.I)), ("es", re.compile("[ñ¿¡]", re.I)), ("fr", re.compile("[èêàùœôî]", re.I)))
# Words everybody knows, which no Azerbaijani word looks like: they are often said without quotes.
KNOWN = {w: code for code, all in {"de": "guten morgen abend nacht danke bitte schön tschüss ich liebe dich entschuldigung auf wiedersehen deutsch", "fr": "bonjour bonsoir merci beaucoup salut t'aime monsieur madame français voilà",
                                   "es": "hola gracias buenos días buenas noches tardes adiós amigo señor español"}.items() for w in all.split()}
OPEN, SHUT = "«“„", "»”"
WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


class Finder:
    """Marks the words of another language in a text that comes in whole words: by their letters, and in quotes when the person asked for that language."""

    def __init__(self, lang="az", text=""):
        self.lang, self.wants, self.quoted = lang, asked(text), False
        self.own = set(bare(text).split())  # the person's words are not the translation

    def of(self, word):
        found = next((code for code, letters in SCRIPTS if letters.search(word)), "")
        found = found or KNOWN.get(word.lower().replace("’", "'"), "")
        if not found and self.wants and self.quoted and not re.search("[əığş]" if self.wants != "tr" else "ə", word.lower()) and bare(word) not in self.own:
            found = self.wants
        return "" if found == self.lang else found

    def feed(self, text, mark):
        """`mark(word, code)` gives what stands for a foreign word."""
        out, at = [], 0
        for m in re.finditer(rf"[{OPEN}{SHUT}\"]|{WORD.pattern}|⟨[^⟨⟩]*⟩|\x01[^\x02]*\x02", text):
            piece = m[0]
            out.append(text[at:m.start()])
            at = m.end()
            if piece in OPEN or piece in SHUT:
                self.quoted = piece in OPEN
            elif piece == '"':
                self.quoted = not self.quoted
            elif piece[0] not in "⟨\x01" and (code := self.of(piece)):
                piece = mark(piece, code)
            out.append(piece)
        return "".join(out) + text[at:]


def parts(text, lang="az"):
    """What the page sends, cut where the language changes: [(text, language)]. Neighbours of one language are said in one breath."""
    out = []
    for piece in re.split(r"(⟨\w\w:[^⟨⟩]*⟩)", text):
        found = re.fullmatch(r"⟨(\w\w):([^⟨⟩]*)⟩", piece)
        code, words = (found[1], found[2]) if found and found[1] in LANGS else (lang, re.sub(r"⟨(?:\w\w:)?|⟩", "", piece))
        code = lang if code in INLINE and lang in INLINE else code
        words = re.sub(r"[«»“”„\"]", " ", words)  # the voice does not say quotes
        if out and (lead := re.match(r"\s*([.,!?…:;)]+)", words)):  # belongs to the word before it
            out[-1], words = (out[-1][0] + lead[1], out[-1][1]), words[lead.end():]
        words = re.sub(r"\s+", " ", re.sub(r"\s+(?=[.,!?…:;])", "", words))
        if not re.search(r"\w", words):
            continue
        if out and code == out[-1][1]:
            out[-1] = (f"{out[-1][0]} {words.strip()}", code)
        else:
            out.append((words.strip(), code))
    return out
