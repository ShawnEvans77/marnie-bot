'''Gets the images people post ready for Claude.'''

from ..constants.api import claude
from io import BytesIO
from PIL import Image, ImageOps

# The kinds of images Claude can see, as Discord names them and as Pillow does.
TYPES = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP", "image/gif": "GIF"}

# Goes behind see-through images. Black text and white text both show up on it.
BACKGROUND = "#808080"

TOO_BIG = "that image is too big for me to open... try a smaller one?"
BROKEN = "i couldn't open that image... is it broken?"


class ImageError(Exception):
    '''An image that can't be used. Its text is what Marnie says about it.'''


def images_in(message) -> list:
    '''The images attached to a message, or to one it forwards, that Claude can see.'''

    return [
        attachment for part in (message, *getattr(message, "message_snapshots", ()))
        for attachment in getattr(part, "attachments", ())
        if (attachment.content_type or "").partition(";")[0] in TYPES
    ]


def shrunk_size(width: int, height: int) -> tuple[int, int]:
    '''The size to send an image at. A very long one stays bigger, so its text is still readable.'''

    long, short = max(width, height), min(width, height)
    scale = max(claude.image_long_side / long, claude.image_short_side / short)
    scale = min(scale, claude.image_max_side / long, 1)
    return max(1, round(width * scale)), max(1, round(height * scale))


def shrink(data: bytes) -> bytes:
    '''Makes an image small enough to be cheap, as a PNG. Only the first frame of a GIF is kept.
    Raises an ImageError if the image is too big or can't be read.'''

    try:
        with Image.open(BytesIO(data), formats=tuple(TYPES.values())) as image:
            return draw_small(image)
    except Image.DecompressionBombError as error:
        raise ImageError(TOO_BIG) from error
    except Exception as error:  # A broken file can raise almost anything.
        raise ImageError(BROKEN) from error


def draw_small(image: Image.Image) -> bytes:
    size = shrunk_size(*image.size)

    # A JPEG can be read at a fraction of its size, so big phone photos fit in memory. Nothing else can.
    full_pixels = image.width * image.height
    image.draft(None, (size[0] * 2, size[1] * 2))
    if full_pixels > claude.image_max_jpeg_pixels or image.width * image.height > claude.image_max_pixels:
        raise Image.DecompressionBombError

    mode = "RGBA" if image.has_transparency_data else "RGB"
    if image.mode != mode:
        image = image.convert(mode)
    image = image.resize(size, Image.Resampling.LANCZOS)

    # Phones save photos sideways with a note on how to turn them, which Claude never sees.
    image = ImageOps.exif_transpose(image)

    if mode == "RGBA":
        see_through, image = image, Image.new("RGB", image.size, BACKGROUND)
        image.paste(see_through, mask=see_through)

    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
