"""What AuditPulse saw on this computer: changes to files by any program, for the journal's second page.

AuditPulse is the user's separate program (port 8088). This only reads its answers and keeps nothing. Hundreds of
events of one program in a row (an installer, an unpacked archive) become one line.
"""
import http.client
import json
import ntpath
from datetime import datetime, timedelta
from urllib.parse import urlencode

from agentapi import Refused

HOST, PORT = "127.0.0.1", 8088
PAGE = 500  # AuditPulse gives at most this many at once
MOST = 30000  # events read for one look
LISTED = 200  # lines sent to the page
NAMED = 30  # files named in one line
GAP = 300  # seconds of quiet after which the same work counts as new


class Audit:
    def __init__(self, port=PORT):
        self.port = port

    def ask(self, path, **query):
        connection = http.client.HTTPConnection(HOST, self.port, timeout=8)
        try:
            connection.request("GET", path + ("?" + urlencode(query) if query else ""), headers={"User-Agent": "AETHER"})
            answer = connection.getresponse()
            status, raw = answer.status, answer.read()
        except (OSError, http.client.HTTPException):
            raise Refused("unavailable", "AuditPulse cavab vermir. İşlədiyini NEXUS-da yoxlayın.") from None
        finally:
            connection.close()
        if status == 401:
            raise Refused("locked", "AuditPulse parolla qorunur, hadisələrə onun öz səhifəsində baxın.")
        try:
            if status != 200:
                raise ValueError
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise Refused("failed", f"AuditPulse gözlənilməz cavab verdi ({status}).") from None

    def past(self, days):
        """Today, the last days, or everything AuditPulse still has (0)."""
        query = {"limit": PAGE}
        if days:
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            query["from"] = (today - timedelta(days=days - 1)).timestamp()
        events, more = [], False
        try:
            watched = [str(w["dir"]) for w in self.ask("/api/meta")["watched"]]
            while True:
                page = self.ask("/api/events", **query)
                events += page
                if len(page) < PAGE:
                    break
                if len(events) >= MOST:
                    more = True
                    break
                query["before_id"] = page[-1]["id"]
            groups = gather(events)
        except (KeyError, TypeError, IndexError, AttributeError):
            raise Refused("failed", "AuditPulse-un cavabı tanış formatda deyil.") from None
        return {"groups": groups[:LISTED], "lines": len(groups), "count": len(events), "more": more, "watched": watched}


def gather(events):
    """Newest first. The same change by the same program in the same watched folder is one line."""
    groups, last = [], {}
    for e in events:
        what = e["action"] if e["success"] else "denied"
        key = (what, e["exe"], e["auser"], e["watch"])
        group = last.get(key)
        if group is None or group["since"] - e["ts"] > GAP:
            program = ntpath.basename(e["exe"] or "")
            group = last[key] = {"id": e["id"], "ts": e["ts"], "since": e["ts"], "what": what, "count": 0, "files": [],
                                 "program": program[:-4] if program.lower().endswith(".exe") else program,
                                 "exe": e["exe"], "user": e["auser"]}
            groups.append(group)
        group["since"] = min(group["since"], e["ts"])
        group["count"] += 1
        if len(group["files"]) < NAMED:
            group["files"].append({"path": e["path"], "to": e.get("path2"), "dir": e.get("ftype") == "dir"})
    return groups
