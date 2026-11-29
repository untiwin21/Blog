"""Declarative lecture visuals. Scene documents contain data only."""

from functools import lru_cache
from io import BytesIO
from math import atan2, cos, sin
import os
from pathlib import Path
import re

WIDTH, HEIGHT = 1920, 1080
COLORS = {
    "background": "#102328", "panel": "#173339", "ink": "#F3F9F7",
    "muted": "#ABC5C4", "mint": "#69E5BE", "amber": "#FFC373",
    "line": "#3C5D60", "blue": "#A6CFFF",
}
LENGTHS = {"label": 3, "math": 3, "rect": 4, "line": 5, "arrow": 5, "dot": 3}
MAX_ELEMENTS = 65


def vector(value, count):
    from scenes import number

    if not isinstance(value, list) or len(value) != count or None in value:
        raise ValueError("Invalid scene geometry.")
    return [number(item, None, 0, 1920) for item in value]


def validate(raw):
    from scenes import number

    if set(raw) != {"kind", "elements"} or not isinstance(raw["elements"], list) or not 1 <= len(raw["elements"]) <= MAX_ELEMENTS:
        raise ValueError("A composition needs 1–65 visual elements.")
    for element in raw["elements"]:
        if not isinstance(element, dict) or set(element) - {"type", "geometry", "target", "color", "during", "text", "reveal"}:
            raise ValueError("Unknown scene element attribute.")
        kind = element.get("type")
        if kind not in LENGTHS or element.get("color") not in COLORS:
            raise ValueError("Unknown visual element or color.")
        geometry = vector(element.get("geometry"), LENGTHS[kind])
        during = vector(element.get("during", [0, 1]), 2)
        if not 0 <= during[0] < during[1] <= 1:
            raise ValueError("Invalid scene cue timing.")
        if "target" in element:
            vector(element["target"], LENGTHS[kind])
        for positions in [geometry, element.get("target", geometry)]:
            x, y = positions[:2]
            if not x < WIDTH or not y < HEIGHT:
                raise ValueError("A visual element starts outside the frame.")
            if kind == "rect" and (x + positions[2] > WIDTH or y + positions[3] > HEIGHT):
                raise ValueError("A rectangle extends beyond the frame.")
            if kind in {"line", "arrow"} and (positions[2] > WIDTH or positions[3] > HEIGHT or positions[4] > 60):
                raise ValueError("Invalid line geometry.")
            if kind == "dot" and not 0 < positions[2] <= min(120, x, WIDTH - x, y, HEIGHT - y):
                raise ValueError("A dot extends outside the frame.")
        if "reveal" in element:
            number(element["reveal"], None, .02, 1)
            if element["reveal"] >= during[1] - during[0]:
                raise ValueError("The motion must fit within the scene cue.")
        if kind in {"label", "math"}:
            content = element.get("text")
            if not isinstance(content, str) or not 1 <= len(content) <= 220 or any(ord(char) < 32 for char in content):
                raise ValueError("Invalid scene text.")
            if not 18 <= geometry[2] <= 120:
                raise ValueError("Invalid font size.")
            if "target" in element and element["target"][2] != geometry[2]:
                raise ValueError("Text size must stay constant during movement.")
            if kind == "label":
                for character in set(content):
                    glyph_font(character, round(geometry[2]))
            if kind == "math":
                if "$" in content or re.search(r"\\(?:input|include|text|write|def|newcommand|href)\b", content):
                    raise ValueError("Unsupported LaTeX command.")
                mask = equation(content, round(geometry[2]))
                for x, y, _ in [geometry, element.get("target", geometry)]:
                    if x + mask.width > WIDTH or y + mask.height > HEIGHT:
                        raise ValueError("A formula extends beyond the frame.")
    return raw


@lru_cache(maxsize=80)
def font(size):
    from PIL import ImageFont

    candidate = next((path for path in [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf",
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ] if path.is_file()), None)
    if candidate is None:
        raise ValueError("Install Noto Sans CJK or Malgun Gothic for bilingual visuals.")
    return ImageFont.truetype(str(candidate), size)


@lru_cache(maxsize=80)
def alternate_font(size):
    from PIL import ImageFont

    primary = font(size)
    choices = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/seguisym.ttf",
               Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
    return next((ImageFont.truetype(str(path), size) for path in choices if path.is_file()), primary)


@lru_cache(maxsize=2048)
def glyph_font(character, size):
    for candidate in (font(size), alternate_font(size)):
        if bytes(candidate.getmask(character)) != bytes(candidate.getmask(chr(0x10ffff))):
            return candidate
    raise ValueError(f"No font glyph for U+{ord(character):04X}; use LaTeX for math symbols.")


def draw_label(draw, x, y, text, color, size):
    from itertools import groupby

    for selected, characters in groupby(text, key=lambda character: glyph_font(character, size)):
        run = "".join(characters)
        draw.text((x, y), run, fill=color, font=selected, anchor="la")
        x += draw.textlength(run, font=selected)


@lru_cache(maxsize=64)
def equation(text, size):
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import math_to_image

    mask = BytesIO()
    math_to_image(f"${text}$", mask, prop=FontProperties(size=size * .75), dpi=96,
                  format="png", color="black")
    from PIL import Image, ImageOps
    return ImageOps.invert(Image.open(mask).convert("L"))


def frame(spec, progress):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (WIDTH, HEIGHT), COLORS["background"])
    draw = ImageDraw.Draw(image)
    for item in spec["elements"]:
        start, end = item.get("during", (0, 1))
        if progress < start or progress >= end < 1:
            continue
        initial = item["geometry"]
        target = item.get("target", initial)
        fraction = min(1, (progress - start) / item.get("reveal", end - start))
        fraction = fraction * fraction * (3 - 2 * fraction)
        values = [a + (b - a) * fraction for a, b in zip(initial, target)]
        color = COLORS[item["color"]]
        kind = item["type"]
        if kind == "label":
            x, y, size = values
            draw_label(draw, round(x), round(y) - round(size * .19), item["text"], color, round(size))
        elif kind == "math":
            x, y, size = values
            mask = equation(item["text"], round(size))
            origin = (round(x), round(y))
            image.paste(color, (*origin, origin[0] + mask.width, origin[1] + mask.height), mask)
        elif kind == "rect":
            x, y, width, height = values
            draw.rounded_rectangle((x, y, x + width, y + height), radius=14, fill=color)
        elif kind == "dot":
            x, y, radius = values
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)
        else:
            x, y, to_x, to_y, width = values
            draw.line((x, y, to_x, to_y), fill=color, width=max(1, round(width)))
            if kind == "arrow" and (x, y) != (to_x, to_y):
                angle = atan2(to_y - y, to_x - x)
                size = max(13, min(30, width * 4))
                draw.polygon([(to_x, to_y), *[(to_x - size * cos(angle + delta), to_y - size * sin(angle + delta))
                                             for delta in (-.48, .48)]], fill=color)
    return image
