import argparse
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DIGITS = "0123456789"
NO_SUCH_CHAR = "\U0010ffff"
PAD = 2


def render(font, char, mono):
    mode = "1" if mono else "L"
    left, top, right, bottom = font.getbbox(char, mode=mode, anchor="ls")
    canvas = Image.new("L", (right - left + 2 * PAD, bottom - top + 2 * PAD))
    draw = ImageDraw.Draw(canvas)
    draw.fontmode = mode
    draw.text((PAD - left, PAD - top), char, font=font, fill=255, anchor="ls")
    box = canvas.getbbox()
    if not box:
        return canvas.crop((0, 0, 0, 0)), 0, 0
    return canvas.crop(box), box[0] - PAD + left, box[1] - PAD + top


def vertical_bounds(glyphs):
    inked = [(y, y + image.height) for image, _, y in glyphs if image.width]
    if not inked:
        return 0, 0
    return min(top for top, _ in inked), max(bottom for _, bottom in inked)


def load_font(path, chars, height, mono):
    reference = [c for c in chars if c in DIGITS] or chars

    def span(size):
        font = ImageFont.truetype(str(path), size)
        top, bottom = vertical_bounds(render(font, c, mono) for c in reference)
        return bottom - top

    low, high = 1, height * 8
    while low < high:
        middle = (low + high + 1) // 2
        if span(middle) <= height:
            low = middle
        else:
            high = middle - 1
    return ImageFont.truetype(str(path), low)


def find_missing(font, chars):
    def shape(char):
        image, x, y = render(font, char, False)
        return image.size, image.tobytes(), x, y, font.getlength(char)

    tofu = shape(NO_SUCH_CHAR)
    return "".join(c for c in chars if not c.isspace() and shape(c) == tofu)


def pack(sizes):
    area = sum((w + 1) * (h + 1) for w, h in sizes)
    limit = max(max(w for w, _ in sizes), math.isqrt(area) + 1)
    positions = [(0, 0)] * len(sizes)
    x = y = row = width = 0
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][1]):
        w, h = sizes[i]
        if x + w > limit:
            x, y, row = 0, y + row + 1, 0
        positions[i] = (x, y)
        width = max(width, x + w)
        x += w + 1
        row = max(row, h)
    return positions, (width, y + row)


def draw_preview(sheet, records, line, screen):
    text = "".join(c for c in "12:45" if c in records) or "".join(records)[:5]
    image = Image.new("L", (screen, screen), 64)
    ImageDraw.Draw(image).ellipse((0, 0, screen - 1, screen - 1), fill=0)
    pen = (screen - sum(records[c][3] for c in text)) // 2
    top = (screen - line) // 2
    for char in text:
        (x, y, w, h), dx, dy, advance = records[char]
        if w:
            image.paste(255, (pen + dx, top + dy), sheet.crop((x, y, x + w, y + h)))
        pen += advance
    return image


def convert(path, out, name, chars, height, mono=False, screen=390):
    chars = sorted(set(chars))
    if not chars or not all(c.isprintable() for c in chars):
        raise ValueError("characters must be a non-empty set of printable symbols")
    if not 1 <= height <= 1000 or not 1 <= screen <= 2000:
        raise ValueError("height must be 1..1000 and screen 1..2000")

    font = load_font(path, chars, height, mono)
    missing = find_missing(font, chars)
    if missing:
        raise ValueError(f"the font has no glyph for: {missing}")

    glyphs = [render(font, c, mono) for c in chars]
    top, bottom = vertical_bounds(glyphs)
    line = bottom - top
    if not line:
        raise ValueError("nothing to draw: every character is blank")

    advances = [round(font.getlength(c)) for c in chars]
    digit_advance = max((a for c, a in zip(chars, advances) if c in DIGITS), default=0)

    positions, size = pack([image.size for image, _, _ in glyphs])
    sheet = Image.new("L", size)
    lines = [
        f'info face="{name}" size={font.size} bold=0 italic=0 charset="" unicode=1 '
        f"stretchH=100 smooth={int(not mono)} aa=1 padding=0,0,0,0 spacing=1,1 outline=0",
        f"common lineHeight={line} base={-top} scaleW={size[0]} scaleH={size[1]} "
        "pages=1 packed=0 alphaChnl=0 redChnl=0 greenChnl=0 blueChnl=0",
        f'page id=0 file="{name}.png"',
        f"chars count={len(chars)}",
    ]
    records = {}
    for char, (image, dx, dy), advance, (x, y) in zip(chars, glyphs, advances, positions):
        if char in DIGITS:
            dx += (digit_advance - advance) // 2
            advance = digit_advance
        dy = dy - top if image.width else 0
        if image.width:
            sheet.paste(image, (x, y))
        lines.append(
            f"char id={ord(char)} x={x} y={y} width={image.width} height={image.height} "
            f"xoffset={dx} yoffset={dy} xadvance={advance} page=0 chnl=15"
        )
        records[char] = ((x, y, *image.size), dx, dy, advance)

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(out / f"{name}.png")
    (out / f"{name}.fnt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    antialias = "" if mono else ' antialias="true"'
    (out / f"{name}.xml").write_text(
        f'<resources>\n    <font id="{name}" filename="{name}.fnt"{antialias} />\n</resources>\n',
        encoding="utf-8",
    )
    draw_preview(sheet, records, line, screen).save(out / f"{name}_preview.png")
    return line, size


def identifier(text):
    name = re.sub(r"\W", "_", text, flags=re.ASCII)
    return name if re.match(r"[A-Za-z_]", name) else f"_{name}"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert a TTF/OTF font to a Garmin Connect IQ bitmap font."
    )
    parser.add_argument("font", type=Path, help="path to a .ttf or .otf file")
    parser.add_argument("--height", type=int, required=True, help="digit height in pixels")
    parser.add_argument("--chars", default=DIGITS + ":", help="characters to export")
    parser.add_argument("--mono", action="store_true", help="1-bit glyphs, no antialiasing")
    parser.add_argument("--name", help="font id and file name")
    parser.add_argument("--out", type=Path, default=Path("out"), help="output folder")
    parser.add_argument("--screen", type=int, default=390, help="preview screen diameter")
    args = parser.parse_args(argv)

    if not args.font.is_file():
        parser.error(f"no such file: {args.font}")
    name = identifier(args.name or f"{args.font.stem}_{args.height}")
    try:
        line, size = convert(
            args.font, args.out, name, args.chars, args.height, args.mono, args.screen
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"{args.out / name}.fnt: line height {line}px, atlas {size[0]}x{size[1]}")


if __name__ == "__main__":
    main()
