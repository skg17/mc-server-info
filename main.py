import logging
import os
import threading

import config
from bot import create_bot, load_tracked
from minecraft import StatusCache
from web import run as run_web

log = logging.getLogger("mc-server-info")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not config.DISCORD_TOKEN:
        raise SystemExit("DISCORD_TOKEN is not set")
    channel_id = config.load_channel_id(os.getenv("CHANNEL_ID"))

    servers = config.load_servers_from_env()
    if not servers:
        log.warning("No SERVER_<name>=host:port variables found; nothing to monitor")

    cache = StatusCache(servers)
    cache.start(config.POLL_INTERVAL)

    threading.Thread(
        target=run_web, args=(cache, config.PORT), name="web", daemon=True
    ).start()

    bot = create_bot(
        cache,
        channel_id,
        load_tracked(config.TRACK_FILE),
        config.TRACK_FILE,
        config.POLL_INTERVAL,
    )
    bot.run(config.DISCORD_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
