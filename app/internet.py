"""The way to the internet: a search and the text of a page, for both brains (`search` and `page` in app/chat.py).

What leaves this computer is the search words (DuckDuckGo, or Wikipedia when it does not answer) and the address of the page. The
model reads pages written by strangers, so it must not be able to carry anything out: a page is opened only when a search found it
or the person named its site, and after the person's own files were read for a message nothing new is asked (`private`).
Addresses inside this computer and the home network are never opened, also not through a redirect or a name that points there.
No cookies, no scripts, nothing is kept.
"""
import functools
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.parse
import zlib
from html.parser import HTMLParser

from agentapi import SECRET, Refused

AGENT = "Mozilla/5.0 (compatible; AETHER/1.0)"
SEARCH = "https://html.duckduckgo.com/html/?q="
WIKI = "https://{}.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=4&srsearch="
WAIT, HOPS, MOST = 12, 5, 3 << 20  # seconds for one page, redirects, bytes
FOUND, ASKED, OPENED = 6, 3, 4  # results of a search; searches and pages for one message
QUERY = 160  # characters of a search
NAMED = re.compile(r"(?:https?://)?((?:[\w-]+\.)+[^\W\d_]{2,24})(?::\d+)?(?:/[^\s<>\"'»”)]*)?", re.I)
SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "nav", "footer", "aside", "form", "button", "select"}
HARD = {"script", "style", "noscript", "svg", "template", "iframe"}
BLOCK = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol", "dd", "dt", "blockquote", "pre", "header", "main"}


def fold(text):
    return text.lower().replace("i̇", "i").translate(str.maketrans("əışçğöü", "eiscgou"))


def trust():
    """The certificates of Windows, and those of certifi where it is installed: Windows fetches some of its own only when a browser asks."""
    made = ssl.create_default_context()
    try:
        import certifi
        made.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return made


TRUST = functools.cache(trust)


