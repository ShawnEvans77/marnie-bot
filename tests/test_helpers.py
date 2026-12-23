from types import SimpleNamespace

import pytest

from src.bot.helpers import find_member, find_user


def person(user_id: int, name: str):
    return SimpleNamespace(id=user_id, name=name, display_name=name.title(), global_name=None)


ASH, GARY = person(123, "ash"), person(456, "gary")
GUILD = SimpleNamespace(members=[ASH, GARY])


@pytest.mark.parametrize("query, expected", [
    ("<@456>", GARY),
    ("<@!456>", GARY),
    (" <@456> ", GARY),
    ("<@789>", None),
    ("gary", GARY),
    ("@gary", GARY),
    ("gar", GARY),
    ("@", None),
    ("brock", None),
])
def test_people_are_found_by_ping_or_name(query, expected):
    assert find_member(GUILD, query) is expected
    assert find_user([ASH, GARY], query) is expected
