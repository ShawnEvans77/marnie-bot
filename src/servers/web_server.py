'''Marnie's Flask server: a health check and a small read-only API for her website.

It runs in its own thread next to the bot. Routes only read values the bot already holds in memory.
They never call Discord, await the bot's coroutines, or return the names of servers or people.'''

from ..constants.output import command
from ..utils.command_list import command_list, count_commands
from flask import Flask, jsonify
from flask_cors import CORS
from threading import Thread
import datetime, math, os

port = 8080

# Discord drops and resumes connections all the time, so a short gap is not an outage.
disconnect_grace_seconds = 60
startup_grace_seconds = 180


def web_origins() -> list[str]:
    '''The websites allowed to read the API, from WEB_ORIGINS (split by commas). A * is ignored.'''

    origins = (origin.strip().rstrip("/") for origin in os.getenv("WEB_ORIGINS", "").split(","))
    return [origin for origin in origins if origin and "*" not in origin]


def seconds_since(moment: datetime.datetime) -> float:
    return (datetime.datetime.now(datetime.UTC) - moment).total_seconds()


def get_state(bot) -> str:
    '''Returns online, starting, or unreachable. Unreachable means this server is running, but the
    bot can't log in to Discord or stay connected to it.'''

    # discord.py closes the bot when a login fails, for example when Discord blocks this server's ip.
    if bot.is_closed():
        return "unreachable"

    status = bot.get_cog("Status")
    if status is not None and status.disconnected_at is not None:
        if seconds_since(status.disconnected_at) > disconnect_grace_seconds:
            return "unreachable"

    if bot.is_ready():
        return "online"

    utility = bot.get_cog("Utility")
    if utility is not None and seconds_since(utility.started_at) > startup_grace_seconds:
        return "unreachable"

    return "starting"


def get_status(bot) -> dict:
    '''Everything the website's status panel shows. Totals only.'''

    utility = bot.get_cog("Utility")
    status = bot.get_cog("Status")
    started_at = utility.started_at if utility is not None else None
    guilds = list(bot.guilds)
    latency = bot.latency

    return {
        "state": get_state(bot),
        "name": bot.user.name if bot.user is not None else None,
        "avatar_url": bot.user.display_avatar.with_size(128).url if bot.user is not None else None,
        "latency_ms": round(latency * 1000) if math.isfinite(latency) else None,
        "guild_count": len(guilds),
        "member_count": sum(guild.member_count or 0 for guild in guilds),
        "started_at": started_at.isoformat() if started_at is not None else None,
        "uptime_seconds": int(seconds_since(started_at)) if started_at is not None else None,
        "command_count": count_commands(),
        "commands_run": status.commands_run if status is not None else 0,
        "version": os.getenv("RENDER_GIT_COMMIT", "")[:7] or None,
    }


def create_app(bot) -> Flask:
    '''Builds the Flask app around a bot.'''

    app = Flask(__name__)
    origins = web_origins()
    commands = command_list(command.prefix)

    if origins:
        CORS(app, resources={r"/api/*": {"origins": origins}}, methods=["GET"])

    @app.get("/")
    def home():
        return jsonify(
            message="this is marnie's flask server! <3",
            website=origins[0] if origins else None,
            endpoints=["/health", "/api/status", "/api/commands"],
        )

    @app.get("/health")
    def health():
        state = get_state(bot)
        response = jsonify(ok=state == "online", state=state)
        response.headers["Cache-Control"] = "no-store"
        return response, 200 if state == "online" else 503

    @app.get("/api/status")
    def status():
        response = jsonify(get_status(bot))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/commands")
    def list_commands():
        response = jsonify(commands)
        response.headers["Cache-Control"] = "public, max-age=300"
        return response

    return app


def run(app: Flask):
    from waitress import serve
    serve(app, host="0.0.0.0", port=port)


def keep_alive(bot) -> Thread:
    '''Starts the web server in its own thread and returns the thread. It ends when the program does,
    so Marnie.start() waits for it when the bot fails to log in.'''

    t = Thread(target=run, args=(create_app(bot),), daemon=True)
    t.start()
    return t
