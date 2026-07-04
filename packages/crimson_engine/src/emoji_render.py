from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


TEXT_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
    "Arial Bold.ttf",
    "Arial.ttf",
    "DejaVuSans-Bold.ttf",
    "DejaVuSans.ttf",
]
EMOJI_FONT = Path("/System/Library/Fonts/Apple Color Emoji.ttc")
EMOJI_SIZES = [160, 128, 96, 64, 48, 40, 32, 20]

EMOJI_RANGES = [
    (0x1F300, 0x1FAFF),
    (0x2600, 0x26FF),
    (0x2700, 0x27BF),
]
EMOJI_JOINERS = {0x200D, 0xFE0F}
EMOJI_MODIFIERS = {(0x1F3FB, 0x1F3FF)}


def get_text_font(size: int) -> ImageFont.ImageFont:
    for candidate in TEXT_FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def get_emoji_font(size: int) -> ImageFont.ImageFont | None:
    for candidate_size in sorted(EMOJI_SIZES, key=lambda value: abs(value - size)):
        try:
            return ImageFont.truetype(str(EMOJI_FONT), size=candidate_size)
        except OSError:
            continue
    return None


def is_emoji_char(char: str) -> bool:
    code = ord(char)
    if any(start <= code <= end for start, end in EMOJI_RANGES):
        return True
    if code in EMOJI_JOINERS:
        return True
    return any(start <= code <= end for start, end in EMOJI_MODIFIERS)


def split_mixed_tokens(text: str) -> list[tuple[str, bool]]:
    tokens: list[tuple[str, bool]] = []
    buffer = ""
    buffer_is_emoji: bool | None = None

    for char in text:
        char_is_emoji = is_emoji_char(char)
        if buffer_is_emoji is None:
            buffer = char
            buffer_is_emoji = char_is_emoji
            continue
        if char_is_emoji == buffer_is_emoji or (buffer_is_emoji and char.isspace() is False and is_emoji_char(buffer[-1])):
            buffer += char
            continue
        tokens.append((buffer, buffer_is_emoji))
        buffer = char
        buffer_is_emoji = char_is_emoji

    if buffer:
        tokens.append((buffer, bool(buffer_is_emoji)))
    return tokens


def tokenize_for_wrap(text: str) -> list[tuple[str, bool]]:
    raw_tokens = split_mixed_tokens(text)
    wrapped: list[tuple[str, bool]] = []
    for token, is_emoji in raw_tokens:
        if is_emoji:
            wrapped.append((token, True))
            continue
        parts = token.split(" ")
        for index, part in enumerate(parts):
            if part:
                wrapped.append((part, False))
            if index < len(parts) - 1:
                wrapped.append((" ", False))
    return wrapped


def measure_token(draw: ImageDraw.ImageDraw, token: str, is_emoji: bool, text_font: ImageFont.ImageFont, emoji_font: ImageFont.ImageFont | None, stroke_width: int = 0) -> tuple[int, int]:
    font = emoji_font if is_emoji and emoji_font else text_font
    if is_emoji and emoji_font:
        box = draw.textbbox((0, 0), token, font=font, embedded_color=True)
    else:
        box = draw.textbbox((0, 0), token, font=font, stroke_width=stroke_width)
    return box[2] - box[0], box[3] - box[1]


def wrap_mixed_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    text_font: ImageFont.ImageFont,
    emoji_font: ImageFont.ImageFont | None,
    max_width: int,
    stroke_width: int = 0,
) -> list[list[tuple[str, bool]]]:
    tokens = tokenize_for_wrap(text)
    lines: list[list[tuple[str, bool]]] = [[]]
    current_width = 0

    for token, is_emoji in tokens:
        token_width, _ = measure_token(draw, token, is_emoji, text_font, emoji_font, stroke_width=stroke_width)
        tentative = current_width + token_width
        if lines[-1] and tentative > max_width and token != " ":
            lines.append([])
            current_width = 0
            if token == " ":
                continue
        lines[-1].append((token, is_emoji))
        current_width += token_width
    return [line for line in lines if line]


def line_metrics(
    draw: ImageDraw.ImageDraw,
    line: Iterable[tuple[str, bool]],
    text_font: ImageFont.ImageFont,
    emoji_font: ImageFont.ImageFont | None,
    stroke_width: int = 0,
) -> tuple[int, int]:
    width = 0
    height = 0
    for token, is_emoji in line:
        token_width, token_height = measure_token(draw, token, is_emoji, text_font, emoji_font, stroke_width=stroke_width)
        width += token_width
        height = max(height, token_height)
    return width, height


def draw_mixed_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    text_font: ImageFont.ImageFont,
    fill: str | tuple[int, int, int],
    *,
    emoji_font: ImageFont.ImageFont | None = None,
    align: str = "left",
    valign: str = "top",
    stroke_width: int = 0,
    stroke_fill: str | tuple[int, int, int] | None = None,
    line_spacing: int = 10,
) -> None:
    lines = wrap_mixed_text(draw, text, text_font, emoji_font, box[2] - box[0], stroke_width=stroke_width)
    measured = [line_metrics(draw, line, text_font, emoji_font, stroke_width=stroke_width) for line in lines]
    total_height = sum(height for _, height in measured) + max(0, len(measured) - 1) * line_spacing

    if valign == "center":
        y = box[1] + max(0, (box[3] - box[1] - total_height) // 2)
    elif valign == "bottom":
        y = box[3] - total_height
    else:
        y = box[1]

    for line, (line_width, line_height) in zip(lines, measured):
        if align == "center":
            x = box[0] + max(0, (box[2] - box[0] - line_width) // 2)
        elif align == "right":
            x = box[2] - line_width
        else:
            x = box[0]

        for token, is_emoji in line:
            token_width, token_height = measure_token(draw, token, is_emoji, text_font, emoji_font, stroke_width=stroke_width)
            token_y = y + max(0, (line_height - token_height) // 2)
            if is_emoji and emoji_font:
                draw.text((x, token_y), token, font=emoji_font, embedded_color=True)
            else:
                draw.text(
                    (x, token_y),
                    token,
                    font=text_font,
                    fill=fill,
                    stroke_width=stroke_width,
                    stroke_fill=stroke_fill,
                )
            x += token_width
        y += line_height + line_spacing
