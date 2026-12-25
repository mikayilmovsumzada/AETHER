"""NEXUS: is everything the user runs still running? It only looks; it never changes a service.

What to look at is listed in nexus.json. A node has one of: `http` (an address), `port` (host:port), `tasks` (names of
Windows tasks in \\NexusWeb\\), `until` (a date), or `closed` (why it cannot be checked, shown as it is).
Each check gives a state: ok, warn, bad, or none (not known).
"""
import fnmatch
import http.client
import json
import os
import socket
import ssl
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = Path(__file__).resolve().parent / "nexus.json"
TASK_FOLDER = "\\NexusWeb\\"
OLD = 300  # seconds after which an open page causes a new look
SOON = 14  # days before a date turns yellow
MONTHS = "yanvar fevral mart aprel may iyun iyul avqust sentyabr oktyabr noyabr dekabr".split()


def day(d):
    return f"{d.day} {MONTHS[d.month - 1]}" + ("" if d.year == date.today().year else f" {d.year}")


def result(state, text, *rows, offline=False):
    return {"state": state, "text": text, "rows": [list(row) for row in rows], "offline": offline}


def look_http(url):
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    connection = kind(parts.hostname, parts.port, timeout=8)
    began, rows = time.monotonic(), []
    try:
        connection.connect()
        ends = None
        if secure:
            ends = datetime.fromtimestamp(ssl.cert_time_to_seconds(connection.sock.getpeercert()["notAfter"])).date()
        connection.request("GET", parts.path or "/", headers={"User-Agent": "AETHER"})
        status = connection.getresponse().status
    except ssl.SSLCertVerificationError:
        return result("bad", "sertifikat etibarsızdır")
    except (OSError, http.client.HTTPException):
        return result("bad", "cavab vermir", offline=True)
    finally:
        connection.close()
    took = f"{max(0.1, time.monotonic() - began):.1f} san".replace(".", ",")
    rows.append(("Cavab", f"HTTP {status}, {took}"))
    if ends:
        rows.append(("Sertifikat", f"{day(ends)} tarixinə qədər"))
    if status >= 400:
        return result("bad", f"xəta verir ({status})", *rows)
    if ends and (ends - date.today()).days < 7:  # the host renews it about a month earlier
        return result("warn", f"sertifikat {day(ends)} bitir", *rows)
    return result("ok", f"işləyir, {took}", *rows)


def look_port(address):
    host, _, port = address.rpartition(":")
    try:
        socket.create_connection((host, int(port)), 6).close()
    except OSError:
        return result("bad", "cavab vermir", ("Ünvan", address), offline=True)
    return result("ok", "işləyir", ("Ünvan", address))


def look_until(text):
    end = date.fromisoformat(text)
    left = (end - date.today()).days
    rows = [("Bitir", day(end))]
    if left < 0:
        return result("bad", f"{-left} gün əvvəl bitib", *rows)
    return result("warn" if left <= SOON else "ok", f"{left} gün qalıb" if left else "bu gün bitir", *rows)


def windows_tasks():
    """The tasks in the user's own folder of the Task Scheduler, or None when it could not be asked."""
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='Stop';"
        f"ConvertTo-Json -Compress @(Get-ScheduledTask -TaskPath '{TASK_FOLDER}'|%{{$i=$_|Get-ScheduledTaskInfo;"
        "@{name=$_.TaskName;state=[string]$_.State;result=[long]$i.LastTaskResult;"
        "next=$(if($i.NextRunTime){$i.NextRunTime.ToString('s')});last=$(if($i.LastRunTime){$i.LastRunTime.ToString('s')})}})"
    )
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
    try:
        done = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                              timeout=30, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tasks = json.loads(done.stdout.decode("utf-8-sig"))
        return [t for t in tasks if isinstance(t, dict) and isinstance(t.get("name"), str)]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def look_tasks(tasks):
    """One line for a group of tasks: the worst state among them and the nearest run."""
    if not tasks:
        return result("bad", "tapşırıq tapılmadı")
    rows, states, nearest = [], [], []
    for task in sorted(tasks, key=lambda t: t.get("next") or "9"):
        code, coming, last = task.get("result"), task.get("next"), task.get("last")
        ran = datetime.fromisoformat(last) if last and last > "2000" else None
        said = []
        if task.get("state") == "Disabled":
            states.append("warn")
            said.append("söndürülüb")
        elif task.get("state") == "Running" or code == 0x41301:
            said.append("indi işləyir")
        elif ran and code not in (0, 0x41303):
            states.append("warn")
            said.append(f"{day(ran)}: yarımçıq kəsilib" if code == 0xC000013A else f"{day(ran)}: xəta ilə bitib")
        elif ran:
            said.append(f"{day(ran)}: işləyib")
        if coming:
            nearest.append(datetime.fromisoformat(coming))
            said.append(f"növbəti {day(nearest[-1])}")
        elif ran:
            said.append("bir daha planlanmayıb")
        rows.append((task["name"], ", ".join(said) or "hələ işləməyib"))
    if states:
        return result("warn", f"{len(states)} tapşırıqda problem var" if len(tasks) > 1 else rows[0][1], *rows)
    return result("ok", f"növbəti {day(min(nearest))}" if nearest else "tamamlanıb", *rows)


