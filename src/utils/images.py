'''Gets the images people post ready for Claude.'''

from ..constants.api import claude
from .previews import link_embeds
from dataclasses import dataclass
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


@dataclass(frozen=True)
class LinkedImage:
    '''The picture in a link's preview, like the photo of an X post.

    url is Discord's own copy. The original is never downloaded, because anyone could post a link that makes
    the server contact an address they chose.'''

    url: str
    width: int = 0
    height: int = 0
    size = 0  # In bytes, like an attachment's. Discord doesn't say it for a link.

    @property
    def id(self) -> str:
        return self.url


class ProfilePicture:
    '''Someone's profile picture, with what an attachment has. It's the one they use in the server, if they have
    one there. As a PNG, an animated one is only its first frame.'''

    size = width = height = 0  # Discord doesn't say, but it never sends one bigger than what's asked for.

    def __init__(self, person):
        self.asset = person.display_avatar.with_size(claude.profile_picture_size).with_format("png")

    async def read(self) -> bytes:
        return await self.asset.read()


def images_in(message) -> list:
    '''The images in a message, or in one it forwards, that Claude can see: attached ones, then linked ones.'''

    found = []
    for part in (message, *getattr(message, "message_snapshots", ())):
        found += [image for image in getattr(part, "attachments", ()) if can_see(image.content_type)]
        found += linked_images(part)
    return found


def can_see(content_type: str | None) -> bool:
    return (content_type or "").partition(";")[0] in TYPES


def linked_images(message) -> list[LinkedImage]:
    '''The photos of the posts linked in a message, and the images it links to directly.

    A page's banner and a video's thumbnail are left out, because the preview's words already say what they
    are. So are GIFs, which have a name in their link.'''

    found = []
    for embed in link_embeds(message):
        picture = embed.thumbnail if embed.type == "image" else embed.image
        # Discord doesn't always say what kind of image it is. shrink() turns down the wrong ones.
        if picture.proxy_url and (picture.content_type is None or can_see(picture.content_type)):
            found.append(LinkedImage(picture.proxy_url, picture.width or 0, picture.height or 0))
    return found


def too_big(image) -> bool:
    '''True when an image shouldn't even be downloaded.'''

    pixels = (image.width or 0) * (image.height or 0)
    return image.size > claude.image_max_bytes or pixels > claude.image_max_jpeg_pixels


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
