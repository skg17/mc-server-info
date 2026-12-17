import json

import pytest

from bot import (
    announce_changes,
    create_bot,
    load_tracked,
    save_tracked,
    short_status,
    status_embed,
)
from helpers import FakeChannel

OFFLINE = {"online": False}


def online(players=()):
    return {"online": True, "players": {"list": list(players)}}


def fresh_state():
    return {"online": None, "players": set()}


# --- tracked-server persistence -------------------------------------------------

def test_tracked_round_trip(tmp_path):
    path = str(tmp_path / "tracked.json")
    save_tracked(path, {"main": 123})
    assert load_tracked(path) == {"main": 123}


def test_missing_file_means_nothing_tracked(tmp_path):
    assert load_tracked(str(tmp_path / "none.json")) == {}


def test_names_are_lowercased_on_load(tmp_path):
    path = tmp_path / "tracked.json"
    path.write_text(json.dumps({"MAIN": "5"}))
    assert load_tracked(str(path)) == {"main": 5}


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '{"main": "not-a-number"}'])
def test_corrupt_file_means_nothing_tracked(tmp_path, content):
    path = tmp_path / "tracked.json"
    path.write_text(content)
    assert load_tracked(str(path)) == {}


def test_failed_save_is_logged_not_raised(tmp_path):
    save_tracked(str(tmp_path / "missing-dir" / "tracked.json"), {"main": 1})


# --- embeds and one-line status -------------------------------------------------

def test_status_embed_for_online_server():
    embed = status_embed(
        "main",
        {
            "online": True,
            "motd": "Hi",
            "players": {"online": 2, "max": 20, "list": ["Steve", "Alex"]},
            "latency_ms": 12.35,
        },
    )
    fields = {f.name: f.value for f in embed.fields}
    assert embed.title == "🟢 main is online"
    assert fields["Players"] == "2 / 20"
    assert fields["Ping"] == "12.35 ms"
    assert fields["Online Players"] == "Steve, Alex"


def test_status_embed_omits_player_field_when_nobody_is_online():
    embed = status_embed(
        "main",
        {"online": True, "motd": "Hi", "players": {"online": 0, "max": 20, "list": []}, "latency_ms": 1},
    )
    assert "Online Players" not in {f.name for f in embed.fields}


def test_status_embed_uses_placeholder_for_empty_motd():
    embed = status_embed(
        "main",
        {"online": True, "motd": "", "players": {"online": 0, "max": 1, "list": []}, "latency_ms": 1},
    )
    assert embed.description == "**MOTD**: N/A"


def test_status_embed_for_offline_server():
    assert status_embed("main", OFFLINE).title == "🔴 `main` is offline"


def test_long_player_list_is_truncated_to_fit_discord():
    names = [f"player{i:04d}" for i in range(500)]
    embed = status_embed(
        "main",
        {"online": True, "motd": "Hi", "players": {"online": 500, "max": 500, "list": names}, "latency_ms": 1},
    )
    value = {f.name: f.value for f in embed.fields}["Online Players"]
    assert len(value) <= 1000
    assert value.endswith("…")


def test_short_status_states():
    assert short_status(None) == "⏳ Not checked yet"
    assert short_status(OFFLINE) == "🔴 Offline"
    text = short_status({"online": True, "players": {"online": 1, "max": 5, "list": []}, "latency_ms": 3})
    assert "1/5 players" in text
    assert "3 ms" in text


# --- change detection (join / leave / online / offline) -------------------------

async def test_first_observation_does_not_announce_players_already_online():
    """Regression: after a restart, players already on the server must not be announced as joins."""
    channel, state = FakeChannel(), fresh_state()
    await announce_changes(channel, "main", state, online(["Steve"]))
    assert channel.sent == []
    assert state == {"online": True, "players": {"Steve"}}


async def test_first_observation_offline_is_silent():
    channel, state = FakeChannel(), fresh_state()
    await announce_changes(channel, "main", state, OFFLINE)
    assert channel.sent == []
    assert state["online"] is False


async def test_joins_and_leaves_are_announced():
    channel, state = FakeChannel(), fresh_state()
    await announce_changes(channel, "main", state, online(["A", "B"]))
    await announce_changes(channel, "main", state, online(["B", "C"]))
    assert channel.titles == ["📥 C joined", "📤 A left"]


