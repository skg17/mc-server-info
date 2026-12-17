"""Shared fixtures."""
from types import SimpleNamespace

import pytest

import minecraft
from helpers import DEFAULT_SERVERS, make_status
from minecraft import StatusCache


@pytest.fixture
def fake_java(monkeypatch):
    """Replace mcstatus.JavaServer so no test touches the network.

    Call the returned function to choose what the fake reports, e.g.
    fake_java(status=make_status(online=5)) or fake_java(error=OSError("refused")).
    """

    def install(status=None, error=None):
        def factory(host, port, timeout):
            def get_status():
                if error is not None:
                    raise error
                return status if status is not None else make_status()

            return SimpleNamespace(status=get_status)

        monkeypatch.setattr(minecraft, "JavaServer", factory)

    install()
    return install


@pytest.fixture
def make_cache(fake_java):
    """Build a StatusCache over the fake. Pass refresh=False to leave it unchecked."""

    def factory(servers=None, status=None, error=None, refresh=True):
        fake_java(status=status, error=error)
        cache = StatusCache(DEFAULT_SERVERS if servers is None else servers)
        if refresh:
            cache.refresh()
        return cache

    return factory
