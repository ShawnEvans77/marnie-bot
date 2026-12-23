'''Mochi, the REPL's own mascot: a round, squishy little guy with pink ears and a big smile.

One letter is one pixel, and "." is see-through. Two rows of pixels make one line of text.'''

from rich.text import Text

COLORS = {
    "w": "#fff6ee",  # cream
    "v": "#f0d9d2",  # shade
    "p": "#ffb3cb",  # ears
    "e": "#3b2a3f",  # eyes
    "m": "#b0607a",  # mouth, softer than the eyes so they don't blend together
    "c": "#ff9dbd",  # cheeks
    "z": "#ffb3d1",  # snores
    "r": "#ff5c93",  # tongue
}

BODY = (
    "...ww......ww...",
    "..wppw....wppw..",
    "..wppw....wppw..",
    "...wwwwwwwwww...",
    "..wwwwwwwwwwww..",
    ".wwwwwwwwwwwwww.",
    ".wwwwwwwwwwwwww.",
    ".wwwwwwwwwwwwww.",
    ".wwwwwwwwwwwwwv.",
    ".wwwwwwwwwwwwvv.",
    "..wwwwwwwwwwvv..",
    "...vv......vv...",
)

# Each face starts at this row of the body.
FACE_ROW = 5
FACES = {
    "awake": ("...e........e...", "...e........e...", "..cc..mmmm..cc..", ".......rr......."),
    "asleep": ("", "..eee......eee..", "..cc...mm...cc.."),
}

# The size of the whole picture. Mochi is at the bottom in the middle, with room for the snores.
WIDTH = 28
HEIGHT = 14
LEFT = 6
BREATH_ROW = 4  # the row that disappears when Mochi breathes out

SNORE = ("zzzz", "..z.", ".z..", "zzzz")


def stamp(rows: list[list[str]], picture, top: int, left: int):
    '''Puts a small picture on top of a bigger one. Anything outside the edges is left out.'''

    for y, line in enumerate(picture, start=top):
        for x, letter in enumerate(line, start=left):
            if letter != "." and 0 <= y < len(rows) and 0 <= x < len(rows[y]): rows[y][x] = letter


def pose(face: str, squashed: bool = False) -> list[list[str]]:
    mochi = [list(row) for row in BODY]
    stamp(mochi, FACES[face], FACE_ROW, 0)
    if squashed: del mochi[BREATH_ROW]

    canvas = [["."] * WIDTH for _ in range(HEIGHT)]
    stamp(canvas, mochi, HEIGHT - len(mochi), LEFT)
    return canvas


def sleeping(seconds: float) -> list[str]:
    '''Mochi breathing slowly, with a z floating up.'''

    canvas = pose("asleep", squashed=int(seconds / 0.6) % 2 == 1)
    drift = int(seconds / 0.3) % 5
    stamp(canvas, SNORE, 4 - drift, WIDTH - 4 - drift % 2)
    return ["".join(row) for row in canvas]


def portrait() -> list[str]:
    '''Mochi awake and still.'''

    return ["".join(row) for row in pose("awake")]


def draw(rows: list[str]) -> Text:
    picture = Text(no_wrap=True)
    for number in range(0, len(rows), 2):
        if number: picture.append("\n")
        for top, bottom in zip(rows[number], rows[number + 1]):
            top, bottom = COLORS.get(top), COLORS.get(bottom)
            if top and bottom: picture.append("▀", f"{top} on {bottom}")
            elif top: picture.append("▀", top)
            elif bottom: picture.append("▄", bottom)
            else: picture.append(" ")
    return picture
