'''Turns the words in Marnie's help menu into plain data for her website.'''

from ..constants.output import help as h
import re


def command_list(prefix: str) -> dict:
    '''Every help page with its commands, their descriptions, and at least one example of each.'''

    return {
        "prefix": prefix,
        "groups": [
            {
                "title": page["title"],
                "blurb": page["blurb"],
                "commands": [describe(prefix, usage, text) for _, usage, text in page["commands"]],
            }
            for page in h.pages
        ],
    }


def describe(prefix: str, usage: str, description: str) -> dict:
    name, _, arguments = usage.partition(" ")

    return {
        "name": name,
        "arguments": arguments,
        "description": description,
        "examples": examples(prefix, name, arguments, description),
    }


def examples(prefix: str, name: str, arguments: str, description: str) -> list[str]:
    '''The examples written in the description, or else the ones in help.examples. A command that
    takes no arguments is its own example.'''

    in_description = [text for text in re.findall(r"``(.+?)``", description) if text.startswith(f"{prefix}{name} ")]
    if in_description:
        return in_description

    if name in h.examples:
        return [f"{prefix}{example}" for example in h.examples[name]]

    return [f"{prefix}{name}"]


def count_commands() -> int:
    '''How many commands the help menu lists, plus !help itself.'''

    return sum(len(page["commands"]) for page in h.pages) + 1