class Nexus:
    def __init__(self, config=CONFIG, looks=None):
        self.config = Path(config)
        self.looks = {"http": look_http, "port": look_port, "tasks": windows_tasks, **(looks or {})}
        self.lock = threading.Lock()
        self.busy, self.time, self.data, self.error, self.since = False, 0, None, "", {}

    def now(self, again=False):
        """The last known picture at once. When it is old, or a new one is asked for, a look starts behind it."""
        with self.lock:
            age = time.time() - self.time
            if not self.busy and (age > OLD or again and age > 5):
                self.busy = True
                threading.Thread(target=self.look, daemon=True).start()
            return {"checking": self.busy, "checked": self.time or None, "error": self.error,
                    **(self.data or {"zones": [], "nodes": [], "links": []})}

    def look(self):
        data, error = None, ""
        try:
            data = self.collect()
        except (OSError, ValueError, KeyError, TypeError) as e:
            error = f"app/nexus.json oxunmadı ({type(e).__name__})."
        with self.lock:
            self.busy, self.time, self.error = False, time.time(), error
            if data:
                self.data = data

    def collect(self):
        config = json.loads(self.config.read_text(encoding="utf-8"))
        nodes = [dict(node) for node in config["nodes"]]
        with ThreadPoolExecutor(8) as pool:
            asked = pool.submit(self.looks["tasks"])
            found = [pool.submit(self.check, node) for node in nodes]
            tasks, found = asked.result(), [f.result() for f in found]
        # A task nobody described still belongs on the map.
        if tasks is not None:
            known = [node["tasks"] for node in nodes if "tasks" in node] + config.get("hide_tasks", [])
            for task in tasks:
                if not any(fnmatch.fnmatch(task["name"], pattern) for pattern in known):
                    nodes.append({"id": "task:" + task["name"], "zone": "tasks", "name": task["name"], "about": "Windows tapşırığı", "tasks": task["name"]})
                    found.append(None)
        # No service on the internet answers: that is this computer's connection, not all of them at once.
        remote = [i for i, node in enumerate(nodes) if self.remote(node)]
        offline = len(remote) > 1 and all(found[i]["offline"] for i in remote)
        out = []
        for i, node in enumerate(nodes):
            got = found[i]
            if "tasks" in node:
                got = result("none", "Windows cavab vermədi") if tasks is None else \
                    look_tasks([t for t in tasks if fnmatch.fnmatch(t["name"], node["tasks"])])
            if offline and i in remote:
                got = result("none", "internet yoxdur")
            before = self.since.get(node["id"])
            if not before or before[0] != got["state"]:
                self.since[node["id"]] = (got["state"], time.time(), before is not None)
            state, since, changed = self.since[node["id"]]
            link = node.get("open", "")
            out.append({
                "id": node["id"], "zone": node["zone"], "name": node["name"], "about": node.get("about", ""),
                "open": link if urlsplit(link).scheme in ("http", "https") else "", "state": state, "text": got["text"],
                "rows": got["rows"], "since": since if changed else None,
            })
        ids = {node["id"] for node in out}
        return {"zones": config["zones"], "nodes": out, "links": [x for x in config["links"] if x[0] in ids and x[1] in ids]}

    @staticmethod
    def remote(node):
        host = urlsplit(node["http"]).hostname if "http" in node else node.get("port", "").rpartition(":")[0]
        return bool(host) and host not in ("localhost", "127.0.0.1")

    def check(self, node):
        if "until" in node:
            return look_until(node["until"])
        for kind in ("http", "port"):
            if kind in node:
                got = self.looks[kind](node[kind])
                # One lost packet is not an outage.
                return self.looks[kind](node[kind]) if got["offline"] else got
        return result("none", "yoxlanmır", *([("Səbəb", node["closed"])] if "closed" in node else []))
