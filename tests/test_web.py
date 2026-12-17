import pytest

import web
from helpers import make_status


@pytest.fixture
def client(make_cache):
    return web.create_app(make_cache()).test_client()


def test_status_returns_normalised_data(client):
    body = client.get("/status?server=main").get_json()
    assert body["online"] is True
    assert body["name"] == "main"
    assert body["players"] == {"online": 2, "max": 20, "list": ["Steve", "Alex"]}
    assert body["latency_ms"] == 12.35
    assert body["icon"] == "AAAA"
    assert "checked_at" in body


def test_status_resolves_the_name_case_insensitively(client):
    assert client.get("/status?server=MAIN").get_json()["name"] == "main"


def test_status_without_parameter_is_400(client):
    assert client.get("/status").status_code == 400


def test_status_for_unknown_server_stays_200_and_offline(client):
    response = client.get("/status?server=nope")
    assert response.status_code == 200
    assert response.get_json()["online"] is False
    assert response.get_json()["error"] == "Unknown server"


def test_status_error_text_does_not_leak_internal_details(make_cache):
    cache = make_cache(error=OSError("secret-host.internal:25565 refused"))
    response = web.create_app(cache).test_client().get("/status?server=main")
    body = response.get_json()
    assert body["online"] is False
    assert body["error"] == "Server unreachable"
    assert "secret" not in response.get_data(as_text=True)


def test_status_before_first_check_is_503(make_cache):
    client = web.create_app(make_cache(refresh=False)).test_client()
    assert client.get("/status?server=main").status_code == 503


def test_servers_lists_configured_names(client):
    assert client.get("/servers").get_json() == ["main", "creative"]


@pytest.mark.parametrize(
    "path, title",
    [("/", "Minecraft Dashboard"), ("/widget", "Minecraft Widget")],
)
def test_pages_render(client, path, title):
    response = client.get(path)
    assert response.status_code == 200
    assert title in response.get_data(as_text=True)


def test_motd_html_is_escaped(make_cache):
    cache = make_cache(status=make_status(motd="<script>alert(1)</script>"))
    html = web.create_app(cache).test_client().get("/widget").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_player_names_get_avatar_urls(client):
    html = client.get("/widget").get_data(as_text=True)
    assert "https://minotar.net/helm/Steve/32" in html


def test_malformed_icon_is_not_rendered(make_cache):
    cache = make_cache(status=make_status(icon="<x>"))
    html = web.create_app(cache).test_client().get("/").get_data(as_text=True)
    assert "data:image/png;base64," not in html


def test_offline_server_is_shown_as_offline(make_cache):
    cache = make_cache(error=OSError("refused"))
    html = web.create_app(cache).test_client().get("/").get_data(as_text=True)
    assert "Offline" in html


def test_unchecked_server_is_shown_as_checking(make_cache):
    cache = make_cache(refresh=False)
    html = web.create_app(cache).test_client().get("/").get_data(as_text=True)
    assert "Checking" in html
