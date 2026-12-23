"""Draw the made-up Instagram chat shown as the crop example (before and after) on the Check page.

The name and messages are invented. Run:  python scripts/make_crop_example.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BEFORE_FILE = EXAMPLES / "instagram_chat.png"
AFTER_FILE = EXAMPLES / "instagram_chat_cropped.png"

WIDTH = 1080
TOP_BAR, BOTTOM_BAR = 230, 190  # the parts the crop leaves out
MARGIN, PADDING, LINE_HEIGHT, GAP = 36, 34, 66, 26
INK, MUTED, LINE = (15, 15, 15), (125, 125, 125), (219, 219, 219)
SELLER_BUBBLE, BUYER_BUBBLE = (239, 239, 239), (55, 95, 235)
PINK = (214, 41, 118)

MESSAGES = [  # (lines, sent by the buyer?)
    (["Hi! 2 x standing tickets for", "Olivia Dean, London, £60 each"], False),
    (["Are they still available?"], True),
    (["Yes but lots of people asking", "so need payment today"], False),
    (["Can I pay with PayPal?"], True),
    (["Bank transfer only sorry", "I'll send a PDF after"], False),
]


def font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """The first of these fonts this computer has (Mac, Linux, Windows)."""
    names = ["Arial Bold.ttf", "LiberationSans-Bold.ttf", "arialbd.ttf"] if bold else []
    for name in [*names, "Arial.ttf", "LiberationSans-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw_top_bar(draw: ImageDraw.ImageDraw) -> None:
    draw.text((MARGIN, 26), "14:32", fill=INK, font=font(38, bold=True))
    draw.line([(76, 130), (46, 158), (76, 186)], fill=INK, width=7, joint="curve")  # the back arrow
    draw.ellipse([110, 104, 218, 212], fill=PINK)
    draw.text((164, 158), "J", fill="white", font=font(54, bold=True), anchor="mm")
    draw.text((246, 108), "Jess Smith", fill=INK, font=font(46, bold=True))
    draw.text((246, 164), "jess.tickets.uk", fill=MUTED, font=font(36))
    draw.line([(0, TOP_BAR - 2), (WIDTH, TOP_BAR - 2)], fill=LINE, width=3)


def draw_messages(draw: ImageDraw.ImageDraw) -> int:
    """Draw the bubbles and return where they end."""
    top = TOP_BAR + 44
    text_font = font(50)
    for lines, from_buyer in MESSAGES:
        width = max(draw.textlength(line, font=text_font) for line in lines) + 2 * PADDING
        height = len(lines) * LINE_HEIGHT + 2 * PADDING - 10
        left = WIDTH - MARGIN - width if from_buyer else MARGIN
        draw.rounded_rectangle(
            [left, top, left + width, top + height], 48, fill=BUYER_BUBBLE if from_buyer else SELLER_BUBBLE
        )
        for number, line in enumerate(lines):
            colour = "white" if from_buyer else INK
            draw.text((left + PADDING, top + PADDING - 6 + number * LINE_HEIGHT), line, fill=colour, font=text_font)
        top += height + GAP
    return round(top + 20)


def draw_bottom_bar(draw: ImageDraw.ImageDraw, top: int) -> None:
    draw.rounded_rectangle([MARGIN, top + 30, WIDTH - MARGIN, top + 142], 56, outline=LINE, width=4)
    draw.text((MARGIN + 46, top + 86), "Message...", fill=MUTED, font=font(44), anchor="lm")


def main() -> None:
    canvas = Image.new("RGB", (WIDTH, 3000), "white")
    draw = ImageDraw.Draw(canvas)
    draw_top_bar(draw)
    messages_end = draw_messages(draw)
    draw_bottom_bar(draw, messages_end)
    canvas.crop((0, 0, WIDTH, messages_end + BOTTOM_BAR)).save(BEFORE_FILE)
    canvas.crop((0, TOP_BAR, WIDTH, messages_end)).save(AFTER_FILE)
    print(f"Saved {BEFORE_FILE} and {AFTER_FILE}")


if __name__ == "__main__":
    main()
