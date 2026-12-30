"""Numbers as Azerbaijani words. The local voice reads letters well and digits badly, so it is given `on dörd otuz` for `14:30`."""
import re

ONES = "sıfır bir iki üç dörd beş altı yeddi səkkiz doqquz".split()
TENS = "- on iyirmi otuz qırx əlli altmış yetmiş səksən doxsan".split()
BIG = ("", "min", "milyon", "milyard", "trilyon")
MONTHS = "yanvar fevral mart aprel may iyun iyul avqust sentyabr oktyabr noyabr dekabr".split()
UNITS = {"kb": "kilobayt", "mb": "meqabayt", "gb": "giqabayt", "tb": "terabayt", "km": "kilometr", "m": "metr", "sm": "santimetr", "mm": "millimetr",
         "kq": "kiloqram", "kg": "kiloqram", "°c": "dərəcə", "°": "dərəcə", "ms": "millisaniyə", "san": "saniyə", "dəq": "dəqiqə",
         "₼": "manat", "azn": "manat", "$": "dollar", "usd": "dollar", "€": "avro", "eur": "avro", "₺": "lirə"}
ROMAN = {"I": 1, "V": 5, "X": 10}
LETTER = "A-Za-zÇçƏəĞğİıÖöŞşÜü"
END = r"(?:[-'’]([a-zçəğıöşü]+))?"  # the suffix written after a number: 14:30-da, 25%-i
NUMBER = re.compile(rf"(?P<head>[$€₼])?(?P<n>\d+)(?:(?P<sep>[.,])(?P<rest>\d+(?:\.\d+)*))?(?:\s?(?P<unit>%|₼|\$|€|₺|°[Cc]?|(?:KB|MB|GB|TB|km|sm|mm|kq|kg|ms|san|dəq|AZN|USD|EUR|m)(?![{LETTER}])))?{END}")


