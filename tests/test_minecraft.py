import time
from types import SimpleNamespace

import pytest

import minecraft
from helpers import make_status
from minecraft import StatusCache, clean_icon, player_image_url, query_server


def test_online_server_is_normalised(fake_java):
    fake_java(status=make_status())
    assert query_server("mc.example.com", 25565) == {
        "online": True,
        "motd": "Hello",
        "icon": "AAAA",
        "players": {"online": 2, "max": 20, "list": ["Steve", "Alex"]},
        "latency_ms": 12.35,
    }


def test_missing_player_sample_gives_empty_list(fake_java):
    fake_java(status=make_status(sample=None))
    assert query_server("h", 1)["players"]["list"] == []


def test_missing_icon_is_none(fake_java):
    fake_java(status=make_status(icon=None))
    assert query_server("h", 1)["icon"] is None


@pytest.mark.parametrize(
    "error",
    [OSError("refused"), TimeoutError("too slow"), ValueError("bad packet")],
)
def test_any_failure_is_reported_as_offline(fake_java, error):
    fake_java(error=error)
    assert query_server("h", 1) == {"online": False}


def test_query_timeout_is_passed_to_mcstatus(monkeypatch):
    seen = {}

    def factory(host, port, timeout):
        seen["timeout"] = timeout
        return SimpleNamespace(status=lambda: make_status())

    monkeypatch.setattr(minecraft, "JavaServer", factory)
    query_server("h", 1)
    assert seen["timeout"] == minecraft.QUERY_TIMEOUT


@pytest.mark.parametrize(
    "icon, expected",
    [
        ("data:image/png;base64,iVBOR==", "iVBOR=="),
        ("iVBORw0KGgo=", "iVBORw0KGgo="),
        (None, None),
        ("", None),
        ("<script>alert(1)</script>", None),
        ("not base64!", None),
    ],
)
def test_clean_icon(icon, expected):
    assert clean_icon(icon) == expected


def test_player_name_is_url_encoded():
    assert player_image_url("Ste ve", "helm", 32) == "https://minotar.net/helm/Ste%20ve/32"


def test_slashes_in_player_name_cannot_change_the_path():
    assert player_image_url("../x", "helm", 32) == "https://minotar.net/helm/..%2Fx/32"


def test_names_and_case_insensitive_resolve(make_cache):
    cache = make_cache(refresh=False)
    assert cache.names == ["main", "creative"]
    assert cache.resolve("MAIN") == "main"
    assert cache.resolve("nope") is None


def test_get_returns_none_before_first_refresh(make_cache):
    assert make_cache(refresh=False).get("main") is None


def test_refresh_stores_results_with_a_timestamp(make_cache):
    data = make_cache().get("main")
    assert data["online"] is True
    assert "checked_at" in data


def test_one_offline_server_does_not_affect_the_others(monkeypatch):
    def factory(host, port, timeout):
        def get_status():
            if host == "down.example.com":
                raise OSError("refused")
            return make_status()

        return SimpleNamespace(status=get_status)

    monkeypatch.setattr(minecraft, "JavaServer", factory)
    cache = StatusCache(
        {
            "up": {"host": "up.example.com", "port": 1},
            "down": {"host": "down.example.com", "port": 1},
        }
    )
    cache.refresh()
    assert cache.get("up")["online"] is True
    assert cache.get("down")["online"] is False


def test_start_refreshes_in_the_background(make_cache):
    cache = make_cache(refresh=False)
    cache.start(interval=3600)
    deadline = time.time() + 5
    while cache.get("main") is None and time.time() < deadline:
        time.sleep(0.01)
    assert cache.get("main") is not None
