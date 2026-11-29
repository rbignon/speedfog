#!/usr/bin/env python3
"""Generate the placeholder winter gift icon (data/plugins/winter_icon_gift.png).

Standalone from the project venv: requires Pillow only
(uv run --with pillow python tools/generate_winter_icon.py). Draws a wrapped
box with a ribbon and a bow in flat colours on a transparent 768x768 canvas,
the square size of the other item icons: ItemIconPatcher derives the in-game
textures (160x160) from it. The committed PNG has been the artist's drawing
since 2026-11-29: running this script now OVERWRITES it with the placeholder
(recover with git checkout -- data/plugins/winter_icon_gift.png). After
changing the PNG, re-run tools/bootstrap.py (or StaticModBuilder directly) to
rebuild data/mods/speedfog-icons/. See docs/plugins/winter.md.
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 768
OUT = (
    Path(__file__).resolve().parent.parent / "data" / "plugins" / "winter_icon_gift.png"
)

BOX = (198, 40, 54, 255)
BOX_DARK = (146, 24, 38, 255)
RIBBON = (246, 222, 112, 255)
RIBBON_DARK = (206, 170, 52, 255)
OUTLINE = (40, 20, 24, 255)
W = 14


def draw_gift(draw: ImageDraw.ImageDraw) -> None:
    # Box body and lid.
    draw.rectangle((124, 330, 644, 690), fill=BOX, outline=OUTLINE, width=W)
    draw.rectangle((124, 330, 644, 400), fill=BOX_DARK, outline=OUTLINE, width=W)
    draw.rectangle((92, 270, 676, 360), fill=BOX, outline=OUTLINE, width=W)
    # Vertical ribbon over lid and body.
    draw.rectangle((340, 270, 428, 690), fill=RIBBON, outline=OUTLINE, width=W)
    # Bow: two loops and a knot.
    draw.ellipse((200, 120, 390, 270), fill=RIBBON, outline=OUTLINE, width=W)
    draw.ellipse((378, 120, 568, 270), fill=RIBBON, outline=OUTLINE, width=W)
    draw.ellipse((246, 160, 340, 240), fill=RIBBON_DARK)
    draw.ellipse((428, 160, 522, 240), fill=RIBBON_DARK)
    draw.ellipse((340, 200, 428, 290), fill=RIBBON, outline=OUTLINE, width=W)


def main() -> None:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_gift(ImageDraw.Draw(img))
    img.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
