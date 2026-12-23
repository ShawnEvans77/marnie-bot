'''Draws pictures in the terminal out of half blocks. Each character holds two pixels: the text color
is the top one and the background color is the bottom one.'''

from collections import Counter
from io import BytesIO
from PIL import Image
from rich.color import Color
from rich.style import Style
from rich.text import Text

VISIBLE = 128  # pixels more see-through than this are left empty
EMPTY = (0, 0, 0, 0)
STAYS_SHARP = 0.7  # shrinking further than this loses small things like eyes, unless colors are blended


def shrink_sharp(image: Image.Image, width: int, height: int) -> Image.Image:
    '''Shrinks pixel art a little without blurring it: each new pixel takes the color that covers most of it.'''

    pixels = image.load()
    small = Image.new("RGBA", (width, height))
    across, down = image.width / width, image.height / height

    def covered(number: int, step: float, limit: int) -> list[tuple[int, float]]:
        start, end = number * step, (number + 1) * step
        return [(old, min(end, old + 1) - max(start, old)) for old in range(int(start), limit) if old < end]

    for y in range(height):
        for x in range(width):
            colors = Counter()
            for old_y, tall in covered(y, down, image.height):
                for old_x, wide in covered(x, across, image.width):
                    color = pixels[old_x, old_y]
                    colors[color if color[3] >= VISIBLE else EMPTY] += tall * wide
            small.putpixel((x, y), colors.most_common(1)[0][0])
    return small


def shrink(picture: bytes, columns: int, rows: int) -> Image.Image:
    '''Cuts off a picture's empty edges and shrinks it to fit. Small pictures keep their real size.'''

    image = Image.open(BytesIO(picture)).convert("RGBA")
    if bounds := image.getchannel("A").getbbox():
        image = image.crop(bounds)

    scale = min(columns / image.width, rows * 2 / image.height, 1)
    if scale == 1:
        return image

    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    if scale >= STAYS_SHARP: return shrink_sharp(image, *size)
    return image.resize(size, Image.Resampling.LANCZOS)


def draw(picture: bytes, columns: int, rows: int) -> Text:
    '''Draws a PNG that is at most this many characters wide and tall. Raises OSError if it isn't a picture.'''

    image = shrink(picture, columns, rows)
    pixels = image.load()

    def color(x: int, y: int) -> Color | None:
        if y >= image.height or pixels[x, y][3] < VISIBLE:
            return None
        return Color.from_rgb(*pixels[x, y][:3])

    lines = []
    for y in range(0, image.height, 2):
        line = Text(no_wrap=True, end="")
        for x in range(image.width):
            top, bottom = color(x, y), color(x, y + 1)
            if top and bottom:
                line.append("▀", Style(color=top, bgcolor=bottom))
            elif top:
                line.append("▀", Style(color=top))
            elif bottom:
                line.append("▄", Style(color=bottom))
            else:
                line.append(" ")
        lines.append(line)

    return Text("\n", no_wrap=True).join(lines)
