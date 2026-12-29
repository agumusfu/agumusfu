"""Generate clickable Midnight Cyber-Noir animated SVG repository cards.

Outputs 4 companion SVG cards under `assets/repos/repo-1.svg` .. `repo-4.svg`
matching the Oyasumi Punpun + Violet Butterfly HUD aesthetic (pure CSS @keyframes,
zero JavaScript) and syncs the clickable 2x2 grid block inside `README.md`.

NOTE: Only writes inside the profile repository (`agumusfu/agumusfu`); never
modifies any other repository or coursework README.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from scripts import config
    from scripts.fetch_stats import RepoSpotlight
except ImportError:
    import config  # type: ignore
    from fetch_stats import RepoSpotlight  # type: ignore

CARD_WIDTH = 472
CARD_HEIGHT = 134

_LANG_COLORS = {
    "Python": "#c084fc",
    "C#": "#e879f9",
    "PowerShell": "#a855f7",
    "Shell": "#d8b4fe",
    "JavaScript": "#f0abfc",
    "TypeScript": "#c084fc",
    "Go": "#d8b4fe",
    "Rust": "#e879f9",
    "C++": "#a855f7",
    "C": "#a855f7",
}

_START_MARKER = "<!-- PUNPUN_REPOS:START -->"
_END_MARKER = "<!-- PUNPUN_REPOS:END -->"


def _xml(text: object) -> str:
    return escape(str(text))


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max(1, max_len - 1)] + "…"


def _wrap_description(desc: str, max_chars: int = 56, max_lines: int = 2) -> list[str]:
    clean = " ".join((desc or "").split())
    if not clean:
        return ["Cybersecurity & engineering project."]
    wrapped = textwrap.wrap(clean, width=max_chars)
    if len(wrapped) <= max_lines:
        return wrapped
    lines = wrapped[:max_lines]
    lines[-1] = _truncate(lines[-1], max_chars - 1)
    if not lines[-1].endswith("…"):
        lines[-1] = lines[-1].rstrip(" .,-") + "…"
    return lines


def build_repo_card_svg(repo: RepoSpotlight, index: int) -> str:
    """Render a single self-contained pure-CSS animated Midnight-Violet repo card."""
    t = config.THEME
    lang_dot = _LANG_COLORS.get(repo.language, t["violet_primary"])

    # Determine clean subtle corner tag
    cat_tag = config.REPO_CATEGORY_TAGS.get(repo.name)
    if repo.is_pinned and cat_tag:
        badge_text = f"◆ {cat_tag}"
    elif repo.is_pinned:
        badge_text = "◆ PINNED"
    elif cat_tag:
        badge_text = f"✦ {cat_tag}"
    else:
        badge_text = "✦ PUBLIC"

    title_str = _truncate(repo.name, 27)
    desc_lines = _wrap_description(repo.description, max_chars=56, max_lines=2)
    desc_svg = "\n".join(
        f'  <text x="22" y="{63 + i * 16}" class="repo-desc" xml:space="preserve">{_xml(line)}</text>'
        for i, line in enumerate(desc_lines)
    )

    # Stagger glow coordinates & shimmer timing subtly across the 2x2 grid
    aura_cx = 76 + (index % 2) * 320
    shimmer_delay = index * 1.9
    twinkle_delay = -0.6 * (index + 1)
    boot_delay = 0.08 + index * 0.10
    fork_label = "fork" if repo.forks == 1 else "forks"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CARD_WIDTH} {CARD_HEIGHT}" width="{CARD_WIDTH}" height="{CARD_HEIGHT}" role="img" aria-label="{_xml(repo.name)} repository card">
  <title>{_xml(repo.name)} — {_xml(repo.language)}</title>
  <defs>
    <linearGradient id="card-bg-{index}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#08090f"/>
      <stop offset="55%" stop-color="#0b0d17"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>

    <linearGradient id="card-border-{index}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4c2c7a"/>
      <stop offset="50%" stop-color="#252038"/>
      <stop offset="100%" stop-color="#1f2433"/>
    </linearGradient>

    <radialGradient id="card-aura-{index}" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#9333ea" stop-opacity="0.16"/>
      <stop offset="65%" stop-color="#6d28d9" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="#08090f" stop-opacity="0"/>
    </radialGradient>

    <linearGradient id="card-divider-{index}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#7c3aed" stop-opacity="0.45"/>
      <stop offset="70%" stop-color="#2b2440" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#1f2433" stop-opacity="0"/>
    </linearGradient>

    <linearGradient id="shimmer-{index}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#c084fc" stop-opacity="0"/>
      <stop offset="50%" stop-color="#f0abfc" stop-opacity="0.72"/>
      <stop offset="100%" stop-color="#c084fc" stop-opacity="0"/>
    </linearGradient>

    <clipPath id="card-clip-{index}">
      <rect x="1" y="1" width="{CARD_WIDTH - 2}" height="{CARD_HEIGHT - 2}" rx="9"/>
    </clipPath>
  </defs>

  <style><![CDATA[
    text {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, 'Liberation Mono', monospace;
    }}
    .repo-title {{
      font-size: 13.8px;
      font-weight: 700;
      fill: {t['ink_bright']};
      letter-spacing: 0.2px;
    }}
    .repo-tag {{
      font-size: 9px;
      font-weight: 600;
      fill: {t['violet_primary']};
      letter-spacing: 0.6px;
    }}
    .repo-desc {{
      font-size: 10.6px;
      fill: {t['ink_muted']};
    }}
    .repo-meta {{
      font-size: 10px;
      fill: {t['ink_secondary']};
    }}
    .repo-meta-dim {{
      font-size: 9.6px;
      fill: {t['ink_muted']};
    }}
    .repo-arrow {{
      font-size: 10.5px;
      fill: {t['violet_bright']};
    }}
    .card-boot {{
      animation: fade-in 0.35s ease-out {boot_delay:.2f}s backwards;
    }}
    .edge-shimmer {{
      animation: sweep-edge 8.5s ease-in-out {shimmer_delay:.1f}s infinite;
    }}
    .star-accent {{
      animation: twinkle 4.4s ease-in-out {twinkle_delay:.1f}s infinite;
    }}

    @keyframes fade-in {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}

    @keyframes sweep-edge {{
      0%, 72%, 100% {{ transform: translateX(-160px); opacity: 0; }}
      80% {{ opacity: 0.9; }}
      94% {{ opacity: 0.85; }}
      99% {{ transform: translateX(520px); opacity: 0; }}
    }}

    @keyframes twinkle {{
      0%, 100% {{ opacity: 0.85; }}
      50% {{ opacity: 0.25; }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      .edge-shimmer, .star-accent, .card-boot {{ animation: none; }}
    }}
  ]]></style>

  <!-- Card Canvas -->
  <rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{CARD_HEIGHT - 1}" rx="10"
        fill="url(#card-bg-{index})" stroke="url(#card-border-{index})" stroke-width="1"/>

  <g clip-path="url(#card-clip-{index})">
    <ellipse cx="{aura_cx}" cy="24" rx="145" ry="75" fill="url(#card-aura-{index})"/>
    <!-- Subtle top-edge violet shimmer sweep -->
    <rect x="0" y="0.5" width="120" height="1.6" fill="url(#shimmer-{index})" class="edge-shimmer"/>
  </g>

  <g class="card-boot">
    <!-- Left violet vertical accent tick -->
    <rect x="14" y="19" width="2.4" height="22" rx="1.2" fill="{t['violet_primary']}"/>

    <!-- Repository Title & Category Tag -->
    <text x="24" y="35" class="repo-title" xml:space="preserve">{_xml(title_str)}</text>
    <text x="{CARD_WIDTH - 18}" y="33" text-anchor="end" class="repo-tag star-accent" xml:space="preserve">{_xml(badge_text)}</text>

    <!-- Wrapped 2-line Description -->
{desc_svg}

    <!-- Subtle Hairline Divider -->
    <line x1="20" y1="98" x2="{CARD_WIDTH - 20}" y2="98" stroke="url(#card-divider-{index})" stroke-width="1"/>

    <!-- Footer Metadata -->
    <circle cx="25" cy="114.5" r="3.6" fill="{lang_dot}"/>
    <text x="35" y="118" class="repo-meta" xml:space="preserve">{_xml(repo.language)}</text>
    <text x="142" y="118" class="repo-meta-dim" xml:space="preserve"><tspan fill="{t['violet_bright']}">★</tspan> {repo.stars:,}  ·  {repo.forks:,} {fork_label}</text>
    <text x="{CARD_WIDTH - 18}" y="118" text-anchor="end" class="repo-meta-dim" xml:space="preserve">updated {_xml(repo.pushed_relative)} <tspan class="repo-arrow">↗</tspan></text>
  </g>
</svg>
"""


