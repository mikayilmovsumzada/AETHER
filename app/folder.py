"""Which folder or file the person means by its name: «media qovluğunu aç», «sagol faylı var?». The program finds it, not the model: a small
model greeted back at «salam qovluğunu aç», said «bəli, var» without looking and «açıldı» for what did not open. Messages come here folded
(chat.fold). Only the names of the map are looked at.

The sentence is read by its order: the name stands before the word «qovluq» or «fayl», what is wanted stands after it. When anything after it is
not a plain request (delete, read, explain), or the words before it describe and do not name, the model thinks about it.
"""
import re
from difflib import SequenceMatcher

OPEN = {"ac", "acin", "acsana", "acaq", "aca", "acarsan", "acarsiniz", "acmaq", "acmani", "goster", "gosterin", "gostersene", "gostere", "gosterersen", "gormek", "gorum", "gorek", "bax", "baxaq", "baxim",
        "kec", "kecin", "kecek", "gir", "girek", "daxil", "getir", "cixar", "open", "show"}
FIND = {"tap", "tapin", "tapsana", "tapa", "taparsan", "tapmaq", "axtar", "axtarin", "axtarsana", "axtara", "yoxla", "find"}
THERE = {"var", "varmi", "vardir", "vardirmi", "movcuddur", "movcuddurmu", "movcud", "hani", "hardadir", "haradadir", "hardadi", "haradadi", "harda", "harada", "yerlesir", "yoxdur", "yoxdu", "yoxdurmu", "yox", "exists"}
# May stand around a request and change nothing in it.
SOFT = {"mene", "bize", "zehmet", "olmasa", "xahis", "edirem", "indi", "tez", "bir", "bidene", "ekranda", "ekrana", "xeritede", "de", "da", "ol", "bilersen", "bilersiniz", "bilirsen", "bilermisen", "isteyirem", "isterdim",
        "lazimdir", "lazimdi", "varsa", "idi", "ve", "gorum", "me", "please", "the", "a", "is", "there", "called", "named"}
HERE = {"mende", "bizde", "sizde", "sende", "burada", "burda", "orada", "orda", "komputerde", "komputerimde", "aetherde", "xeritede"}
HELLO = {"salam", "hey", "alo", "identity", "he", "hee", "beli", "yaxsi", "ok", "oldu"}
CALLED = {"adli", "adinda", "adi", "deye", "adlanan"}
NOT_NAMES = {"esas", "ana", "kok", "yeni", "basqa", "hemin", "son", "bu", "o", "ele", "bele", "menim", "sizin", "bizim", "her", "butun", "hec", "hansisa", "boyuk", "kicik", "kohne", "gizli"}
ASKS = {"ne", "niye", "nece", "hansi", "kim", "haqqinda", "haqda", "barede", "aid", "olan", "ucun", "ile", "ve", "en"}  # more than a name
KINDS = {"video", "sekil", "ses", "musiqi", "metn", "pdf", "word", "excel", "kod"}  # «video faylı var?» asks for a kind and not for a name
FOLDER = re.compile(r"(?:papka|qovlu[qg]|folder)\w*$")
FILE = re.compile(r"(?:fayi?l|file)\w*$")
MANY = re.compile(r"\w+(?:lar|ler)")
INSIDE = re.compile(r"\w+(?:d[ae]|d[ae]n|d[ae]k[iu]|d[ae]kiler|[iu]nd[ae]k[iu])$")
DOTTED = re.compile(r"[\w-][\w.-]*\.(?!com$|az$|org$|net$)[a-z][a-z0-9]{0,4}$")
ENDING = re.compile(r"(?:n[iu]n|[iu]n|n[iu]|[iu]|daki|deki)$")
TURN = {"kec", "kecin", "kecek", "deyis", "deyisin", "deyisdir", "et", "edin", "ele", "sec", "qoy", "olsun", "gotur"}
MASTER = re.compile(r"\besas (?:qovlu[qg]|papka)\w*")


def tokens(said):
    return [w.strip("-").rstrip(".") for w in re.split(r"[^\w/.-]+", said) if w.strip("-./")]