async def test_going_offline_is_announced_once():
    channel = FakeChannel()
    state = {"online": True, "players": {"A"}}
    await announce_changes(channel, "main", state, OFFLINE)
    await announce_changes(channel, "main", state, OFFLINE)
    assert channel.titles == ["🔴 `main` is now offline."]
    assert state == {"online": False, "players": set()}


async def test_coming_back_online_is_announced_before_joins():
    channel = FakeChannel()
    state = {"online": False, "players": set()}
    await announce_changes(channel, "main", state, online(["A"]))
    assert channel.titles == ["🟢 `main` is back online!", "📥 A joined"]


# --- commands -------------------------------------------------------------------

@pytest.fixture
def make_bot(tmp_path):
    """Build the bot without connecting to Discord. Returns (bot, tracked dict, track file path)."""

    def build(cache, channel_id=999):
        tracked = {}
        track_file = str(tmp_path / "tracked.json")
        bot = create_bot(cache, channel_id, tracked, track_file, interval=60)
        return bot, tracked, track_file

    return build


def command(bot, name):
    return bot.get_command(name).callback


async def test_mcinfo_defaults_to_the_first_configured_server(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "mcinfo")(ctx)
    assert ctx.titles == ["🟢 main is online"]


async def test_mcinfo_name_is_case_insensitive(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "mcinfo")(ctx, "CREATIVE")
    assert ctx.titles == ["🟢 creative is online"]


async def test_mcinfo_unknown_server_is_reported(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "mcinfo")(ctx, "nope")
    assert "Unknown server" in ctx.sent[0]


async def test_mcinfo_before_first_check_says_so(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache(refresh=False))
    ctx = FakeChannel()
    await command(bot, "mcinfo")(ctx, "main")
    assert "has not been checked yet" in ctx.sent[0]


async def test_mcinfo_with_no_servers_configured(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache(servers={}))
    ctx = FakeChannel()
    await command(bot, "mcinfo")(ctx)
    assert "No servers are configured" in ctx.sent[0]


async def test_servers_splits_long_lists_into_embeds_of_25_fields(make_cache, make_bot):
    servers = {f"s{i}": {"host": "h", "port": 1} for i in range(30)}
    bot, _, _ = make_bot(make_cache(servers=servers, refresh=False))
    ctx = FakeChannel()
    await command(bot, "servers")(ctx)
    assert [len(e.fields) for e in ctx.sent] == [25, 5]


async def test_track_on_stores_lowercase_key_and_saves_to_disk(make_cache, make_bot):
    bot, tracked, track_file = make_bot(make_cache(), channel_id=42)
    ctx = FakeChannel()
    await command(bot, "track")(ctx, "on", "MAIN")
    assert tracked == {"main": 42}
    with open(track_file) as f:
        assert json.load(f) == {"main": 42}
    assert "Now tracking `main`" in ctx.sent[0]


async def test_track_on_unknown_server_changes_nothing(make_cache, make_bot):
    bot, tracked, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "track")(ctx, "on", "nope")
    assert tracked == {}
    assert "Unknown server" in ctx.sent[0]


async def test_track_off_stops_tracking(make_cache, make_bot):
    bot, tracked, _ = make_bot(make_cache())
    tracked["main"] = 42
    ctx = FakeChannel()
    await command(bot, "track")(ctx, "off", "Main")
    assert tracked == {}
    assert "Stopped tracking" in ctx.sent[0]


async def test_track_off_can_remove_a_server_no_longer_in_config(make_cache, make_bot):
    bot, tracked, _ = make_bot(make_cache())
    tracked["gone"] = 1
    await command(bot, "track")(FakeChannel(), "off", "gone")
    assert tracked == {}


async def test_track_off_when_not_tracked_says_so(make_cache, make_bot):
    bot, _, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "track")(ctx, "off", "main")
    assert "is not currently being tracked" in ctx.sent[0]


async def test_track_rejects_an_invalid_mode(make_cache, make_bot):
    bot, tracked, _ = make_bot(make_cache())
    ctx = FakeChannel()
    await command(bot, "track")(ctx, "maybe", "main")
    assert tracked == {}
    assert "Usage" in ctx.sent[0]
