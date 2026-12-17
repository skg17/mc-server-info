import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

from mcstatus import JavaServer

log = logging.getLogger("mc-server-info")

QUERY_TIMEOUT = 3  # seconds per server
_PNG_PREFIX = "data:image/png;base64,"
_BASE64_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}")


def player_image_url(player, style, size):
    return f"https://minotar.net/{style}/{quote(player, safe='')}/{size}"


def clean_icon(icon):
    """Return the bare base64 PNG data, or None if the icon is missing or malformed."""
    if not icon:
        return None
    if icon.startswith(_PNG_PREFIX):
        icon = icon[len(_PNG_PREFIX):]
    icon = icon.strip()
    return icon if _BASE64_RE.fullmatch(icon) else None


def query_server(host, port):
    """Ping one server. Never raises: any failure is reported as offline."""
    try:
        status = JavaServer(host, port, timeout=QUERY_TIMEOUT).status()
    except Exception as exc:  # network and protocol errors all mean offline
        log.info("%s:%s is unreachable: %s", host, port, exc)
        return {"online": False}

    sample = status.players.sample or []
    return {
        "online": True,
        "motd": status.motd.to_plain().strip(),
        "icon": clean_icon(status.icon),
        "players": {
            "online": status.players.online,
            "max": status.players.max,
            "list": [p.name for p in sample],
        },
        "latency_ms": round(status.latency, 2),
    }


class StatusCache:
    def __init__(self, servers):
        self._servers = dict(servers)
        self._lookup = {name.lower(): name for name in self._servers}
        self._data = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=8)

    @property
    def names(self):
        return list(self._servers)

    def resolve(self, name):
        """Return the configured name matching `name` ignoring case, or None."""
        return self._lookup.get(name.lower())

    def get(self, name):
        """Latest status for a configured server, or None if not checked yet."""
        with self._lock:
            return self._data.get(name)

    def _check(self, name):
        server = self._servers[name]
        return name, query_server(server["host"], server["port"])

    def refresh(self):
        """Query every server (in parallel) and store the results."""
        results = list(self._pool.map(self._check, self._servers))
        checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            for name, data in results:
                data["checked_at"] = checked_at
                self._data[name] = data

    def start(self, interval):
        """Refresh now, then every `interval` seconds, on a daemon thread."""
        def loop():
            while True:
                try:
                    self.refresh()
                except Exception:
                    log.exception("Status refresh failed")
                time.sleep(interval)

        threading.Thread(target=loop, name="status-poller", daemon=True).start()