def sort(word):
    """What this word calls for: "folder", "file" or nothing. A slip of the finger is forgiven."""
    if FOLDER.match(word):
        return "folder"
    if FILE.match(word) and len(word) < 12:
        return "file"
    alike = lambda known: any(SequenceMatcher(None, word, k).ratio() >= 0.83 for k in known)
    return "folder" if len(word) > 4 and word[0] == "q" and alike(("qovluq", "qovlugu", "qovlugunu", "qovluguna")) else ""


def bare(word):
    return re.sub(r"-(?:n?[iu]n?|y?[ea])$", "", word)


def named(said):
    """("folder" or "file", name, whether it is only asked if there is one), or None when it is no plain wish for something by its name."""
    words = tokens(said)
    marks = [(n, s) for n, w in enumerate(words) if (s := sort(w))]
    aims = [(n, s) for n, s in marks if not INSIDE.match(words[n])]
    dotted = [n for n, w in enumerate(words) if DOTTED.match(bare(w))]
    if aims:
        at, kind = aims[-1]
        before, after = words[:at], words[at + 1:]
        if MANY.match(words[at]) or re.search(r"[iu]n$", words[at]) or len(aims) > 1:
            return None
    elif len(dotted) == 1 and not marks:  # «plan.md aç»
        at, kind = dotted[0], "file"
        before, after = words[:at + 1], words[at + 1:]
    else:
        return None
    wishes = OPEN | FIND | THERE
    colon = re.search(r":\s*([^:]+)$", said)
    if colon and not (set(before) - NOT_NAMES) and set(tokens(said[:colon.start()])[at + 1:]) <= wishes | SOFT:  # «belə fayl var: plan»
        before, after = tokens(colon[1]), tokens(said[:colon.start()])[at + 1:]
    if not set(after) <= wishes | SOFT and not (len(after) == 1 and kind == "folder" and re.fullmatch(r"a\w", after[0])):  # «am» for «aç»
        return None
    for n, s in marks:  # «bu qovluqda plan faylı var?»: here; «media qovluğunda plan faylı» is for the model
        if n < len(before) and INSIDE.match(words[n]):
            if set(before[:n]) - NOT_NAMES - HERE:
                return None
            before = before[n + 1:]
            break
    sure = False
    while before and (before[-1] in CALLED or before[-1] == "bir" and len(before) > 1):
        sure, before = sure or before[-1] in CALLED, before[:-1]
    first = [w for w in before if w in OPEN | FIND and w != before[-1]]
    while len(before) > 1 and before[0] in HELLO | SOFT | HERE | OPEN | FIND | {"bu", "bele"}:
        before = before[1:]
    if not 0 < len(before) <= 4 or NOT_NAMES.issuperset(before) or not sure and ASKS.intersection(before):
        return None
    if len(before) == 1 and not sure and before[0] in HERE | {"mene", "bize", "bir"}:
        return None
    did = set(after) | set(first)
    asks = bool(did & THERE) and not did & (OPEN | FIND)
    if asks and kind == "file" and not sure and KINDS.intersection(before):
        return None
    return kind, " ".join([*before[:-1], bare(before[-1])]), asks


def wants_look(said):
    """A question about the person's files that nobody can answer without looking: the small model otherwise says «bəli, var»."""
    words = tokens(said)
    about = any(sort(w) or DOTTED.match(w) or re.match(r"(sened|karusel|muqavile)", w) for w in words)
    asks = any(w in THERE - {"yox"} or re.match(r"(nece|hansi|necedir|varmi)", w) for w in words)
    return about and asks and not re.search(r"\b(ferq|yaradil|yaratm|mumkun|nedir|ne demek)", said)


def asked(said):
    """The name in «X aç» without the word «qovluq» or «fayl», else None."""
    words = tokens(said)
    rest = [bare(w) for w in words if w not in OPEN and w not in SOFT]
    return " ".join(rest) if words[-1:] and any(w in OPEN for w in words) and 0 < len(rest) <= 3 and not any(map(sort, words)) else None


