"""Discord commands and join / leave / online / offline alerts."""
import json
import logging
import os
import tempfile
from typing import Optional

import discord
from discord.ext import commands, tasks

from minecraft import player_image_url

log = logging.getLogger("mc-server-info")

FIELDS_PER_EMBED = 25
MAX_PLAYER_LIST_CHARS = 1000


def load_tracked(path):
    """Return {lowercase server name: channel id}. A missing or corrupt file means nothing tracked."""
    try:
        with open(path) as f:
            raw = json.load(f)
        return {str(name).lower(): int(channel) for name, channel in raw.items()}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return {}


def save_tracked(path, tracked):
    """Write atomically so a crash mid-write cannot corrupt the file."""
    try:
        directory = os.path.dirname(path) or "."
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as f:
            json.dump(tracked, f)
            tmp_path = f.name
        os.replace(tmp_path, path)
    except OSError as exc:
        log.warning("Could not save %s: %s", path, exc)


def _truncate(text, limit=MAX_PLAYER_LIST_CHARS):
    return text if len(text) <= limit else text[: limit - 1] + "…"


def status_embed(name, data):
    """Detailed embed for !mcinfo."""
    if not data["online"]:
        return discord.Embed(
            title=f"🔴 `{name}` is offline",
            description="The server is currently unreachable.",
            color=0xED4245,
        )

    players = data["players"]
    embed = discord.Embed(
        title=f"🟢 {name} is online",
        description=f"**MOTD**: {data['motd'] or 'N/A'}",
        color=0x57F287,
    )
    embed.add_field(name="Players", value=f"{players['online']} / {players['max']}", inline=True)
    embed.add_field(name="Ping", value=f"{data['latency_ms']} ms", inline=True)
    if players["list"]:
        embed.add_field(
            name="Online Players",
            value=_truncate(", ".join(players["list"])),
            inline=False,
        )
    embed.set_footer(text="Minecraft Server Tracker")
    embed.timestamp = discord.utils.utcnow()
    return embed


def short_status(data):
    """One-line status for the !servers overview."""
    if data is None:
        return "⏳ Not checked yet"
    if not data["online"]:
        return "🔴 Offline"
    players = data["players"]
    return (
        f"🟢 **Online**\n"
        f"👥 {players['online']}/{players['max']} players\n"
        f"🏓 {data['latency_ms']} ms"
    )


def notice(title, description, color, player=None):
    """Alert embed for tracked-server changes."""
    embed = discord.Embed(title=title, description=description, color=color)
    if player:
        embed.set_thumbnail(url=player_image_url(player, "avatar", "64.png"))
    embed.set_footer(text="MC Server Info")
    embed.timestamp = discord.utils.utcnow()
    return embed


async def announce_changes(channel, name, state, data):
    """Compare the new status with the last one seen and post any changes.

    `state["online"]` is None until the first observation, so the first check
    after startup only records a baseline and does not announce everyone online.
    """
    was_online = state["online"]

    if not data["online"]:
        if was_online:
            await channel.send(embed=notice(
                f"🔴 `{name}` is now offline.",
                "The server is currently unreachable.",
                0xED4245,
            ))
        state["online"] = False
        state["players"] = set()
        return

    if was_online is False:
        await channel.send(embed=notice(
            f"🟢 `{name}` is back online!",
            "Ready to play 🎮",
            0x57F287,
        ))

    current = set(data["players"]["list"])
    if was_online is not None:
        for player in sorted(current - state["players"]):
            await channel.send(embed=notice(
                f"📥 {player} joined",
                f"🗂️ Server: `{name}`",
                0x57F287,
                player=player,
            ))
        for player in sorted(state["players"] - current):
            await channel.send(embed=notice(
                f"📤 {player} left",
                f"🗂️ Server: `{name}`",
                0xED4245,
                player=player,
            ))

    state["online"] = True
    state["players"] = current


def create_bot(cache, channel_id, tracked, track_file, interval):
    intents = discord.Intents.default()
    intents.message_content = True
    bot = commands.Bot(command_prefix="!", intents=intents)

    # Per lowercase server name: last observed {"online", "players"}.
    states = {}

    @bot.command(name="mcinfo")
    async def mcinfo(ctx, server_name: Optional[str] = None):
        if server_name is None:
            if not cache.names:
                await ctx.send("⚠️ No servers are configured.")
                return
            server_name = cache.names[0]

        name = cache.resolve(server_name)
        if name is None:
            await ctx.send(f"⚠️ Unknown server `{server_name}`. Use `!servers` to see the list.")
            return

        data = cache.get(name)
        if data is None:
            await ctx.send(f"⏳ `{name}` has not been checked yet. Try again shortly.")
            return
        await ctx.send(embed=status_embed(name, data))

    @bot.command(name="servers")
    async def servers(ctx):
        names = cache.names
        if not names:
            await ctx.send("⚠️ No servers are configured.")
            return

        # Discord allows at most 25 fields per embed, so split long lists.
        for start in range(0, len(names), FIELDS_PER_EMBED):
            embed = discord.Embed(
                title="📡 Server Status Overview",
                description="Here are all tracked servers:" if start == 0 else None,
                color=0x5865F2,
            )
            for name in names[start:start + FIELDS_PER_EMBED]:
                embed.add_field(name=name, value=short_status(cache.get(name)), inline=False)
            embed.timestamp = discord.utils.utcnow()
            await ctx.send(embed=embed)

    @bot.command(name="track")
    async def track_server(ctx, mode: str, server_name: str):
        mode = mode.lower()
        if mode not in ("on", "off"):
            await ctx.send("⚠️ Usage: `!track on|off server_name`")
            return

        if mode == "on":
            name = cache.resolve(server_name)
            if name is None:
                await ctx.send(f"⚠️ Unknown server `{server_name}`.")
                return
            key = name.lower()
            tracked[key] = channel_id
            states.pop(key, None)  # re-learn the current state before alerting
            save_tracked(track_file, tracked)
            await ctx.send(f"🔔 Now tracking `{name}` in <#{channel_id}>.")
            return

        # "off" also works for names no longer in the config, so stale entries can be removed.
        key = server_name.lower()
        if key in tracked:
            del tracked[key]
            states.pop(key, None)
            save_tracked(track_file, tracked)
            await ctx.send(f"🔕 Stopped tracking `{server_name}`.")
        else:
            await ctx.send(f"⚠️ `{server_name}` is not currently being tracked.")

    @tasks.loop(seconds=interval)
    async def monitor():
        for name in cache.names:
            key = name.lower()
            target = tracked.get(key)
            if target is None:
                continue
            data = cache.get(name)
            if data is None:
                continue  # not checked yet

            channel = bot.get_channel(target)
            if channel is None:
                log.warning("Channel %s for %s not found", target, name)
                continue

            state = states.setdefault(key, {"online": None, "players": set()})
            try:
                await announce_changes(channel, name, state, data)
            except discord.HTTPException as exc:
                log.warning("Could not post alert for %s: %s", name, exc)

    @bot.event
    async def on_ready():
        log.info("Bot connected as %s", bot.user)
        # on_ready can fire again after a reconnect, so start the loop only once.
        if not monitor.is_running():
            monitor.start()

    return bot
