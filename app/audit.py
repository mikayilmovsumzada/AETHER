"""What AuditPulse saw on this computer: changes to files by any program, for the Audit page and the journal's second page.

AuditPulse is the user's separate program (port 8088). This only reads its answers and keeps nothing. In the journal hundreds
of events of one program in a row (an installer, an unpacked archive) become one line; the Audit page gets them one by one.
Its log belongs to administrators, so clearing it is done by Windows after the person agrees in Windows' own window.
"""
import base64
import http.client
import json
import ntpath
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from agentapi import Refused

HOST, PORT = "127.0.0.1", 8088
PAGE = 500  # AuditPulse gives at most this many at once
MOST = 30000  # events read for one look
LISTED = 200  # lines sent to the page
NAMED = 30  # files named in one line
GAP = 300  # seconds of quiet after which the same work counts as new
NUMBER = re.compile(r"[0-9]{1,15}")
ASKED = {"after_id": NUMBER, "before_id": NUMBER, "limit": re.compile(r"[0-9]{1,3}"), "hidden": re.compile("1"),
         "action": re.compile(r"[a-z]{1,12}"), "watch": re.compile(r"[\w-]{1,80}"), "user": re.compile(r"[^\x00-\x1f]{1,100}"),
         "q": re.compile(r"[^\x00-\x1f]{1,400}")}
# Runs as administrator. AuditPulse is always started again, whatever happens to the files.
# The files are removed, not emptied: AuditPulse up to 2026-12-28 could not start with an empty events.jsonl.
WIPE = r"""
$ErrorActionPreference = 'Stop'
$home_ = Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'AuditPulse'
$code = 0
try {
    Stop-ScheduledTask -TaskName 'AuditPulse'
    for ($i = 0; $i -lt 60 -and (Get-ScheduledTask -TaskName 'AuditPulse').State -eq 'Running'; $i++) { Start-Sleep -Milliseconds 250 }
    foreach ($name in 'events.jsonl', 'auditpulse.log') {
        $file = Join-Path $home_ $name
        for ($i = 0; Test-Path -LiteralPath $file; $i++) {
            try { Remove-Item -LiteralPath $file -Force; break } catch { if ($i -ge 20) { throw }; Start-Sleep -Milliseconds 250 }
        }
    }
} catch { $code = 3 } finally { Start-ScheduledTask -TaskName 'AuditPulse' }
exit $code
"""


def elevated(script):
    """Runs a script after the person agrees in Windows' own window. Gives its exit code, or None when they did not."""
    exe = str(Path(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe"))
    packed = base64.b64encode(script.encode("utf-16-le")).decode()
    outer = (f"try{{$p=Start-Process -FilePath '{exe}' -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ArgumentList "
             f"'-NoProfile','-NonInteractive','-EncodedCommand','{packed}'}}catch{{exit 99}};exit $p.ExitCode")
    try:
        code = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", outer], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode
    except (OSError, subprocess.SubprocessError):
        return 1
    return None if code == 99 else code


class Audit:
    def __init__(self, port=PORT, admin=elevated):
        self.port, self.admin, self.wiping = port, admin, threading.Lock()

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

    def look(self, what, query):
        """The Audit page's questions, passed on when they are ones AuditPulse knows."""
        if what not in ("events", "stats", "meta"):
            raise Refused("unknown", "Belə əməliyyat yoxdur.")
        for name, value in query.items():
            if name not in ASKED or not ASKED[name].fullmatch(value):
                raise Refused("bad", "Axtarış başa düşülmədi.")
        return self.ask("/api/" + what, **query)

    def wipe(self):
        """Empties AuditPulse's own log. The page has asked, Windows asks once more."""
        if not self.wiping.acquire(blocking=False):
            raise Refused("busy", "Təmizləmə artıq gedir. Windows pəncərəsinə baxın.")
        try:
            code = self.admin(WIPE)
            if code is None:
                raise Refused("declined", "Windows icazəsi verilmədi, heç nə silinmədi.")
            if code:
                raise Refused("failed", "Loq təmizlənmədi, bəzi hadisələr qala bilər.")
            for _ in range(40):  # it needs some seconds to start
                try:
                    return {"left": self.ask("/api/stats", hidden=1)["total"]}
                except Refused:
                    time.sleep(0.5)
            raise Refused("unavailable", "Loq təmizləndi, amma AuditPulse hələ cavab vermir. Bir dəqiqəyə özü başlamalıdır.")
        finally:
            self.wiping.release()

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
