import pytest

from config import load_channel_id, load_servers_from_env


def test_parses_host_and_port():
    assert load_servers_from_env({"SERVER_main": "example.com:25565"}) == {
        "main": {"host": "example.com", "port": 25565}
    }


def test_server_name_keeps_its_case():
    assert list(load_servers_from_env({"SERVER_MyServer": "a.com:1"})) == ["MyServer"]


def test_ipv6_host_keeps_its_brackets():
    assert load_servers_from_env({"SERVER_v6": "[::1]:25565"})["v6"] == {
        "host": "[::1]",
        "port": 25565,
    }


@pytest.mark.parametrize("port", [1, 65535])
def test_port_boundaries_are_accepted(port):
    assert load_servers_from_env({"SERVER_x": f"a.com:{port}"})["x"]["port"] == port


@pytest.mark.parametrize(
    "value",
    ["nohost", ":25565", "a.com:", "a.com:abc", "a.com:0", "a.com:65536"],
)
def test_malformed_values_are_skipped(value):
    assert load_servers_from_env({"SERVER_x": value}) == {}


def test_empty_server_name_is_skipped():
    assert load_servers_from_env({"SERVER_": "a.com:1"}) == {}


def test_unrelated_variables_are_ignored():
    assert load_servers_from_env({"DISCORD_TOKEN": "x", "SERVERS": "a.com:1"}) == {}


def test_reads_os_environ_when_no_mapping_given(monkeypatch):
    monkeypatch.setenv("SERVER_envtest", "a.com:1")
    assert "envtest" in load_servers_from_env()


def test_channel_id_is_parsed():
    assert load_channel_id("123456") == 123456


@pytest.mark.parametrize("value", [None, "", "your_channel_id"])
def test_bad_channel_id_exits_with_a_clear_message(value):
    with pytest.raises(SystemExit, match="CHANNEL_ID"):
        load_channel_id(value)
