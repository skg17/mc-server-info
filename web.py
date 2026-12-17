"""HTTP endpoints and the dashboard / widget pages."""
from flask import Flask, jsonify, render_template_string, request
from waitress import serve

from minecraft import player_image_url

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ 'Minecraft Widget' if widget else 'Minecraft Dashboard' }}</title>
<meta http-equiv="refresh" content="120">
<style>
  body {
    margin: 0;
    font-family: system-ui, sans-serif;
    background: #1e1e2e;
    color: #fff;
    padding: {{ '1rem' if widget else '2rem' }};
  }
  h2 { margin-bottom: 1rem; }
  .grid {
    display: grid;
    gap: {{ '1rem' if widget else '1.5rem' }};
    grid-template-columns: {{ '1fr' if widget else 'repeat(auto-fit, minmax(380px, 1fr))' }};
  }
  .card {
    background: #2a2a3c;
    border-radius: 1rem;
    padding: 1rem;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    box-shadow: 0 0 10px rgba(0,0,0,0.4);
  }
  .left { flex: 1; }
  .right { text-align: right; margin-left: 1rem; min-width: {{ '100px' if widget else '120px' }}; }
  .right img { border-radius: 0.25rem; margin-bottom: 4px; }
  .player-name { font-size: 0.85rem; opacity: 0.8; }
</style>
</head>
<body>
{% if not widget %}<h2>Minecraft Server Dashboard</h2>{% endif %}
<div class="grid">
{% for s in servers %}
  <div class="card">
    <div class="left">
      {% if s.icon %}
        <img src="data:image/png;base64,{{ s.icon }}" width="{{ 32 if widget else 48 }}" height="{{ 32 if widget else 48 }}">
      {% endif %}
      <h3 style="margin: 0;">{{ s.name }} {% if s.online %}🟢{% elif s.online is none %}⚪{% else %}🔴{% endif %}</h3>
      {% if s.online %}
        <p><strong>MOTD:</strong> {{ s.motd }}</p>
        <p><strong>Players:</strong> {{ s.players }}</p>
        <p><strong>Ping:</strong> {{ s.latency }} ms</p>
      {% elif s.online is none %}
        <p><em>Checking…</em></p>
      {% else %}
        <p style="color: red;">Offline</p>
      {% endif %}
    </div>
    {% if s.online and s.player_list %}
      <div class="right">
        {% for p in s.player_list %}
          <img src="{{ p.avatar }}" width="32" height="32" alt="{{ p.name }}" title="{{ p.name }}">
          <div class="player-name">{{ p.name }}</div>
        {% endfor %}
      </div>
    {% endif %}
  </div>
{% endfor %}
</div>
</body>
</html>
"""


def _card(name, data):
    """Shape one cached status for the dashboard template."""
    if data is None:
        return {"name": name, "online": None}
    if not data["online"]:
        return {"name": name, "online": False}
    players = data["players"]
    return {
        "name": name,
        "online": True,
        "motd": data["motd"],
        "icon": data["icon"],
        "latency": data["latency_ms"],
        "players": f"{players['online']}/{players['max']}",
        "player_list": [
            {"name": p, "avatar": player_image_url(p, "helm", 32)} for p in players["list"]
        ],
    }


def create_app(cache):
    app = Flask(__name__)

    @app.route("/status")
    def server_status():
        requested = request.args.get("server")
        if not requested:
            return jsonify({"error": "Missing 'server' query parameter"}), 400

        name = cache.resolve(requested)
        if name is None:
            return jsonify({"online": False, "name": requested, "error": "Unknown server"})

        data = cache.get(name)
        if data is None:
            return jsonify({"online": False, "name": name, "error": "Not checked yet"}), 503

        payload = {"name": name, "online": data["online"], "checked_at": data["checked_at"]}
        if data["online"]:
            payload.update(
                motd=data["motd"],
                players=data["players"],
                latency_ms=data["latency_ms"],
                icon=data["icon"],
            )
        else:
            payload["error"] = "Server unreachable"
        return jsonify(payload)

    @app.route("/servers")
    def list_servers():
        return jsonify(cache.names)

    def render(widget):
        cards = [_card(name, cache.get(name)) for name in cache.names]
        return render_template_string(PAGE, servers=cards, widget=widget)

    @app.route("/")
    def dashboard():
        return render(widget=False)

    @app.route("/widget")
    def widget():
        return render(widget=True)

    return app


def run(cache, port):
    """Serve the app with waitress (a production WSGI server). Blocks."""
    serve(create_app(cache), host="0.0.0.0", port=port, threads=4)
