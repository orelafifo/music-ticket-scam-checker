"""The crop box: drag its 8 points to choose part of a picture.

Adjusted from streamlit-cropper 0.3.1 (MIT licence). See README.md in this folder for what was changed.
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components
from PIL import Image

from ..local_ai import image_to_base64
from ..screenshot.image_prep import CropBox

_draw_cropper = components.declare_component("crop_box", path=Path(__file__).parent / "frontend")

BOX_COLOUR = "#d6336c"
# The box starts slightly inside the picture, so its points aren't cut off at the edges.
START_GAP = 0.02
EDGE_TOLERANCE = 4  # pixels: allows for the thickness of the box's own line


def choose_crop(shown: Image.Image, key: str, start_at: CropBox | None = None) -> CropBox:
    """Draw the picture with the crop box on it, and return the part chosen (in the shown picture's pixels).

    `start_at` is where to put the box back, e.g. after a visit to another page.
    """
    gap_x, gap_y = round(shown.width * START_GAP), round(shown.height * START_GAP)
    start = {"left": gap_x, "top": gap_y, "width": shown.width - 2 * gap_x, "height": shown.height - 2 * gap_y}
    if start_at:
        left, top = max(start_at.left, gap_x), max(start_at.top, gap_y)
        right = min(start_at.left + start_at.width, shown.width - gap_x)
        bottom = min(start_at.top + start_at.height, shown.height - gap_y)
        start = {"left": left, "top": top, "width": right - left, "height": bottom - top}
    reply = _draw_cropper(
        canvasWidth=shown.width,
        canvasHeight=shown.height,
        realtimeUpdate=True,
        strokeWidth=3,
        rectLeft=start["left"],
        rectTop=start["top"],
        rectWidth=start["width"],
        rectHeight=start["height"],
        boxColor=BOX_COLOUR,
        imageData=f"data:image/png;base64,{image_to_base64(shown)}",
        lockAspect=False,
        key=key,
    )
    chosen = reply["coords"] if reply else start
    box = CropBox(chosen["left"], chosen["top"], chosen["width"], chosen["height"])
    # A side the user left at (or near) its starting place means "keep everything up to that edge".
    return box.stretched_to_edges(shown.size, gap_x + EDGE_TOLERANCE, gap_y + EDGE_TOLERANCE)
