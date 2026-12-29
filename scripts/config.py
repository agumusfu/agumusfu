"""Central configuration for the Oyasumi Punpun GitHub Profile README generator."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
REPOS_ASSETS_DIR = ASSETS_DIR / "repos"
SOURCE_IMAGE = ASSETS_DIR / "source_punpun.png"
OUTPUT_SVG = ASSETS_DIR / "punpun-readme.svg"
README_PATH = ROOT_DIR / "README.md"

# GitHub identity & profile metadata
GITHUB_USERNAME = "agumusfu"
DISPLAY_HANDLE = "agumusfu"
DISPLAY_HOST = "@sec-term"
ROLE_TAGLINE = "cybersecurity // offensive-defensive · automation · code"
SECURITY_INTERESTS = "appsec · vuln-mgmt · network-sec · python · c#"

# Showcase card ordering: GitHub pinned repos always take top priority, followed by
# these featured cybersecurity projects (so coursework repos never bury security work).
REPO_CARD_COUNT = 4
FEATURED_REPOS = [
    "SiberVarlikZafiyetYonetim",
    "codesentinel",
    "network-security-scorer",
    "offline-password-vault",
]

# Clean fallback descriptions used ONLY when a repository has no GitHub description set
REPO_FALLBACK_DESCRIPTIONS = {
    "SiberVarlikZafiyetYonetim": "Siber Varlık ve Zafiyet Yönetim Sistemi — asset & vulnerability tracking.",
    "codesentinel": "Enterprise-grade secret & malicious code scanner with GUI.",
    "network-security-scorer": "Automated network posture analysis & security risk scoring toolkit.",
    "offline-password-vault": "Local-first encrypted offline credential & secret storage vault.",
}

REPO_CATEGORY_TAGS = {
    "SiberVarlikZafiyetYonetim": "VULN-MGMT",
    "codesentinel": "APPSEC",
    "network-security-scorer": "NET-SEC",
    "offline-password-vault": "CRYPTO",
}

# ASCII / Braille rendering configuration
# Supported modes: "braille" (2x4 sub-pixel Unicode Braille) | "ascii" (dense ramp)
ASCII_MODE = "braille"
ASCII_RAMP = " .:-=+*#%@"

# Grid dimensions tuned for the open midnight-sky left scene inside a 960x520 SVG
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

# SVG theme (Midnight Cyber-Noir + Violet Butterfly Accent for GitHub Dark Mode)
THEME = {
    "bg_deep": "#08090e",
    "bg_outer": "#0d1117",
    "bg_glass": "#10131c",
    "border": "#1f2433",
    "border_violet": "#3b275c",
    "ink_bright": "#ffffff",
    "ink_primary": "#f0f4ff",
    "ink_secondary": "#c5cde0",
    "ink_muted": "#8b94ab",
    "ink_dim": "#525a70",
    "violet_bright": "#f0abfc",   # luminous orchid highlight (butterfly wing tips)
    "violet_primary": "#c084fc",  # signature electric lavender-violet
    "violet_mid": "#a855f7",      # core purple butterfly glow
    "violet_deep": "#7c3aed",     # ambient twilight aura / accents
    "violet_track": "#3d2e5c",    # crisp muted violet-indigo track for empty bar blocks
}

# Existential Oyasumi Punpun footer quotes
PUNPUN_QUOTES = [
    "Dear God, dear God, tinkle hoy...",
    "goodnight, punpun.",
    "chasing violet static beneath a quiet rain.",
]
DEFAULT_QUOTE = PUNPUN_QUOTES[0]
