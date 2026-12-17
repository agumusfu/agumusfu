"""Central configuration for the Oyasumi Punpun GitHub Profile README generator."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
SOURCE_IMAGE = ASSETS_DIR / "source_punpun.png"
OUTPUT_SVG = ASSETS_DIR / "punpun-readme.svg"

# GitHub identity & profile metadata
GITHUB_USERNAME = "agumusfu"
DISPLAY_HANDLE = "agumusfu@sec-term"
ROLE_TAGLINE = "cybersecurity // offensive-defensive · automation · code"
SECURITY_INTERESTS = "appsec · vuln-mgmt · network-sec · python · c#"

# ASCII / Braille rendering configuration
# Supported modes: "braille" (2x4 sub-pixel Unicode Braille) | "ascii" (dense ramp)
ASCII_MODE = "braille"
ASCII_RAMP = " .:-=+*#%@"

# Grid dimensions tuned for the left manga panel inside a 960x500 SVG viewport
BRAILLE_COLS = 42
BRAILLE_ROWS = 34
CLASSIC_ASCII_COLS = 44
CLASSIC_ASCII_ROWS = 34

# Image preprocessing knobs (tuned for monochrome manga ink on light/transparent background)
INVERT_FOR_DARK_MODE = True
INK_THICKEN_PASSES = 1          # Protects fine manga outlines (beak, legs, shaft) when shrinking
BRAILLE_THRESHOLD = 165         # Luminance cutoff (0-255, higher = captures fainter gray lines)
CONTRAST_BOOST = 1.65           # Pre-quantization contrast multiplier
AUTO_CROP_PADDING = 0.03        # 3% quiet margin around ink bounding box

# SVG theme (GitHub Dark Mode monochrome manga palette)
THEME = {
    "bg_outer": "#0d1117",
    "bg_panel": "#0a0c10",
    "bg_inset": "#11151c",
    "border": "#262c36",
    "border_bright": "#484f58",
    "ink_bright": "#ffffff",
    "ink_primary": "#e6edf3",
    "ink_secondary": "#b1bac4",
    "ink_muted": "#8b949e",
    "ink_dim": "#484f58",
    "scanline": "#ffffff",
}

# Existential Oyasumi Punpun footer quotes (deterministic or rotating)
PUNPUN_QUOTES = [
    "Dear God, dear God, tinkle hoy...",
    "goodnight, punpun.",
    "even on quiet nights, the static keeps humming.",
]
DEFAULT_QUOTE = PUNPUN_QUOTES[0]
