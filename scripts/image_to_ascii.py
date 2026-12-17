"""Image-to-ASCII and Unicode Braille converter optimized for monochrome manga art.

Preserves fine black-ink outlines (such as Oyasumi Punpun's silhouette, umbrella
hatching, beak, eye, and legs) when rendered as light ink on a GitHub Dark Mode
terminal canvas.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

try:
    from scripts import config
except ImportError:  # Allows running directly as `python scripts/image_to_ascii.py`
    import config  # type: ignore

RenderMode = Literal["braille", "ascii"]

# Standard Unicode Braille dot-bit layout inside a 2x4 cell:
#   (0,0)=0x01  (1,0)=0x08
#   (0,1)=0x02  (1,1)=0x10
#   (0,2)=0x04  (1,2)=0x20
#   (0,3)=0x40  (1,3)=0x80
_BRAILLE_BITS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)
_BRAILLE_BASE = 0x2800


@dataclass(frozen=True)
class AsciiArtResult:
    """Container for fixed-width monochrome art output."""

    lines: list[str]
    mode: RenderMode
    cols: int
    rows: int

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def _flatten_to_grayscale(image: Image.Image) -> Image.Image:
    """Composite alpha onto pure white paper before converting to 8-bit grayscale."""
    if image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        paper = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        composited = Image.alpha_composite(paper, rgba)
        return composited.convert("L")
    return image.convert("L")


def _crop_to_ink_bbox(
    gray: Image.Image,
    white_cutoff: int = 246,
    padding_ratio: float = 0.03,
) -> Image.Image:
    """Trim outer whitespace tightly around the illustration with uniform padding."""
    # Invert so ink is non-zero; threshold faint compression artifacts near white.
    mask = gray.point(lambda p: 255 if p < white_cutoff else 0)
    bbox = mask.getbbox()
    if not bbox:
        return gray

    left, top, right, bottom = bbox
    width = right - left
    height = bottom - top
    pad_x = max(2, int(width * padding_ratio))
    pad_y = max(2, int(height * padding_ratio))

    crop_box = (
        max(0, left - pad_x),
        max(0, top - pad_y),
        min(gray.width, right + pad_x),
        min(gray.height, bottom + pad_y),
    )
    return gray.crop(crop_box)


def _preprocess_manga(
    image_path: Path,
    contrast_boost: float = config.CONTRAST_BOOST,
    ink_thicken_passes: int = config.INK_THICKEN_PASSES,
    padding_ratio: float = config.AUTO_CROP_PADDING,
) -> Image.Image:
    """Load, flatten, crop, boost contrast, and gently protect thin manga lines."""
    with Image.open(image_path) as raw:
        gray = _flatten_to_grayscale(raw)

    cropped = _crop_to_ink_bbox(gray, padding_ratio=padding_ratio)
    leveled = ImageOps.autocontrast(cropped, cutoff=1)
    boosted = ImageEnhance.Contrast(leveled).enhance(contrast_boost)

    # Gently thicken 1-3px ink lines (e.g., Punpun's beak, body outline, handle)
    # before aggressive downsampling so outlines never fracture into gaps.
    # Blend MinFilter with original so hatched umbrella texture stays detailed.
    processed = boosted
    for _ in range(max(0, ink_thicken_passes)):
        dilated = processed.filter(ImageFilter.MinFilter(3))
        processed = Image.blend(processed, dilated, alpha=0.55)

    return processed


def _fit_inside_canvas(
    gray: Image.Image,
    target_w: int,
    target_h: int,
    pixel_aspect: float = 1.0,
) -> Image.Image:
    """Resize preserving aspect ratio and center on a white canvas of exact size.

    Args:
        gray: Preprocessed grayscale image (black ink on white paper).
        target_w: Output pixel width.
        target_h: Output pixel height.
        pixel_aspect: Width/height ratio of a single output pixel cell.
            For classic monospace ASCII cells (~0.52), pass ~0.52.
            For Unicode Braille sub-pixels (2x4 inside a ~0.52 cell), each
            sub-pixel is ~(0.52/2)/(1/4) = ~1.04, so pass ~1.0.
    """
    src_w, src_h = gray.size
    # Effective visual aspect of source when measured in target cell units
    effective_src_w = src_w / pixel_aspect
    scale = min(target_w / effective_src_w, target_h / src_h)

    new_w = max(1, int(round(effective_src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    new_w = min(new_w, target_w)
    new_h = min(new_h, target_h)

    resized = gray.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (target_w, target_h), color=255)
    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2
    canvas.paste(resized, (offset_x, offset_y))
    return canvas


def _render_braille(
    gray: Image.Image,
    cols: int,
    rows: int,
    threshold: int = config.BRAILLE_THRESHOLD,
    invert_for_dark_mode: bool = config.INVERT_FOR_DARK_MODE,
    cell_aspect: float = 0.67,
) -> AsciiArtResult:
    """Convert grayscale manga art into high-resolution 2x4 Unicode Braille.

    Every character on every line is guaranteed to be within U+2800..U+28FF
    (using U+2800 Braille Pattern Blank instead of ASCII space) so cross-browser
    font fallback maintains strictly identical horizontal advance width.
    """
    sub_w = cols * 2
    sub_h = rows * 4
    # Each Braille dot covers (cell_aspect / 2) width by (1 / 4) height
    subpixel_aspect = (cell_aspect / 2.0) / 0.25
    canvas = _fit_inside_canvas(gray, sub_w, sub_h, pixel_aspect=subpixel_aspect)
    pixels = canvas.load()

    lines: list[str] = []
    for row in range(rows):
        chars: list[str] = []
        base_y = row * 4
        for col in range(cols):
            base_x = col * 2
            bits = 0
            for dy in range(4):
                for dx in range(2):
                    val = pixels[base_x + dx, base_y + dy]
                    is_dot = (val < threshold) if invert_for_dark_mode else (val >= threshold)
                    if is_dot:
                        bits |= _BRAILLE_BITS[dy][dx]
            chars.append(chr(_BRAILLE_BASE + bits))
        line = "".join(chars)
        assert len(line) == cols
        lines.append(line)

    return AsciiArtResult(lines=lines, mode="braille", cols=cols, rows=rows)


def _render_classic_ascii(
    gray: Image.Image,
    cols: int,
    rows: int,
    ramp: str = config.ASCII_RAMP,
    invert_for_dark_mode: bool = config.INVERT_FOR_DARK_MODE,
    cell_aspect: float = 0.52,
) -> AsciiArtResult:
    """Convert grayscale manga art into fixed-width classic ASCII characters."""
    canvas = _fit_inside_canvas(gray, cols, rows, pixel_aspect=cell_aspect)
    pixels = canvas.load()
    ramp_len = len(ramp)

    lines: list[str] = []
    for y in range(rows):
        row_chars: list[str] = []
        for x in range(cols):
            val = pixels[x, y]
            # In dark mode, black ink (0) maps to brightest/densest glyph ('@')
            # and white background (255) maps to space (' ').
            intensity = (255 - val) if invert_for_dark_mode else val
            # Gentle noise floor to keep paper background completely clean
            if intensity < 24:
                idx = 0
            else:
                idx = min(ramp_len - 1, int((intensity / 255.0) * ramp_len))
            row_chars.append(ramp[idx])
        line = "".join(row_chars)
        assert len(line) == cols
        lines.append(line)

    return AsciiArtResult(lines=lines, mode="ascii", cols=cols, rows=rows)


def image_to_ascii(
    image_path: Path | str = config.SOURCE_IMAGE,
    mode: RenderMode = config.ASCII_MODE,  # type: ignore[assignment]
    cols: int | None = None,
    rows: int | None = None,
    ramp: str = config.ASCII_RAMP,
    threshold: int = config.BRAILLE_THRESHOLD,
    invert_for_dark_mode: bool = config.INVERT_FOR_DARK_MODE,
) -> AsciiArtResult:
    """Public entry point: convert an image into crisp fixed-width ASCII or Braille art."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Source image not found: {path}")

    gray = _preprocess_manga(path)

    if mode == "braille":
        target_cols = cols or config.BRAILLE_COLS
        target_rows = rows or config.BRAILLE_ROWS
        return _render_braille(
            gray,
            cols=target_cols,
            rows=target_rows,
            threshold=threshold,
            invert_for_dark_mode=invert_for_dark_mode,
        )
    if mode == "ascii":
        target_cols = cols or config.CLASSIC_ASCII_COLS
        target_rows = rows or config.CLASSIC_ASCII_ROWS
        return _render_classic_ascii(
            gray,
            cols=target_cols,
            rows=target_rows,
            ramp=ramp,
            invert_for_dark_mode=invert_for_dark_mode,
        )
    raise ValueError(f"Unsupported mode {mode!r}; expected 'braille' or 'ascii'.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert an Oyasumi Punpun image into crisp ASCII or Unicode Braille art."
    )
    parser.add_argument(
        "image",
        nargs="?",
        default=str(config.SOURCE_IMAGE),
        help="Path to source image (default: assets/source_punpun.png)",
    )
    parser.add_argument(
        "--mode",
        choices=("braille", "ascii"),
        default=config.ASCII_MODE,
        help="Rendering mode (default: braille)",
    )
    parser.add_argument("--cols", type=int, default=None, help="Output column width")
    parser.add_argument("--rows", type=int, default=None, help="Output row height")
    parser.add_argument(
        "--threshold",
        type=int,
        default=config.BRAILLE_THRESHOLD,
        help="Braille luminance threshold 0-255",
    )
    args = parser.parse_args()

    result = image_to_ascii(
        image_path=args.image,
        mode=args.mode,
        cols=args.cols,
        rows=args.rows,
        threshold=args.threshold,
    )
    print(result.text)


if __name__ == "__main__":
    main()
