"""Configuration read from environment variables."""
import logging
import os

log = logging.getLogger("mc-server-info")

SERVER_PREFIX = "SERVER_"
PORT = int(os.getenv("PORT", "1701"))
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))  # seconds between status checks
TRACK_FILE = os.getenv("TRACK_FILE", "/data/tracked_servers.json")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")


def load_servers_from_env(environ=None):
    """Map each SERVER_<name>=host:port variable to {name: {"host", "port"}}.

    Malformed entries are logged and skipped rather than stopping the app.
    """
    environ = os.environ if environ is None else environ
    servers = {}
    for key, value in environ.items():
        if not key.startswith(SERVER_PREFIX):
            continue
        name = key[len(SERVER_PREFIX):]
        host, sep, port_text = value.rpartition(":")
        if not name or not sep or not host:
            log.warning("Ignoring %s: expected SERVER_<name>=host:port", key)
            continue
        try:
            port = int(port_text)
        except ValueError:
            log.warning("Ignoring %s: port %r is not a number", key, port_text)
            continue
        if not 0 < port < 65536:
            log.warning("Ignoring %s: port %d is out of range", key, port)
            continue
        servers[name] = {"host": host, "port": port}
    return servers


def load_channel_id(text):
    """Parse the Discord channel ID, with a clear error if it is missing or invalid."""
    try:
        return int(text)
    except (TypeError, ValueError):
        raise SystemExit("CHANNEL_ID must be a numeric Discord channel ID")