def master(said):
    """A message about the master folder: "?" when it is asked which one it is, a name when it has to become that one, else None."""
    words = tokens(said)
    if len(words) > 10 or not (about := MASTER.search(said)) and not (len(words) <= 5 and {"kec", "kecin"} & set(words) and any(FOLDER.match(w) for w in words)):
        return None
    turns = [w for w in words if w in TURN or w in OPEN]
    if about and not turns and re.search(r"\besas (?:qovlu[qg]|papka)(?:un|umuz)?\b.*\b(hansi\w*|nedi\w*|haradi\w*|hardadi\w*)\b|\bhansi\w* .*\besas (?:qovlu[qg]|papka)(?:dur|dir)?\b", said):
        return "?"
    rest = [bare(w) for w in words if w not in turns and w not in SOFT and w not in ("esas", "kimi", "olaraq", "bu", "menim") and not FOLDER.match(w)]
    return " ".join(rest) if turns and 0 < len(rest) <= 3 else None


def chosen(said, offered):
    """Which of the places just named the person means: «ikincisini aç», «2», «onu aç», «public olanı», or None."""
    words = [w for w in tokens(said) if w not in SOFT - {"bir"} and w not in OPEN | HELLO | {"onu", "bunu", "olani", "olan", "o", "bu", "ele"} and not sort(w)]
    if not words:
        return offered[0] if len(offered) == 1 and (OPEN | {"he", "hee", "beli"}).intersection(tokens(said)) else None
    if len(words) > 3:
        return None
    if len(words) == 1:
        counts = ("birinci", "ikinci", "ucuncu", "dorduncu", "besinci")
        at = next((n for n, c in enumerate(counts) if words[0].startswith(c)), int(words[0]) - 1 if re.fullmatch(r"[1-5]", words[0]) else len(offered) - 1 if words[0].startswith(("sonuncu", "axirinci")) else -1)
        if at >= 0:
            return offered[at] if at < min(len(offered), 5) else None
    return None


def flat(name):
    return " ".join(re.findall(r"[^\W_]+", name))


def level(want, name):
    """How well the name fits, 0 is best, None not at all."""
    if want == name:
        return 0
    if set(want.split()) <= set(name.split()):
        return 1
    if len(want) >= 3 and name.startswith(want):
        return 2
    if len(want) >= 4 and want in name:
        return 3
    return 4 if len(want) >= 5 and any(SequenceMatcher(None, want, one).ratio() >= 0.85 for one in (name, *name.split())) else None


def forms(want):
    """The name as it was said, then without an ending («sənədlərin»)."""
    short = ENDING.sub("", want)
    return dict.fromkeys((flat(want), flat(short) if len(short) > 3 else flat(want)))


def about(want, text):
    """Whether every word is really there: «ol» inside «olan» is not."""
    there = re.findall(r"[^\W_]+", text)
    return all(any(t == w or len(w) > 3 and t.startswith(w[:max(4, len(w) - 3)]) for t in there) for w in flat(want).split())


def files(want, paths, fold):
    """Files whose own name fits best, with or without its ending."""
    want = want.strip("/")
    if whole := [p for p in paths if fold(p) == want]:
        return whole
    names = {p: (flat(fold(base := p.rsplit("/", 1)[-1])), flat(fold(base.rpartition(".")[0] or base))) for p in paths}
    for word in forms(want.rsplit("/", 1)[-1]):
        fits = {p: min(got) for p, both in names.items() if word and (got := [n for name in both if (n := level(word, name)) is not None])}
        if fits:
            return [p for p in paths if fits.get(p) == min(fits.values())]
    return []


def find(want, files, groups, fold, near=4):
    """Paths of the folders that fit best: one, several alike, or none. `files`: paths of the map; `groups`: {folder: its shown name}."""
    paths = {"/".join(parts[:n]) for parts in (p.split("/") for p in files) for n in range(1, len(parts))}
    want = want.strip("/")
    whole = [p for p in paths if fold(p) == want]
    if whole:
        return whole
    names = {p: {flat(fold(p.rsplit("/", 1)[-1])), flat(fold(groups.get(p) or p.rsplit("/", 1)[-1]))} for p in paths}
    for word in forms(want):
        fits = {p: min(got) for p in paths if word and (got := [n for name in names[p] if (n := level(word, name)) is not None and n <= near])}
        if fits:
            best = min((n, p.count("/")) for p, n in fits.items())  # the one nearest to the top
            return sorted(p for p, n in fits.items() if (n, p.count("/")) == best)
    return []