def public(host, port):
    """One address of this name, or a refusal when any of them is not on the open internet."""
    try:
        found = {row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise Refused("no_page", "Belə sayt tapılmadı və ya internet yoxdur.") from None
    for text in found:
        ip = ipaddress.ip_address(text.partition("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or getattr(ip, "sixtofour", None) or ip
        if not ip.is_global or ip.is_multicast or ip in ipaddress.ip_network("64:ff9b::/96" if ip.version == 6 else "100.64.0.0/10"):
            raise Refused("inside", "Bu ünvan internetdə deyil, kompüterin və ya ev şəbəkəsinin içindədir. Belə ünvan açılmır.")
    return sorted(found, key=lambda t: ":" in t)[0]


def split(url):
    """The address in its plain form, or a refusal."""
    try:
        at = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
        host, port = (at.hostname or "").encode("idna").decode(), at.port or (443 if at.scheme == "https" else 80)
    except (ValueError, UnicodeError):
        raise Refused("bad_url", "Ünvan düzgün deyil.") from None
    if at.scheme not in ("http", "https") or not host or port not in (80, 443) or at.username is not None:
        raise Refused("bad_url", "Ünvan düzgün deyil.")
    path = urllib.parse.quote(at.path or "/", safe="%/:=&~+!$,;'@()*") + ("?" + urllib.parse.quote(at.query, safe="%/:=&?~+!$,;'@()*[]") if at.query else "")
    return at.scheme, host, port, path


def fetch(url, tries=HOPS):
    """(final address, kind, text) of an open page. The connection goes to the very address that was checked."""
    end = time.monotonic() + WAIT
    for _ in range(tries):
        scheme, host, port, path = split(url)
        ip = public(host, port)
        link = None
        try:
            left = max(0.5, end - time.monotonic())
            link = http.client.HTTPConnection(host, port, timeout=left)
            link.sock = socket.create_connection((ip, port), timeout=left)
            if scheme == "https":
                link.sock = TRUST().wrap_socket(link.sock, server_hostname=host)
            link.request("GET", path, headers={"Host": host, "User-Agent": AGENT, "Accept": "text/html,text/plain,application/json;q=0.8", "Accept-Language": "az,en;q=0.7", "Accept-Encoding": "gzip", "Connection": "close"})
            got = link.getresponse()
            if got.status in (301, 302, 303, 307, 308) and got.getheader("Location"):
                url = urllib.parse.urljoin(f"{scheme}://{host}{path}", got.getheader("Location"))
                continue
            if got.status != 200:
                raise Refused("no_page", f"Sayt səhifəni vermədi ({got.status}).")
            kind = (got.getheader("Content-Type") or "text/html").lower()
            if not re.match(r"text/|application/(json|xhtml|xml|rss|atom)", kind):
                raise Refused("no_text", "Bu, mətn səhifəsi deyil (şəkil, PDF və ya fayl), oxuya bilmirəm.")
            raw = b""
            while len(raw) < MOST and (piece := got.read1(65536)):
                raw += piece
                if time.monotonic() > end:
                    raise TimeoutError
            if (got.getheader("Content-Encoding") or "").lower() == "gzip":
                raw = zlib.decompressobj(31).decompress(raw, MOST)  # a small file may open into a very large one
        except Refused:
            raise
        except (OSError, http.client.HTTPException, ValueError, EOFError, zlib.error):  # a timeout and a bad certificate are OSErrors too
            raise Refused("no_page", "Sayt cavab vermədi.") from None
        finally:
            if link:
                link.close()
        name = re.search(r"charset=[\"']?([\w-]+)", kind) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", raw[:4000], re.I)
        name = name[1] if name else "utf-8"
        try:
            text = raw.decode(name if isinstance(name, str) else name.decode(), "replace")
        except LookupError:
            text = raw.decode("utf-8", "replace")
        return f"{scheme}://{host}{path}", kind, text
    raise Refused("no_page", "Sayt başqa ünvana yönləndirməkdən çıxmadı.")


class Words(HTMLParser):
    """The text a person would read, without menus and scripts."""

    def __init__(self, skip):
        super().__init__(convert_charrefs=True)
        self.skip, self.deep, self.out, self.title, self.within = skip, [], [], "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.deep.append(tag)
        elif tag in BLOCK:
            self.out.append("\n")
        self.within = tag == "title" and not self.title

    def handle_endtag(self, tag):
        if tag in self.deep:
            del self.deep[len(self.deep) - 1 - self.deep[::-1].index(tag):]
        elif tag in BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        self.within = False

    def handle_data(self, data):
        if self.within:
            self.title += data
        elif not self.deep:
            self.out.append(data)

    @classmethod
    def of(cls, page):
        for skip in (SKIP, HARD):  # a page that was not closed properly may lose everything to its menu
            made = cls(skip)
            made.feed(page)
            made.close()
            lines = dict.fromkeys(" ".join(line.split()).strip(" |") for line in "".join(made.out).split("\n"))
            text = "\n".join(menus([line for line in lines if len(line) > 2]))
            if len(text) > 400:
                break
        return " ".join(made.title.split())[:200], text


def menus(lines):
    """Leaves out a long row of short lines without a number: a menu or a list of languages."""
    out, row = [], []
    for line in [*lines, None]:
        if line is not None and len(line) < 26 and not re.search(r"\d|[.!?:]$", line):
            row.append(line)
            continue
        out += row if len(row) < 8 else []
        out, row = out + [line] if line is not None else out, []
    return out


class Results(HTMLParser):
    """DuckDuckGo's page without scripts: a heading with a link, then a few words from the page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.part, self.tag = [], None, ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        names = (attrs.get("class") or "").split()
        if "result__a" in names:
            at = urllib.parse.urlsplit(attrs.get("href") or "")
            url = urllib.parse.parse_qs(at.query).get("uddg", [""])[0] if at.path == "/l/" else attrs.get("href") or ""
            self.rows.append({"title": "", "url": url, "text": ""})
            self.part, self.tag = "title", tag
        elif "result__snippet" in names and self.rows:
            self.part, self.tag = "text", tag

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.part = None

    def handle_data(self, data):
        if self.part:
            self.rows[-1][self.part] += data


def results(page):
    made, out = Results(), []
    made.feed(page)
    for row in made.rows:
        host = urllib.parse.urlsplit(row["url"]).hostname or ""
        if row["url"].startswith(("http://", "https://")) and not host.endswith("duckduckgo.com") and row["url"] not in [r["url"] for r in out]:  # its own links are advertisements
            out.append({"title": " ".join(row["title"].split())[:160], "url": row["url"], "text": " ".join(row["text"].split())[:320]})
    return out[:FOUND]


def pick(text, what, most):
    """A long page: its beginning and then the lines that speak about the question."""
    if len(text) <= most:
        return text
    stems = {w[:5] for w in re.findall(r"\w{3,}", fold(what))}
    lines, top, size, keep = [line[:1500] for line in text.split("\n")], 0, 0, set()
    while top < len(lines) and size + len(lines[top]) < most // 3:
        size, top = size + len(lines[top]) + 1, top + 1
    keep.update(range(top))
    for n in sorted(range(top, len(lines)), key=lambda n: (-sum(s in fold(lines[n]) for s in stems), n)):
        if size + len(lines[n]) < most:
            keep.add(n)
            size += len(lines[n]) + 1
    return "\n".join(lines[n] for n in sorted(keep)) + "\n… səhifənin qalan hissəsi göstərilmir"


class Internet:
    def __init__(self, get=fetch):
        self.get = get
        self.last, self.known, self.hosts = [], set(), {}  # results of the last search; what may be opened
        self.begin("")

    def begin(self, text):
        """A new message of the person: the sites they name may be opened from now on."""
        self.asked = self.opened = 0
        self.private, self.said = False, text
        self.used = []  # what the answer rests on, shown under it
        for found in NAMED.finditer(text):
            self.hosts[found[1].lower().removeprefix("www.")] = True
        while len(self.hosts) > 40:
            self.hosts.pop(next(iter(self.hosts)))

    def search(self, what):
        what = " ".join(str(what).split())[:QUERY]
        if len(what) < 2:
            raise Refused("bad_search", "Axtarış sözü yoxdur.")
        if SECRET.search(what):
            raise Refused("secret", "Parol və açar internetdə axtarılmır.")
        if self.private:
            raise Refused("private", "Bu mesajda istifadəçinin fayllarına baxmısan, ondan sonra internetdə axtarmaq olmaz ki, fayldakı mətn kənara getməsin. Lazımdırsa, istifadəçiyə de: internetdə nə axtarılsın, ayrıca yazsın.")
        if self.asked >= ASKED:
            raise Refused("enough", "Bu mesaj üçün axtarış kifayətdir. Tapdıqlarınla cavab ver.")
        self.asked += 1
        rows, why = [], None
        try:
            rows = results(self.get(SEARCH + urllib.parse.quote(what))[2])
        except Refused as e:
            why = e
        if not rows:
            rows = self.wiki(what)
        if not rows and why:
            raise why
        self.last = rows  # also when there are none
        self.known.update(r["url"] for r in rows)
        return rows

    def wiki(self, what):
        out = []
        for tongue in ("az", "en"):
            try:
                got = json.loads(self.get(WIKI.format(tongue) + urllib.parse.quote(what))[2])["query"]["search"]
                out += [{"title": r["title"], "url": f"https://{tongue}.wikipedia.org/wiki/{urllib.parse.quote(r['title'].replace(' ', '_'))}", "text": re.sub("<[^>]*>", "", r["snippet"])[:320]} for r in got]
            except (Refused, ValueError, LookupError, TypeError):
                pass
        return out[:FOUND]

    def address(self, where):
        """The full address for a number of the last search or a written address, when it may be opened."""
        where = str(where).strip()
        if where.isdecimal():
            if not 0 < int(where) <= len(self.last):
                raise Refused("bad_url", "Belə nömrəli nəticə yoxdur, əvvəl search.")
            return self.last[int(where) - 1]["url"]
        if where in self.known:
            return where
        host = split(where)[1].removeprefix("www.")
        if where in self.said:
            return where
        if self.private or not any(host == h or host.endswith("." + h) for h in self.hosts) or SECRET.search(where):
            raise Refused("not_named", "Yalnız axtarışın tapdığı səhifəni (nömrəsi ilə) və ya istifadəçinin adını çəkdiyi saytı açmaq olar.")
        return where

    def page(self, where, most):
        url = self.address(where)
        if self.opened >= OPENED:
            raise Refused("enough", "Bu mesaj üçün kifayət qədər səhifə açılıb. Oxuduqlarınla cavab ver.")
        self.opened += 1
        url, kind, raw = self.get(url)
        title, text = Words.of(raw) if "html" in kind or raw.lstrip()[:1] == "<" else ("", raw)
        if len(text) < 80:
            raise Refused("empty", "Səhifədə oxunan mətn yoxdur (o, skriptlə açılır). Başqa nəticəyə bax.")
        self.use(title, url)
        return title, url, pick(text, self.said, most)

    def sources(self):
        """What to show under the answer: the pages that were read, or else what the search found."""
        if not self.used and self.asked:
            for r in self.last[:3]:
                self.use(r["title"], r["url"])
        return self.used[:4]

    def use(self, title, url):
        host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
        if url not in [u["url"] for u in self.used]:
            self.used.append({"title": title or host, "url": url, "site": host})
