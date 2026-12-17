"""Plain helpers shared by the test modules."""
from types import SimpleNamespace

DEFAULT_SERVERS = {
    "main": {"host": "mc.example.com", "port": 25565},
    "creative": {"host": "cr.example.com", "port": 25566},
}


def make_status(
    online=2,
    max_players=20,
    sample=("Steve", "Alex"),
    motd=" Hello ",
    icon="data:image/png;base64,AAAA",
    latency=12.345,
):
    """Mimic the object that JavaServer(...).status() returns."""
    return SimpleNamespace(
        motd=SimpleNamespace(to_plain=lambda: motd),
        icon=icon,
        players=SimpleNamespace(
            online=online,
            max=max_players,
            sample=None if sample is None else [SimpleNamespace(name=n) for n in sample],
        ),
        latency=latency,
    )


class FakeChannel:
    """Stands in for a Discord channel or command context and records what was sent."""

    def __init__(self):
        self.sent = []

    async def send(self, content=None, embed=None):
        self.sent.append(embed if embed is not None else content)

    @property
    def titles(self):
        return [e.title for e in self.sent]
