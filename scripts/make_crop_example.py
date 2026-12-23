"""Draw the crop example (before and after, side by side) shown on the Check page.

The Reddit post is made up: the people, usernames and group are invented.
Run:  python scripts/make_crop_example.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LISTING_FILE = EXAMPLES / "reddit_listing.png"
EXAMPLE_FILE = EXAMPLES / "reddit_crop_example.png"

SHOWN_HEIGHT = 1535  # the screenshot down to the first comment
CROP_TOP, CROP_BOTTOM = 276, 1206  # the post itself: no phone bar, usernames or comments
MARGIN, LABEL_HEIGHT, ARROW_SPACE = 24, 84, 150
INK, LINE = (15, 15, 15), (205, 205, 205)
BOX_COLOUR, POINT_SIZE = (214, 51, 108), 30  # looks like the crop box in the app


def font(size: int) -> ImageFont.ImageFont:
    """The first of these fonts this computer has (Mac, Linux, Windows)."""
    for name in ("Arial Bold.ttf", "LiberationSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw_crop_box(draw: ImageDraw.ImageDraw, left: int, top: int, right: int, bottom: int) -> None:
    draw.rectangle([left, top, right, bottom], outline=BOX_COLOUR, width=6)
    middle_x, middle_y, half = (left + right) // 2, (top + bottom) // 2, POINT_SIZE // 2
    for x in (left, middle_x, right):
        for y in (top, middle_y, bottom):
            if (x, y) != (middle_x, middle_y):
                draw.rectangle([x - half, y - half, x + half, y + half], fill="black", outline="white", width=4)


def draw_arrow(draw: ImageDraw.ImageDraw, left: int, right: int, y: int) -> None:
    draw.line([(left, y), (right - 20, y)], fill=INK, width=10)
    draw.polygon([(right, y), (right - 34, y - 26), (right - 34, y + 26)], fill=INK)


def main() -> None:
    listing = Image.open(LISTING_FILE).convert("RGB")
    before = listing.crop((0, 0, listing.width, SHOWN_HEIGHT))
    after = listing.crop((0, CROP_TOP, listing.width, CROP_BOTTOM))
    after_left = MARGIN + before.width + ARROW_SPACE
    canvas = Image.new("RGB", (after_left + after.width + MARGIN, LABEL_HEIGHT + before.height + MARGIN), "white")
    draw = ImageDraw.Draw(canvas)
    after_top = LABEL_HEIGHT + CROP_TOP  # level with the same words in the "before" picture
    panels = [("Before", before, MARGIN, LABEL_HEIGHT), ("After", after, after_left, after_top)]
    for label, picture, left, top in panels:
        draw.text((left + picture.width // 2, top - 40), label, fill=INK, font=font(52), anchor="mm")
        canvas.paste(picture, (left, top))
        draw.rectangle([left, top, left + picture.width, top + picture.height], outline=LINE, width=3)
    draw_crop_box(draw, MARGIN + 14, after_top, MARGIN + before.width - 14, LABEL_HEIGHT + CROP_BOTTOM)
    draw_arrow(draw, after_left - ARROW_SPACE + 30, after_left - 25, after_top + after.height // 2)
    canvas.save(EXAMPLE_FILE)
    print(f"Saved {EXAMPLE_FILE}")


if __name__ == "__main__":
    main()