def under_thousand(n):
    words = [] if n < 100 else ([ONES[n // 100]] if n >= 200 else []) + ["yüz"]
    return words + ([TENS[n % 100 // 10]] if n % 100 > 9 else []) + ([ONES[n % 10]] if n % 10 else [])


def cardinal(digits):
    """`2026` as words. A long row of digits, or one that starts with 0, is a code and is read digit by digit."""
    if len(digits) > 1 and digits[0] == "0" or len(digits) > 15:
        return " ".join(ONES[int(d)] for d in digits)
    n, words, place = int(digits), [], 0
    if not n:
        return ONES[0]
    while n:
        n, part = divmod(n, 1000)
        if part:
            words = ([] if part == 1 and place == 1 else under_thousand(part)) + ([BIG[place]] if place else []) + words
        place += 1
    return " ".join(words)


def ordinal(words):
    last = [c for c in words if c in "aıoueəiöü"][-1]
    v = {"a": "ı", "ı": "ı", "o": "u", "u": "u", "e": "i", "ə": "i", "i": "i", "ö": "ü", "ü": "ü"}[last]
    return words + ("" if words[-1] in "aıoueəiöü" else v) + f"nc{v}"


def fitted(end, words):
    """`AZN-ə` is written for the letters; after `manat` it becomes `a`."""
    v = [c for c in words if c in "aıoueəiöü"][-1]
    wide, narrow = "a" if v in "aıou" else "ə", {"a": "ı", "ı": "ı", "o": "u", "u": "u", "ö": "ü", "ü": "ü"}.get(v, "i")
    return re.sub("[aə]", wide, re.sub("[ıiuü]", narrow, end))


def ended(words, end):
    """Puts the written suffix on: `-cı`, `-ci` make it an ordinal, any other one is simply joined."""
    if not end:
        return words
    found = re.fullmatch(r"(?:[ıiuü]?n)?c[ıiuü]([a-zçəğıöşü]*)", end)
    return ordinal(words) + found[1] if found else words + end


def one(m):
    said, rest = cardinal(m["n"]), m["rest"]
    if m["sep"] == "," and rest and "." not in rest and len(rest) < 4:
        said += f" tam {('onda', 'yüzdə', 'mində')[len(rest) - 1]} {cardinal(rest.lstrip('0') or '0')}"
    elif rest:
        said += "".join(" nöqtə " + cardinal(part) for part in re.split("[.,]", rest))
    unit, end = m["unit"] or m["head"], m[m.re.groups]
    if unit:
        said += " " + ("faiz" if unit == "%" else UNITS[unit.lower()])
        end = end and fitted(end, said)
    return ended(said, end)


def clock(m):
    parts = [p for p in m.group(1, 2, 3) if p]
    return ended(" ".join([cardinal(str(int(parts[0]))), *(cardinal(p) if p != "00" or len(parts) > 2 else "sıfır sıfır" for p in parts[1:])]), m[4])


def date(m):
    day, month = int(m[1]), int(m[2])
    return ended(f"{cardinal(str(day))} {MONTHS[month - 1]} {cardinal(m[3])}", m[4]) if 0 < day < 32 and 0 < month < 13 else m[0]


def roman(m):
    values = [ROMAN[c] for c in m[1]]
    return ordinal(cardinal(str(sum(-v if v < max(values[i:]) else v for i, v in enumerate(values)))))


def spoken(text):
    if not re.search(r"[\d%&+=№]|\b[IVX]+ ", text):
        return text
    text = re.sub(r"\b([IVX]+)(?= (?:əsr|fəsil|bölmə|hissə|sinif|kurs|Pyotr))", roman, text)
    text = re.sub(r"(?<!\d)(\d{1,3}(?:[ \u00a0\u202f]\d{3})+)(?!\d)", lambda m: re.sub(r"\D", "", m[1]), text)  # 1 000 000
    text = re.sub(rf"(?<![\d.])(\d\d?)\.(\d\d?)\.(\d{{4}})(?!\d){END}", date, text)
    text = re.sub(rf"(?<![\d:])([01]?\d|2[0-4]):([0-5]\d)(?::([0-5]\d))?(?![\d:]){END}", clock, text)
    text = re.sub(r"%\s?(\d+(?:[.,]\d+)?)", r"\1%", text)
    text = re.sub(r"(?<=\d)\s?[–—-]\s?(?=\d)", " ", text)  # 10-15: on on beş
    text = re.sub(r"(^|[\s(])[-−](?=\d)", r"\1mənfi ", text)
    text = re.sub(rf"(?<=[{LETTER}])-?(?=\d)", " ", text)  # M6, GPT-5
    text = NUMBER.sub(one, re.sub(rf"(?<=\d)(?=[{LETTER}])", " ", text))
    for mark, word in (("%", "faiz"), ("&", "və"), ("+", "üstəgəl"), ("=", "bərabərdir"), ("№", "nömrə")):
        text = re.sub(rf"\s*{re.escape(mark)}\s*", f" {word} ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


# ---------- Turkish: the voice said «kütsüm» for 30 ----------
TR_ONES = "sıfır bir iki üç dört beş altı yedi sekiz dokuz".split()
TR_TENS = " on yirmi otuz kırk elli altmış yetmiş seksen doksan".split(" ")
TR_ORDER = {"bir": "birinci", "iki": "ikinci", "üç": "üçüncü", "dört": "dördüncü", "beş": "beşinci", "altı": "altıncı", "yedi": "yedinci", "sekiz": "sekizinci", "dokuz": "dokuzuncu", "on": "onuncu", "yirmi": "yirminci", "otuz": "otuzuncu", "kırk": "kırkıncı",
            "elli": "ellinci", "altmış": "altmışıncı", "yetmiş": "yetmişinci", "seksen": "sekseninci", "doksan": "doksanıncı", "yüz": "yüzüncü", "bin": "bininci", "sıfır": "sıfırıncı"}
TR_MONTHS = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()


def tr_number(digits):
    n = int(digits)
    if len(digits) > 12 or len(digits) > 1 and digits[0] == "0":
        return " ".join(TR_ONES[int(d)] for d in digits)
    out = []
    for size, name in ((10**9, "milyar"), (10**6, "milyon"), (1000, "bin"), (1, "")):
        k, n = divmod(n, size)
        if k:
            hundred, rest = divmod(k, 100)
            words = ([TR_ONES[hundred]] if hundred > 1 else []) + (["yüz"] if hundred else []) + ([TR_TENS[rest // 10]] if rest > 9 else []) + ([TR_ONES[rest % 10]] if rest % 10 else [])
            out += ([] if name == "bin" and k == 1 else words) + [name]
    return " ".join(w for w in out if w) or TR_ONES[0]


def turkish(text):
    text = re.sub(r"(?<=[0-9])\.(?=[0-9]{3}(?![0-9]))", "", text) if not re.search(r"[0-9]\.[0-9]{1,2}\.[0-9]", text) else text
    text = re.sub(r"\b([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{4})\b", lambda m: f"{m[1]} {TR_MONTHS[int(m[2]) - 1]} {m[3]}" if 0 < int(m[2]) < 13 else m[0], text)
    text = re.sub(r"%\s?(?=[0-9])", "yüzde ", text)
    text = re.sub(r"([0-9]+)\s?%", r"yüzde \1", text)
    text = re.sub(r"\b([0-9]{1,2}):([0-9]{2})\b", lambda m: tr_number(str(int(m[1]))) + ("" if m[2] == "00" else " " + tr_number(m[2])), text)
    text = re.sub(r"([0-9]+),([0-9]+)", lambda m: f"{tr_number(m[1])} virgül {tr_number(m[2])}", text)
    text = re.sub(r"([0-9]+)(?:\.(?=\s+[a-zçğıöşü])|['’]?[ıiuü]?nc[ıiuü]\b)", lambda m: re.sub(r"\w+$", lambda w: TR_ORDER.get(w[0], w[0]), tr_number(m[1])), text)
    text = re.sub(r"(?<=[^\W\d_])(?=[0-9])|(?<=[0-9])(?=[^\W\d_])", " ", text)
    text = re.sub(r"(?<=[0-9])\.(?=[0-9])", " nokta ", text)
    text = re.sub(r"[0-9]+", lambda m: tr_number(m[0]), text)
    return re.sub(r"(?<=[^\W\d_])['’](?=[^\W\d_])", "", text)  # «otuz'da» is one word aloud
