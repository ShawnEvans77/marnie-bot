'''Writes the data the website is built with, using the bot's own code.

    py -m scripts.build_web_data

commands.json is the command list, so the site can show it before any bot answers.
replies.json holds Marnie's real replies for her own team, for the "try a command" section.'''

from pathlib import Path
from src.constants.getters import get_objs
from src.constants.output import command
from src.utils.command_list import command_list
import json

folder = Path(__file__).parents[1] / "web" / "src" / "data"
team = ("morpeko", "grimmsnarl", "obstagoon", "toxicroak", "scrafty", "liepard")


def write(name: str, data):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {name}")


def main():
    write("commands.json", command_list(command.prefix))
    write("replies.json", [
        {"name": name, "dt": get_objs.fetcher.dt(name), "weak": get_objs.weaker.weak(name),
         "shiny": get_objs.fetcher.sprite(name, True)[0]}
        for name in team
    ])


if __name__ == "__main__":
    main()
