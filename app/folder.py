"""Which folder the person means by «media qovluğunu aç». The program finds it, not the model: a small model said the right
name and opened something else. Only the names of the map's own folders are looked at."""
import re
from difflib import SequenceMatcher

OPEN = {"ac", "acin", "acsana", "acarsan", "acarsiniz", "acaq", "goster", "gosterin", "gostersene"}
EXTRA = {"mene", "bize", "zehmet", "olmasa", "xahis", "edirem", "indi", "bir", "bidene", "ekranda", "xeritede", "de", "da", "ele", "o", "bu", "menim", "adli"}
NOT_NAMES = {"esas", "ana", "kok", "yeni", "basqa", "hemin", "son"}  # «əsas qovluğu aç» is the root window, «yeni qovluq» is made in the file panel
FOLDER = re.compile(r"(papka|qovlu[qg])\w*$")
ENDING = re.compile(r"(?:n[iu]n|[iu]n|n[iu]|[iu]|daki|deki)$")


def asked(said):
    """(the name, whether the word «qovluq» was there) of a folded message that only asks to open something, else None."""
    words = [w for w in re.split(r"[^\w/.-]+", said) if w.strip("-./")]
    folder = any(FOLDER.match(w) for w in words)
    verbs = [w for w in words if w in OPEN] or ([words[-1]] if folder and re.fullmatch(r"a\w", words[-1]) else [])  # «am» is «aç» with a slip of the finger
    rest = [re.sub(r"-(?:n?[iu])$", "", w) for w in words if w not in verbs and w not in EXTRA and not FOLDER.match(w)]
    return (" ".join(rest), folder) if verbs and 0 < len(rest) <= 4 and not NOT_NAMES.issuperset(rest) else None


def flat(name):
    return " ".join(re.findall(r"[^\W_]+", name))


def level(want, name):
    """How well the name fits, 0 is best, None not at all."""
    if want == name:
        return 0
    if set(want.split()) <= set(name.split()):
        return 1
    if len(want) >= 3 and want in name:
        return 2 if name.startswith(want) else 3
    return 4 if len(want) >= 5 and SequenceMatcher(None, want, name).ratio() >= 0.85 else None


def find(want, files, groups, fold, near=4):
    """Paths of the folders that fit best: one, several alike, or none. `files`: paths of the map; `groups`: {folder: its shown name}."""
    paths = {"/".join(parts[:n]) for parts in (p.split("/") for p in files) for n in range(1, len(parts))}
    want = want.strip("/")
    whole = [p for p in paths if fold(p) == want]
    if whole:
        return whole
    names = {p: {flat(fold(p.rsplit("/", 1)[-1])), flat(fold(groups.get(p) or p.rsplit("/", 1)[-1]))} for p in paths}
    for word in dict.fromkeys((flat(want), flat(ENDING.sub("", want)))):
        fits = {p: min(got) for p in paths if word and (got := [n for name in names[p] if (n := level(word, name)) is not None and n <= near])}
        if fits:
            best = min((n, p.count("/")) for p, n in fits.items())  # the one nearest to the top
            return sorted(p for p, n in fits.items() if (n, p.count("/")) == best)
    return []