def generate_repo_cards(
    repos: list[RepoSpotlight],
    output_dir: Path | str = config.REPOS_ASSETS_DIR,
) -> list[tuple[RepoSpotlight, Path]]:
    """Generate individual clickable SVG cards for each showcase repository."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    generated: list[tuple[RepoSpotlight, Path]] = []
    for idx, repo in enumerate(repos[: config.REPO_CARD_COUNT]):
        svg_str = build_repo_card_svg(repo=repo, index=idx)
        card_path = out_dir / f"repo-{idx + 1}.svg"
        card_path.write_text(svg_str, encoding="utf-8")
        generated.append((repo, card_path))
    return generated


def sync_readme_repo_cards(
    cards: list[tuple[RepoSpotlight, Path]],
    readme_path: Path | str = config.README_PATH,
) -> None:
    """Update ONLY the clickable repo card block between markers in README.md."""
    path = Path(readme_path)
    if not path.exists() or not cards:
        return

    rows: list[str] = []
    for i in range(0, len(cards), 2):
        pair = cards[i : i + 2]
        links = []
        for repo, card_path in pair:
            rel_src = f"./assets/repos/{card_path.name}"
            url = repo.url or f"https://github.com/{config.GITHUB_USERNAME}/{repo.name}"
            links.append(
                f'  <a href="{url}"><img src="{rel_src}" alt="{repo.name}" width="49%" /></a>'
            )
        rows.append("\n".join(links))

    inner_html = "\n  <br />\n".join(rows)
    block = (
        f"{_START_MARKER}\n"
        f'<p align="center">\n'
        f"{inner_html}\n"
        f"</p>\n"
        f"{_END_MARKER}"
    )

    content = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(_START_MARKER)}.*?{re.escape(_END_MARKER)}",
        flags=re.DOTALL,
    )
    if pattern.search(content):
        updated = pattern.sub(block, content, count=1)
        path.write_text(updated, encoding="utf-8")
