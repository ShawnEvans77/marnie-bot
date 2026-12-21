import asyncio
import datetime
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.constants.output import help as h
from src.servers import web_server
from src.utils.command_list import command_list

SITE = "https://marnie.example"


class FakeBot:
    '''A logged in bot whose servers and members have names that must never reach the website.'''

    def __init__(self, cogs=None, ready=True, closed=False, latency=0.0421):
        self.ready, self.closed, self.latency = ready, closed, latency
        self.cogs = cogs or {}
        self.user = SimpleNamespace(name="Marnie", id=1, display_avatar=SimpleNamespace(with_size=lambda size: SimpleNamespace(url="https://cdn.example/a.png")))
        self.guilds = [
            SimpleNamespace(name="secret-server", id=111222333, member_count=15, members=[SimpleNamespace(name="secret-user", id=444555666)]),
            SimpleNamespace(name="other-server", id=777888999, member_count=None, members=[]),
        ]

    def is_ready(self):
        return self.ready

    def is_closed(self):
        return self.closed

    def get_cog(self, name):
        return self.cogs.get(name)


def ago(seconds):
    return datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=seconds)


def cogs(started=100, disconnected=None):
    return {
        "Utility": SimpleNamespace(started_at=ago(started)),
        "Status": SimpleNamespace(commands_run=7, disconnected_at=None if disconnected is None else ago(disconnected)),
    }


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("WEB_ORIGINS", f"{SITE}/, http://localhost:5173")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0123456789abcdef")
    return lambda bot: web_server.create_app(bot).test_client()


def test_status_has_every_field(client):
    status = client(FakeBot(cogs())).get("/api/status").get_json()
    started_at = datetime.datetime.fromisoformat(status.pop("started_at"))

    assert status.pop("uptime_seconds") in (100, 101)
    assert started_at.tzinfo is not None
    assert status == {
        "state": "online",
        "name": "Marnie",
        "avatar_url": "https://cdn.example/a.png",
        "latency_ms": 42,
        "guild_count": 2,
        "member_count": 15,
        "command_count": sum(len(page["commands"]) for page in h.pages) + 1,
        "commands_run": 7,
        "version": "0123456",
    }


@pytest.mark.parametrize("bot, state, code", [
    (FakeBot(cogs()), "online", 200),
    (FakeBot(cogs(disconnected=5)), "online", 200),
    (FakeBot(cogs(disconnected=300)), "unreachable", 503),
    (FakeBot(cogs(started=5), ready=False), "starting", 503),
    (FakeBot(ready=False), "starting", 503),
    (FakeBot(cogs(started=9999), ready=False), "unreachable", 503),
    (FakeBot(ready=False, closed=True), "unreachable", 503),
    (FakeBot(cogs(), closed=True), "unreachable", 503),
])
def test_health_knows_whether_the_bot_works(client, bot, state, code):
    web = client(bot)
    health = web.get("/health")

    assert health.status_code == code
    assert health.get_json() == {"ok": code == 200, "state": state}
    assert web.head("/health").status_code == code

    # The status route still answers 200, so the website can say what is wrong.
    status = web.get("/api/status")
    assert (status.status_code, status.get_json()["state"]) == (200, state)


@pytest.mark.parametrize("latency", [float("nan"), float("inf")])
def test_status_before_the_first_login(client, latency):
    bot = FakeBot(ready=False, latency=latency)
    bot.user, bot.guilds = None, []
    response = client(bot).get("/api/status")
    status = json.loads(response.data, parse_constant=lambda value: pytest.fail(f"{value} is not valid json"))

    assert status["state"] == "starting"
    assert [status[key] for key in ("name", "avatar_url", "latency_ms", "started_at", "uptime_seconds")] == [None] * 5


def test_no_route_leaks_names_or_ids(client):
    web = client(FakeBot(cogs()))

    for route in ("/", "/health", "/api/status", "/api/commands"):
        body = web.get(route).get_data(as_text=True)
        for secret in ("secret-server", "secret-user", "other-server", "111222333", "444555666", "777888999"):
            assert secret not in body


def test_routes_are_read_only(client):
    web = client(FakeBot(cogs()))

    for route in ("/", "/health", "/api/status", "/api/commands"):
        assert web.post(route).status_code == 405


def test_home_still_answers(client):
    home = client(FakeBot(ready=False)).get("/")

    assert home.status_code == 200
    assert home.get_json()["website"] == SITE


def test_only_listed_origins_can_read_the_api(client):
    web = client(FakeBot(cogs()))
    allowed = lambda origin: web.get("/api/status", headers={"Origin": origin}).headers.get("Access-Control-Allow-Origin")

    assert allowed(SITE) == SITE
    assert allowed("http://localhost:5173") == "http://localhost:5173"
    assert allowed("https://evil.example") is None


@pytest.mark.parametrize("value", ["", "*", " , "])
def test_cors_is_closed_without_real_origins(monkeypatch, value):
    monkeypatch.setenv("WEB_ORIGINS", value)
    response = web_server.create_app(FakeBot()).test_client().get("/api/status", headers={"Origin": SITE})

    assert "Access-Control-Allow-Origin" not in response.headers


def test_commands_match_the_help_menu(client):
    data = client(FakeBot()).get("/api/commands").get_json()
    documented = [usage for page in h.pages for _, usage, _ in page["commands"]]
    listed = [entry for group in data["groups"] for entry in group["commands"]]

    assert [f"{entry['name']} {entry['arguments']}".strip() for entry in listed] == documented
    assert all(entry["examples"] for entry in listed)
    assert all(example.startswith(f"!{entry['name']}") for entry in listed for example in entry["examples"])
    assert next(entry for entry in listed if entry["name"] == "dt")["examples"] == ["!dt morpeko", "!dt 877"]


def test_extra_examples_belong_to_real_commands():
    names = {usage.split(" ")[0] for page in h.pages for _, usage, _ in page["commands"]}

    assert set(h.examples) <= names
    assert all(example.split(" ")[0] == name for name, group in h.examples.items() for example in group)


def test_the_websites_copy_of_the_commands_is_current():
    copy = Path(__file__).parents[1] / "web" / "src" / "data" / "commands.json"

    assert json.loads(copy.read_text(encoding="utf-8")) == command_list("!"), "run py -m scripts.build_web_data"


def test_status_cog_counts_commands_and_outages(marnie):
    async def scenario():
        status = marnie.bot.get_cog("Status")
        await status.on_command(None)
        await status.on_command(None)
        assert status.commands_run == 2

        await status.on_disconnect()
        first = status.disconnected_at
        await status.on_disconnect()
        assert first is not None and status.disconnected_at is first

        await status.on_resumed()
        assert status.disconnected_at is None

    asyncio.run(scenario())


def test_routes_work_with_a_real_bot(marnie, client):
    status = client(marnie.bot).get("/api/status").get_json()

    assert (status["state"], status["guild_count"], status["commands_run"]) == ("starting", 0, 0)
    assert status["started_at"] == marnie.bot.get_cog("Utility").started_at.isoformat()
