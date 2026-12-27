import io
from types import SimpleNamespace

import discord
import pytest
from PIL import Image

from src.constants.api import claude
from src.utils import images
from .fakes import PHOTO, X_LINK, FakeAttachment, FakeCtx, x_post


def saved(image, kind="PNG", **options) -> bytes:
    output = io.BytesIO()
    image.save(output, kind, **options)
    return output.getvalue()


def shrunk(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(images.shrink(data)))
    assert (image.format, image.mode) == ("PNG", "RGB")
    return image


@pytest.mark.parametrize("size, expected", [
    ((1920, 1080), (1000, 562)),    # a screenshot
    ((1080, 1920), (562, 1000)),
    ((800, 600), (800, 600)),       # already small
    ((1200, 60), (1200, 60)),       # a thin banner is never made bigger or unreadable
    ((1080, 2400), (460, 1022)),    # a phone
    ((1170, 4000), (460, 1573)),    # a long screenshot keeps its width
    ((1000, 20000), (129, 2576)),   # as long as the API allows
])
def test_shrunk_size(size, expected):
    assert images.shrunk_size(*size) == expected


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP", "GIF"])
def test_every_kind_of_image_is_shrunk(kind):
    assert shrunk(saved(Image.new("RGB", (2000, 1200), "red"), kind)).size == (1000, 600)


def test_only_the_first_frame_of_a_gif_is_kept():
    frames = [Image.new("RGB", (50, 50), color) for color in ("red", "blue")]
    assert shrunk(saved(frames[0], "GIF", save_all=True, append_images=frames[1:])).getpixel((0, 0)) == (255, 0, 0)


def test_see_through_parts_become_gray():
    image = Image.new("RGBA", (50, 50), (255, 0, 0, 0))
    image.putpixel((0, 0), (0, 0, 0, 255))
    small = shrunk(saved(image))
    assert small.getpixel((0, 0)) == (0, 0, 0)
    assert small.getpixel((25, 25)) == (128, 128, 128)


def test_sideways_photos_are_turned():
    photo = Image.new("RGB", (2000, 1000), "red")
    exif = Image.Exif()
    exif[0x0112] = 6  # turn it a quarter to the right
    assert shrunk(saved(photo, "JPEG", exif=exif)).size == (500, 1000)


@pytest.mark.parametrize("data", [b"", b"hello", saved(Image.new("RGB", (500, 500), "red"))[:200]])
def test_broken_images(data):
    with pytest.raises(images.ImageError, match="broken"):
        images.shrink(data)


def test_other_kinds_of_files_are_never_opened():
    with pytest.raises(images.ImageError, match="broken"):
        images.shrink(saved(Image.new("RGB", (50, 50)), "BMP"))


def test_images_with_too_many_pixels(monkeypatch):
    monkeypatch.setattr(claude, "image_max_pixels", 1_000_000)
    monkeypatch.setattr(claude, "image_max_jpeg_pixels", 3_000_000)
    monkeypatch.setattr(claude, "image_long_side", 400)
    monkeypatch.setattr(claude, "image_short_side", 200)

    # Only a JPEG can be read at a smaller size, and even that has a limit.
    photo = Image.new("RGB", (1600, 1600))
    assert shrunk(saved(photo, "JPEG")).size == (400, 400)
    for data in (saved(photo), saved(Image.new("RGB", (1800, 1800)), "JPEG")):
        with pytest.raises(images.ImageError, match="too big"):
            images.shrink(data)


def test_a_decompression_bomb_is_too_big(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(images.ImageError, match="too big"):
        images.shrink(saved(Image.new("RGB", (50, 50))))


def test_images_in_skips_other_files():
    ctx = FakeCtx()
    ctx.attachments = [FakeAttachment(number, content_type=kind) for number, kind in enumerate(
        ["image/png", "video/mp4", None, "image/jpeg; charset=binary", "image/svg+xml"])]
    assert [image.id for image in images.images_in(ctx)] == [0, 3]


def picture(url="https://example.com/snom.png", proxy_url=PHOTO, **data) -> dict:
    return {"url": url, "proxy_url": proxy_url, "width": 10, "height": 10, **data}


@pytest.mark.parametrize("embed, found", [
    (x_post(), [PHOTO]),
    (x_post(photo=None), []),
    ({"type": "image", "thumbnail": picture()}, [PHOTO]),                       # a link to an image file
    ({"type": "rich", "image": picture(content_type="image/avif")}, []),        # a kind Claude can't see
    ({"type": "rich", "image": picture(proxy_url=None)}, []),                   # only Discord's copy is safe
    ({"type": "article", "thumbnail": picture()}, []),                          # a page's banner
    ({"type": "video", "thumbnail": picture()}, []),
    ({"type": "gifv", "thumbnail": picture()}, []),
])
def test_which_linked_images_count(embed, found):
    embed = embed if isinstance(embed, discord.Embed) else discord.Embed.from_dict(embed)
    message = SimpleNamespace(content=X_LINK, embeds=[embed])
    assert [image.url for image in images.images_in(message)] == found


def test_attached_images_come_before_linked_ones():
    message = SimpleNamespace(content=X_LINK, embeds=[x_post()], attachments=[FakeAttachment(1)])
    assert [image.id for image in images.images_in(message)] == [1, PHOTO]


def test_marnies_own_pictures_are_not_linked_images():
    assert images.images_in(SimpleNamespace(content="", embeds=[x_post()], attachments=[])) == []


def test_an_image_with_too_many_pixels_is_not_downloaded():
    uploaded = FakeAttachment(1)
    assert not images.too_big(uploaded)
    uploaded.width, uploaded.height = claude.image_max_jpeg_pixels, 2
    assert images.too_big(uploaded)

    assert not images.too_big(images.LinkedImage(PHOTO))
    assert not images.too_big(images.LinkedImage(PHOTO, 1200, 800))
    assert images.too_big(images.LinkedImage(PHOTO, claude.image_max_jpeg_pixels, 2))
