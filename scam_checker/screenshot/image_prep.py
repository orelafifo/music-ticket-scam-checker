"""Prepare a screenshot for reading: open it, crop it, trim the app bars, shrink it, fingerprint it."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps

# Phone screenshots are often 2,500+ pixels tall. Text stays readable at this
# size, and reading a smaller image is several times faster.
MAX_LONG_SIDE_PIXELS = 1600

# The top bar holds the phone's clock and, in chat apps, the other person's
# name, number and photo; the bottom bar holds the "Type a message" box.
# These shares cover both on common phones. They are trimmed automatically
# unless the user crops the screenshot themselves.
TOP_BAR_SHARE = 0.12
BOTTOM_BAR_SHARE = 0.08

# Security (risk 3): only real screenshots are opened.
# - The file's contents must be a PNG or JPG, whatever its name says.
# - 10 MB at most (also set in .streamlit/config.toml; checked here too in case that is missing).
# - 40 million pixels at most (an iPhone screenshot is about 3 million), so a small
#   file that unpacks into a gigantic image (an "image bomb") can't freeze the computer.
ALLOWED_FORMATS = {"PNG", "JPEG"}
MAX_UPLOAD_MB = 10
MAX_IMAGE_PIXELS = 40_000_000


class UnsafeUploadError(ValueError):
    """The uploaded file was refused. The message is safe to show to the user."""


@dataclass(frozen=True)
class CropBox:
    """A rectangle in pixels, measured from the top-left corner of the image."""

    left: int
    top: int
    width: int
    height: int

    def as_pillow_box(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.left + self.width, self.top + self.height)

    def covers_most_of(self, image_size: tuple[int, int], share: float = 0.95) -> bool:
        """True if the box barely trims the image, so it counts as "not cropped"."""
        image_width, image_height = image_size
        return self.width >= image_width * share and self.height >= image_height * share

    def stretched_to_edges(self, image_size: tuple[int, int], near_x: float, near_y: float) -> "CropBox":
        """The same box, with any side that is close to the image's edge moved out to that edge."""
        image_width, image_height = image_size
        left = 0 if self.left <= near_x else self.left
        top = 0 if self.top <= near_y else self.top
        right, bottom = self.left + self.width, self.top + self.height
        right = image_width if right >= image_width - near_x else right
        bottom = image_height if bottom >= image_height - near_y else bottom
        return CropBox(left, top, right - left, bottom - top)

    def scaled_to(self, image_size: tuple[int, int], scale: float) -> "CropBox":
        """The same box on an image `scale` times bigger, kept inside that image."""
        image_width, image_height = image_size
        left = min(max(0, round(self.left * scale)), image_width - 1)
        top = min(max(0, round(self.top * scale)), image_height - 1)
        width = max(1, min(image_width - left, round(self.width * scale)))
        height = max(1, min(image_height - top, round(self.height * scale)))
        return CropBox(left, top, width, height)


def fit_for_display(image: Image.Image, max_width: int, max_height: int) -> tuple[Image.Image, float]:
    """A smaller copy that fits the box, and how many times bigger the original is.

    Only for showing on screen: the original, full-quality image is what gets read.
    """
    scale = max(image.width / max_width, image.height / max_height, 1.0)
    if scale == 1.0:
        return image, 1.0
    size = (max(1, round(image.width / scale)), max(1, round(image.height / scale)))
    return image.resize(size), scale


def open_image(image_bytes: bytes) -> Image.Image:
    """Open uploaded bytes as an upright RGB image, after checking it is a safe screenshot."""
    image = check_upload(image_bytes)
    # Phone photos can carry a "rotate me" tag instead of being stored upright.
    return ImageOps.exif_transpose(image).convert("RGB")


def check_upload(image_bytes: bytes) -> Image.Image:
    """Refuse anything that isn't a reasonably sized PNG or JPG. Only the header is read here."""
    if len(image_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        raise UnsafeUploadError(f"This file is over {MAX_UPLOAD_MB} MB. Please upload a normal screenshot.")
    try:
        image = Image.open(io.BytesIO(image_bytes))  # reads the header only, not the picture itself
    except (Image.UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise UnsafeUploadError("This file isn't a PNG or JPG screenshot. Please upload a screenshot.") from error
    if image.format not in ALLOWED_FORMATS:
        raise UnsafeUploadError("This file isn't a PNG or JPG screenshot. Please upload a screenshot.")
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise UnsafeUploadError("This image is far bigger than a screenshot. Please upload a normal screenshot.")
    return image


def crop_image(image: Image.Image, crop_box: CropBox | None) -> Image.Image:
    if crop_box is None:
        return image
    return image.crop(crop_box.as_pillow_box())


def trim_app_bars(
    image: Image.Image, top_share: float = TOP_BAR_SHARE, bottom_share: float = BOTTOM_BAR_SHARE
) -> Image.Image:
    """Cut off the top and bottom bars, so the reading model never sees them."""
    top = round(image.height * top_share)
    bottom = round(image.height * (1 - bottom_share))
    return image.crop((0, top, image.width, bottom))


def shrink_for_reading(image: Image.Image, max_long_side: int = MAX_LONG_SIDE_PIXELS) -> Image.Image:
    """Return a smaller copy if the image is bigger than needed; never enlarges."""
    long_side = max(image.size)
    if long_side <= max_long_side:
        return image
    scale = max_long_side / long_side
    new_size = (round(image.width * scale), round(image.height * scale))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def fingerprint(image_bytes: bytes, crop_box: CropBox | None = None) -> str:
    """A short ID that is the same whenever the same screenshot and crop come back."""
    digest = hashlib.sha256(image_bytes)
    digest.update(repr(crop_box).encode())
    return digest.hexdigest()[:16]
