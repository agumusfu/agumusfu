"""Generate a self-contained, pure-CSS animated Oyasumi Punpun Cyber-Noir SVG HUD.

Creative direction:
  - Open midnight-sky composition (no rigid manga box border)
  - Gently levitating Oyasumi Punpun Braille silhouette bathed in soft violet moonlight
  - Orbiting, wing-flapping purple ASCII-art butterfly with luminous violet dust trail
  - Sleek borderless cyber-noir GitHub telemetry stream on the right
  - Zero JavaScript: 100% GitHub-safe CSS @keyframes inside <style>
"""

from __future__ import annotations

import argparse
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from scripts import config
    from scripts.fetch_stats import GitHubStats, fetch_github_stats
    from scripts.generate_repo_cards import generate_repo_cards, sync_readme_repo_cards
    from scripts.image_to_ascii import AsciiArtResult, RenderMode, image_to_ascii
except ImportError:
    import config  # type: ignore
    from fetch_stats import GitHubStats, fetch_github_stats  # type: ignore
    from generate_repo_cards import generate_repo_cards, sync_readme_repo_cards  # type: ignore
    from image_to_ascii import AsciiArtResult, RenderMode, image_to_ascii  # type: ignore

SVG_WIDTH = 960
SVG_HEIGHT = 520

# Midnight rain streaks across the open nocturnal left sky (x, y_start, glyph, dur, delay, opacity, size, color)
_RAIN_DROPS: tuple[tuple[int, int, str, float, float, float, float, str], ...] = (
    (28, -12, "│", 6.8, -1.4, 0.24, 11.0, "#8b94ab"),
    (56, -24, "·", 8.5, -4.2, 0.34, 12.0, "#c084fc"),
    (88, -18, ":", 7.4, -2.8, 0.22, 11.0, "#8b94ab"),
    (124, -10, "│", 6.2, -5.1, 0.18, 10.0, "#7c3aed"),
    (162, -22, "·", 9.2, -0.7, 0.32, 12.0, "#e9d5ff"),
    (196, -15, ".", 7.9, -3.5, 0.26, 13.0, "#8b94ab"),
    (238, -26, "│", 6.5, -6.0, 0.20, 10.5, "#a855f7"),
    (276, -12, "·", 8.8, -2.2, 0.34, 12.0, "#c084fc"),
    (316, -20, ":", 7.1, -4.9, 0.22, 11.0, "#8b94ab"),
    (352, -16, "│", 6.9, -1.1, 0.20, 10.5, "#7c3aed"),
    (386, -24, "·", 9.5, -7.3, 0.28, 12.0, "#d8b4fe"),
    (404, -14, ".", 8.1, -3.9, 0.18, 12.0, "#8b94ab"),
)

# Subtle twinkling nocturnal stars in the upper-left sky (x, y, glyph, size, dur, delay, color)
_STARS: tuple[tuple[int, int, str, float, float, float, str], ...] = (
    (76, 46, "✦", 10.0, 4.2, -0.8, "#e9d5ff"),
    (142, 34, "·", 13.0, 5.5, -2.1, "#c084fc"),
    (284, 38, "✧", 10.5, 4.8, -3.4, "#d8b4fe"),
    (348, 56, "·", 12.0, 3.9, -1.5, "#a855f7"),
    (382, 92, "✦", 8.5, 5.2, -4.0, "#f0abfc"),
    (44, 136, "·", 11.0, 4.6, -2.7, "#c084fc"),
    (368, 224, "✧", 8.5, 6.1, -1.2, "#c084fc"),
    (52, 318, "·", 11.0, 5.0, -3.1, "#a855f7"),
    (376, 412, "✦", 8.0, 4.4, -0.4, "#d8b4fe"),
    (66, 434, "·", 12.0, 5.8, -2.2, "#8b94ab"),
)

# Detailed 12-line pure classic ASCII-art purple butterfly (centered around x=0, y=0)
# High-density classic ASCII linework & wing-vein shading (no gimmicky symbols)
_BUTTERFLY_ASCII: tuple[tuple[float, str, str], ...] = (
    (-33.0, "       _          _       ", "#fae8ff"),  # antennae tips
    (-27.0, "      '.\\        /.'      ", "#f5d0fe"),  # curved antennae
    (-21.0, "     .-'`\\      /`'-.     ", "#f5d0fe"),  # forewing leading edges
    (-15.0, "   .'  .-;\\    /;-.  '.   ", "#f0abfc"),  # upper forewing veins
    (-9.0,  "  /  .'   :\\  /:   '.  \\  ", "#e879f9"),  # broad forewing sweep
    (-3.0,  " |  :  ..::\\\\//::..  :  | ", "#e879f9"),  # dense inner wing shading
    (3.0,   "  \\  '.   ':\\/:'   .'  /  ", "#c084fc"),  # lower forewing taper
    (9.0,   "   '.  '-._/||\\._-'  .'   ", "#c084fc"),  # pinched butterfly waist
    (15.0,  "     `--./  ||  \\.--'     ", "#a855f7"),  # hindwing upper arch
    (21.0,  "       .' .'||'. '.       ", "#a855f7"),  # hindwing veins
    (27.0,  "      /  .' || '.  \\      ", "#9333ea"),  # scalloped hindwing sweep
    (33.0,  "      '._.' \\/ '._.'      ", "#7e22ce"),  # lower wing tips & tail
)


def _xml(text: object) -> str:
    """Strict XML text escaping (&, <, >)."""
    return escape(str(text))


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max(1, max_len - 1)] + "…"


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1_000_000:
        return f"{num_bytes / 1_000_000:.1f} MB"
    if num_bytes >= 1_000:
        return f"{num_bytes / 1_000:.1f} KB"
    return f"{num_bytes} B"


def _build_star_step_chart(
    counts: list[int],
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    """Render a glowing violet-silver stepped line chart for cumulative Star History."""
    series = counts if counts else [0] * 12
    n = len(series)
    max_val = max(series) if series else 0

    mid_y = y + height / 2.0
    bot_y = y + height
    guides = (
        f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + width:.1f}" y2="{y:.1f}" '
        f'stroke="#1c2030" stroke-width="1" stroke-dasharray="2,4"/>'
        f'<line x1="{x:.1f}" y1="{mid_y:.1f}" x2="{x + width:.1f}" y2="{mid_y:.1f}" '
        f'stroke="#1c2030" stroke-width="1" stroke-dasharray="2,4"/>'
        f'<line x1="{x:.1f}" y1="{bot_y:.1f}" x2="{x + width:.1f}" y2="{bot_y:.1f}" '
        f'stroke="#2b2440" stroke-width="1"/>'
    )

    if max_val <= 0:
        return (
            f"{guides}"
            f'<line x1="{x:.1f}" y1="{bot_y - 1:.1f}" x2="{x + width:.1f}" y2="{bot_y - 1:.1f}" '
            f'stroke="#a855f7" stroke-width="1.3" stroke-dasharray="4,3" opacity="0.85"/>'
            f'<circle cx="{x + width:.1f}" cy="{bot_y - 1:.1f}" r="2.6" fill="#e9d5ff"/>'
        )

    step_x = width / max(1, n - 1)
    line_pts: list[tuple[float, float]] = []
    for i, val in enumerate(series):
        px = x + i * step_x
        ratio = val / max_val
        py = bot_y - (ratio * (height - 4.0)) - 2.0
        if i > 0:
            line_pts.append((px, line_pts[-1][1]))
        line_pts.append((px, py))

    poly_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in line_pts)
    area_pts = f"{x:.1f},{bot_y:.1f} {poly_str} {x + width:.1f},{bot_y:.1f}"
    end_x, end_y = line_pts[-1]

    return (
        f"{guides}"
        f'<polygon points="{area_pts}" fill="url(#violet-area-grad)"/>'
        f'<polyline points="{poly_str}" fill="none" stroke="url(#violet-line-grad)" '
        f'stroke-width="1.7" stroke-linejoin="miter"/>'
        f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="3.8" fill="#a855f7" opacity="0.35"/>'
        f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="2.2" fill="#f5d0fe"/>'
    )


def _build_activity_bars(
    sparkline: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    """Render a sleek 14-column violet equalizer bar graph for 30-day commit pulse."""
    blocks = "▁▂▃▄▅▆▇█"
    chars = list(sparkline) if sparkline else ["▁"] * 14
    n = len(chars)
    gap = 3.0
    bar_w = max(4.0, (width - gap * (n - 1)) / n)
    bot_y = y + height

    parts = [
        f'<line x1="{x:.1f}" y1="{bot_y:.1f}" x2="{x + width:.1f}" y2="{bot_y:.1f}" '
        f'stroke="#2b2440" stroke-width="1"/>'
    ]
    for i, ch in enumerate(chars):
        level = blocks.find(ch)
        if level < 0:
            level = 0
        ratio = (level / 7.0) if level > 0 else 0.08
        bh = max(2.2, ratio * (height - 2.0))
        bx = x + i * (bar_w + gap)
        by = bot_y - bh
        if level >= 5:
            fill = "url(#bar-high-grad)"
        elif level >= 2:
            fill = "#9333ea"
        elif level >= 1:
            fill = "#5b3a8c"
        else:
            fill = "#1f1b2e"
        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
            f'rx="1.5" fill="{fill}"/>'
        )
    return "".join(parts)


def _render_ascii_butterfly() -> str:
    """Build the glowing, detailed 12-line classic ASCII purple butterfly + violet dust trail."""
    lines_svg: list[str] = []
    for dy, raw_line, color in _BUTTERFLY_ASCII:
        lines_svg.append(
            f'          <text x="0" y="{dy:.1f}" text-anchor="middle" '
            f'fill="{color}" class="butterfly-ascii" xml:space="preserve">{_xml(raw_line)}</text>'
        )
    wings_block = "\n".join(lines_svg)

    # Four delayed stardust particles riding the exact same orbit behind the butterfly
    trails = [
        ("✦", -0.38, 0.88, 10.0, "#f5d0fe"),
        ("✧", -0.78, 0.65, 9.0, "#f0abfc"),
        ("·", -1.22, 0.48, 13.0, "#c084fc"),
        ("°", -1.68, 0.30, 10.5, "#a855f7"),
    ]
    trail_nodes: list[str] = []
    for glyph, delay, opacity, size, color in trails:
        trail_nodes.append(
            f'      <g class="butterfly-orbit" style="animation-delay:{delay:.2f}s">\n'
            f'        <text x="0" y="3" text-anchor="middle" font-size="{size:.1f}" '
            f'fill="{color}" opacity="{opacity:.2f}" class="butterfly-trail">{_xml(glyph)}</text>\n'
            f"      </g>"
        )
    trails_svg = "\n".join(trail_nodes)

    return f"""    <!-- DETAILED 12-LINE PURPLE ASCII-ART BUTTERFLY + LUMINOUS DUST TRAIL ORBITING PUNPUN -->
    <g class="boot-2" aria-label="Animated detailed purple ASCII butterfly orbiting Punpun">
{trails_svg}
      <g class="butterfly-orbit">
        <circle cx="0" cy="0" r="42" fill="url(#butterfly-halo)" class="halo-pulse"/>
        <g class="butterfly-flap">
{wings_block}
        </g>
      </g>
    </g>"""


def _render_nocturnal_scene(art: AsciiArtResult) -> str:
    """Build the open left-side nocturnal Punpun scene with moonlight, stars, rain, and butterfly."""
    center_x = 205.0
    row_count = max(1, len(art.lines))
    top_y = 78.0
    line_step = min(11.3, 384.0 / row_count)
    css_class = "punpun-braille" if art.mode == "braille" else "punpun-ascii"

    art_lines: list[str] = []
    for idx, raw_line in enumerate(art.lines):
        ly = top_y + idx * line_step
        art_lines.append(
            f'        <text x="{center_x:.1f}" y="{ly:.1f}" text-anchor="middle" '
            f'class="{css_class}" xml:space="preserve">{_xml(raw_line)}</text>'
        )
    punpun_block = "\n".join(art_lines)

    star_nodes = "\n".join(
        f'      <text x="{x}" y="{y}" font-size="{size:.1f}" fill="{color}" '
        f'class="star-twinkle" style="animation-duration:{dur:.1f}s;animation-delay:{delay:.1f}s">'
        f"{_xml(glyph)}</text>"
        for x, y, glyph, size, dur, delay, color in _STARS
    )

    rain_nodes = "\n".join(
        f'      <text x="{x}" y="{y}" font-size="{size:.1f}" fill="{color}" opacity="{opacity:.2f}" '
        f'class="rain-drop" style="animation-duration:{dur:.1f}s;animation-delay:{delay:.1f}s">'
        f"{_xml(glyph)}</text>"
        for x, y, glyph, dur, delay, opacity, size, color in _RAIN_DROPS
    )

    butterfly_svg = _render_ascii_butterfly()

    return f"""  <!-- LEFT SCENE: OPEN MIDNIGHT SKY + FLOATING PUNPUN + PURPLE ASCII BUTTERFLY -->
  <g clip-path="url(#left-scene-clip)">
    <!-- Ambient twilight & moonlight violet glows -->
    <ellipse cx="204" cy="238" rx="195" ry="205" fill="url(#twilight-aura)"/>
    <ellipse cx="222" cy="296" rx="95" ry="110" fill="url(#orchid-haze)"/>

    <!-- Minimalist Crescent Moon (top-left sky) -->
    <g class="boot-1" opacity="0.92">
      <circle cx="44" cy="58" r="18" fill="url(#moon-halo)"/>
      <circle cx="44" cy="58" r="9.5" fill="#e9d5ff" mask="url(#crescent-mask)"/>
    </g>

    <!-- Twinkling Nocturnal Stars -->
    <g aria-hidden="true">
{star_nodes}
    </g>

    <!-- Midnight Rain Streaks -->
    <g aria-hidden="true">
{rain_nodes}
    </g>

    <!-- Soft violet shadow beneath floating Punpun -->
    <ellipse cx="244" cy="466" rx="58" ry="6" fill="url(#ground-shadow)" class="shadow-breathe"/>

    <!-- Gently Levitating Oyasumi Punpun (No rigid panel box) -->
    <g class="boot-1">
      <g class="punpun-float">
        <g class="punpun-glitch">
{punpun_block}
        </g>
      </g>
    </g>

{butterfly_svg}
  </g>"""


def _render_right_hud(stats: GitHubStats) -> str:
    """Build the sleek borderless cyber-noir telemetry stream on the right side."""
    x0 = 444
    x_right = 934
    t = config.THEME

    # 3x2 borderless architectural stat ribbon with violet vertical accent ticks
    metrics = [
        ("COMMITS (YR/ALL)", f"{stats.commits_year:,} / {stats.commits_all_time:,}"),
        ("STREAK (CUR/MAX)", f"{stats.current_streak}d / {stats.longest_streak}d"),
        ("PULSE (30D/LAST)", f"{stats.commits_last_30d} · {stats.last_commit_relative}"),
        ("PUBLIC REPOS", f"{stats.public_repos:,}"),
        ("TOTAL STARS", f"★ {stats.total_stars:,}"),
        ("FOLLOWERS", f"{stats.followers:,}"),
    ]

    metric_nodes: list[str] = []
    for idx, (label, val) in enumerate(metrics):
        col = idx % 3
        row = idx // 3
        mx = x0 + col * 168
        my = 128 + row * 43
        tick_color = t["violet_primary"] if row == 0 else t["violet_deep"]
        metric_nodes.append(
            f'      <rect x="{mx}" y="{my + 2}" width="2" height="28" rx="1" fill="{tick_color}"/>'
            f'<text x="{mx + 10}" y="{my + 12}" class="metric-label" xml:space="preserve">{_xml(label)}</text>'
            f'<text x="{mx + 10}" y="{my + 28}" class="metric-value" xml:space="preserve">{_xml(val)}</text>'
        )
    metrics_svg = "\n".join(metric_nodes)

    # Dual telemetry waveforms (Star History + 30D Activity Pulse)
    star_chart = _build_star_step_chart(
        stats.star_history_counts, x=458, y=250, width=216, height=27
    )
    activity_bars = _build_activity_bars(
        stats.activity_30d_sparkline, x=704, y=250, width=216, height=27
    )
    start_lbl, end_lbl = stats.star_history_labels
    star_status = (
        f"peak {max(stats.star_history_counts)}★"
        if stats.total_stars > 0
        else "awaiting first ★"
    )

    # Top Languages with dual-tone violet/indigo ASCII progress bars
    lang_rows: list[str] = []
    langs = stats.top_languages[:5]
    bar_width = 18
    if not langs:
        lang_rows.append(
            f'      <text x="{x0}" y="340" class="muted-mono" xml:space="preserve">'
            f"no language telemetry yet</text>"
        )
    else:
        for i, lang in enumerate(langs):
            ly = 335 + i * 14.5
            lname = _truncate(lang.name, 11)
            clamped = max(0.0, min(100.0, lang.percent))
            filled_n = int(round((clamped / 100.0) * bar_width))
            if clamped > 0 and filled_n == 0:
                filled_n = 1
            filled_str = "█" * filled_n
            empty_str = "░" * (bar_width - filled_n)
            pct_str = f"{lang.percent:5.1f}%"
            size_str = _format_bytes(lang.bytes_count)
            lang_rows.append(
                f'      <text x="{x0}" y="{ly:.1f}" class="lang-row" xml:space="preserve">'
                f'{_xml(f"{lname:<11}")} <tspan fill="#525a70">[</tspan>'
                f'<tspan fill="{t["violet_primary"]}">{filled_str}</tspan>'
                f'<tspan fill="{t["violet_track"]}">{empty_str}</tspan>'
                f'<tspan fill="#525a70">]</tspan> '
                f'<tspan fill="{t["ink_primary"]}">{_xml(pct_str)}</tspan></text>'
                f'<text x="{x_right}" y="{ly:.1f}" text-anchor="end" class="lang-bytes" xml:space="preserve">{_xml(size_str)}</text>'
            )
        if len(langs) <= 3:
            note_y = 335 + len(langs) * 14.5 + 8
            lang_rows.append(
                f'      <text x="{x0}" y="{note_y:.1f}" class="sec-note" xml:space="preserve">'
                f'<tspan fill="{t["violet_primary"]}">sec_stack ::</tspan> {_xml(config.SECURITY_INTERESTS)}</text>'
            )
    langs_svg = "\n".join(lang_rows)

    # Top 3 Pinned / Active Repos Spotlight
    repo_rows: list[str] = []
    repos = stats.top_repos[:3]
    for i, repo in enumerate(repos):
        ry_row = 435 + i * 18.5
        rname = _truncate(repo.name, 28)
        pin_mark = "◆" if repo.is_pinned else "▸"
        pin_badge = " [PIN]" if repo.is_pinned else ""
        lang_tag = f"[{_truncate(repo.language, 12)}]"
        star_tag = f"★ {repo.stars:,}"
        if i % 2 == 0:
            repo_rows.append(
                f'      <rect x="{x0 - 6}" y="{ry_row - 11.5:.1f}" width="502" height="16.5" rx="3" '
                f'fill="#141122" opacity="0.68"/>'
            )
        repo_rows.append(
            f'      <text x="{x0}" y="{ry_row:.1f}" class="repo-name" xml:space="preserve">'
            f'<tspan fill="{t["violet_primary"]}">{pin_mark}</tspan> {_xml(f"{rname}{pin_badge}")}</text>'
            f'<text x="868" y="{ry_row:.1f}" text-anchor="end" class="repo-lang" xml:space="preserve">{_xml(lang_tag)}</text>'
            f'<text x="{x_right}" y="{ry_row:.1f}" text-anchor="end" class="repo-stars" xml:space="preserve">{_xml(star_tag)}</text>'
        )
    repos_svg = "\n".join(repo_rows)

    return f"""  <!-- RIGHT STREAM: BORDERLESS CYBER-NOIR TELEMETRY HUD -->
  <g>
    <!-- Section 1: Clean Identity Header -->
    <g class="boot-2">
      <text x="{x0}" y="78" class="handle-title" xml:space="preserve">{_xml(config.DISPLAY_HANDLE)}<tspan class="handle-host">{_xml(config.DISPLAY_HOST)}</tspan> <tspan class="cursor">_</tspan></text>
      <text x="{x0}" y="100" class="tagline" xml:space="preserve">{_xml(config.ROLE_TAGLINE)}</text>
      <line x1="{x0}" y1="114" x2="{x_right}" y2="114" stroke="url(#h-divider-grad)" stroke-width="1"/>
    </g>

    <!-- Section 2: Architectural Telemetry Ribbon -->
    <g class="boot-3">
{metrics_svg}
    </g>

    <!-- Section 3: Star History & 30D Activity Pulse -->
    <g class="boot-4">
      <rect x="{x0}" y="226" width="490" height="75" rx="6"
            fill="#0d101a" stroke="#221d36" stroke-width="1"/>
      <line x1="689" y1="235" x2="689" y2="292" stroke="#221d36" stroke-width="1"/>

      <!-- Left: Star History -->
      <text x="458" y="241" class="chart-title" xml:space="preserve">STAR_HISTORY</text>
      <text x="674" y="241" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"{start_lbl}..{end_lbl}")}</text>
      {star_chart}
      <text x="458" y="292" class="spark-unicode" xml:space="preserve">[{_xml(stats.star_history_sparkline)}]</text>
      <text x="674" y="292" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(star_status)}</text>

      <!-- Right: 30D Activity Pulse -->
      <text x="704" y="241" class="chart-title" xml:space="preserve">ACTIVITY_PULSE (30D)</text>
      <text x="920" y="241" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"{stats.commits_last_30d} commits")}</text>
      {activity_bars}
      <text x="704" y="292" class="spark-unicode" xml:space="preserve">[{_xml(stats.activity_30d_sparkline)}]</text>
      <text x="920" y="292" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"last: {stats.last_commit_relative}")}</text>
    </g>

    <!-- Section 4: Top Languages Spectrum -->
    <g class="boot-5">
      <text x="{x0}" y="320" class="section-heading" xml:space="preserve"><tspan fill="{t['violet_primary']}">✦</tspan> TOP_LANGUAGES</text>
      <text x="{x_right}" y="320" text-anchor="end" class="section-sub" xml:space="preserve">[byte weight]</text>
{langs_svg}
    </g>

    <!-- Section 5: Repository Spotlight -->
    <g class="boot-6">
      <line x1="{x0}" y1="402" x2="{x_right}" y2="402" stroke="url(#h-divider-grad)" stroke-width="1"/>
      <text x="{x0}" y="417" class="section-heading" xml:space="preserve"><tspan fill="{t['violet_primary']}">✦</tspan> REPO_SPOTLIGHT</text>
      <text x="{x_right}" y="417" text-anchor="end" class="section-sub" xml:space="preserve">[pinned / active]</text>
{repos_svg}
    </g>
  </g>"""


def build_svg(
    stats: GitHubStats,
    art: AsciiArtResult,
    quote: str = config.DEFAULT_QUOTE,
) -> str:
    """Assemble the complete self-contained SVG document."""
    t = config.THEME
    source_tag = stats.data_source.upper()
    left_scene_svg = _render_nocturnal_scene(art)
    right_hud_svg = _render_right_hud(stats)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" aria-label="{_xml(stats.username)} Oyasumi Punpun Violet Butterfly Cyber-Noir GitHub HUD">
  <title>{_xml(stats.username)} — Oyasumi Punpun &amp; Violet Butterfly Telemetry HUD</title>
  <defs>
    <!-- Deep midnight canvas gradient -->
    <linearGradient id="bg-canvas" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#07080e"/>
      <stop offset="48%" stop-color="#0b0d16"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>

    <!-- Subtle violet-to-slate outer border -->
    <linearGradient id="frame-border-grad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4c2c7a"/>
      <stop offset="45%" stop-color="#252238"/>
      <stop offset="100%" stop-color="#1f2433"/>
    </linearGradient>

    <!-- Fading vertical atmospheric divider -->
    <linearGradient id="v-divider-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#7c3aed" stop-opacity="0"/>
      <stop offset="25%" stop-color="#7c3aed" stop-opacity="0.45"/>
      <stop offset="75%" stop-color="#4c2c7a" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#7c3aed" stop-opacity="0"/>
    </linearGradient>

    <!-- Fading horizontal violet hairline -->
    <linearGradient id="h-divider-grad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#7c3aed" stop-opacity="0.55"/>
      <stop offset="65%" stop-color="#2b2440" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="#1f2433" stop-opacity="0"/>
    </linearGradient>

    <!-- Ambient twilight violet aura behind Punpun's umbrella -->
    <radialGradient id="twilight-aura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#9333ea" stop-opacity="0.20"/>
      <stop offset="52%" stop-color="#6d28d9" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="#08090e" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="orchid-haze" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#e879f9" stop-opacity="0.11"/>
      <stop offset="65%" stop-color="#a855f7" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="#08090e" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="moon-halo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#e9d5ff" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#a855f7" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="butterfly-halo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#e879f9" stop-opacity="0.38"/>
      <stop offset="50%" stop-color="#a855f7" stop-opacity="0.15"/>
      <stop offset="100%" stop-color="#7c3aed" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="ground-shadow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#a855f7" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#08090e" stop-opacity="0"/>
    </radialGradient>

    <!-- Chart gradients -->
    <linearGradient id="violet-area-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#c084fc" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#7c3aed" stop-opacity="0.01"/>
    </linearGradient>

    <linearGradient id="violet-line-grad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#9333ea"/>
      <stop offset="60%" stop-color="#c084fc"/>
      <stop offset="100%" stop-color="#f5d0fe"/>
    </linearGradient>

    <linearGradient id="bar-high-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#f0abfc"/>
      <stop offset="100%" stop-color="#9333ea"/>
    </linearGradient>

    <!-- Crisp crescent moon mask -->
    <mask id="crescent-mask">
      <rect x="28" y="42" width="32" height="32" fill="white"/>
      <circle cx="49" cy="55" r="8.2" fill="black"/>
    </mask>

    <!-- Subtle starfield grain clipped to left scene -->
    <clipPath id="left-scene-clip">
      <rect x="4" y="4" width="414" height="482" rx="10"/>
    </clipPath>
  </defs>

  <style><![CDATA[
    text {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, 'Liberation Mono', monospace;
    }}
    .top-meta {{
      font-size: 9.5px;
      fill: {t['ink_dim']};
      letter-spacing: 0.6px;
    }}
    .live-dot {{
      fill: {t['violet_primary']};
      animation: live-pulse 2.4s ease-in-out infinite;
    }}
    .punpun-braille {{
      font-family: 'Segoe UI Symbol', 'Apple Braille', 'Noto Sans Symbols 2', 'DejaVu Sans Mono', 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
      font-size: 10.7px;
      fill: {t['ink_primary']};
      letter-spacing: 0px;
    }}
    .punpun-ascii {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
      font-size: 10px;
      fill: {t['ink_primary']};
      letter-spacing: 0.2px;
    }}
    .butterfly-ascii {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
      font-size: 6.4px;
      font-weight: 700;
      letter-spacing: 0px;
    }}
    .butterfly-trail {{
      font-family: 'JetBrains Mono', Consolas, monospace;
    }}
    .prompt-cmd {{
      font-size: 11px;
      fill: {t['ink_muted']};
    }}
    .handle-title {{
      font-size: 22px;
      font-weight: 700;
      fill: {t['ink_bright']};
      letter-spacing: 0.3px;
    }}
    .handle-host {{
      font-size: 13.5px;
      font-weight: 500;
      fill: {t['violet_primary']};
    }}
    .sec-badge {{
      font-size: 9.2px;
      font-weight: 700;
      fill: {t['violet_bright']};
      letter-spacing: 0.9px;
    }}
    .tagline {{
      font-size: 10.3px;
      fill: {t['ink_muted']};
    }}
    .metric-label {{
      font-size: 8.4px;
      fill: {t['ink_muted']};
      letter-spacing: 0.6px;
    }}
    .metric-value {{
      font-size: 12.5px;
      font-weight: 700;
      fill: {t['ink_primary']};
    }}
    .chart-title {{
      font-size: 9.3px;
      font-weight: 700;
      fill: {t['ink_primary']};
      letter-spacing: 0.5px;
    }}
    .chart-meta {{
      font-size: 8.8px;
      fill: {t['ink_muted']};
    }}
    .spark-unicode {{
      font-size: 9.3px;
      fill: {t['violet_primary']};
    }}
    .section-heading {{
      font-size: 10px;
      font-weight: 700;
      fill: {t['ink_secondary']};
      letter-spacing: 0.7px;
    }}
    .section-sub {{
      font-size: 9px;
      fill: {t['ink_dim']};
    }}
    .lang-row {{
      font-size: 11px;
      fill: {t['ink_primary']};
    }}
    .lang-bytes {{
      font-size: 9.3px;
      fill: {t['ink_muted']};
    }}
    .sec-note {{
      font-size: 9.8px;
      fill: {t['ink_muted']};
    }}
    .muted-mono {{
      font-size: 10.5px;
      fill: {t['ink_muted']};
    }}
    .repo-name {{
      font-size: 11px;
      fill: {t['ink_primary']};
    }}
    .repo-lang {{
      font-size: 9.8px;
      fill: {t['ink_muted']};
    }}
    .repo-stars {{
      font-size: 10.3px;
      font-weight: 600;
      fill: {t['violet_bright']};
    }}
    .footer-quote {{
      font-size: 10.3px;
      fill: #a295be;
      font-style: italic;
    }}
    .footer-sync {{
      font-size: 9.2px;
      fill: {t['ink_dim']};
      letter-spacing: 0.4px;
    }}

    /* === PURE CSS ANIMATIONS === */
    .cursor {{
      fill: {t['violet_bright']};
      animation: blink 1.05s steps(1, end) infinite;
    }}
    .punpun-float {{
      animation: levitate 6.5s ease-in-out infinite;
    }}
    .punpun-glitch {{
      animation: manga-shimmer 9s steps(1, end) infinite;
    }}
    .shadow-breathe {{
      transform-box: fill-box;
      transform-origin: center;
      animation: shadow-pulse 6.5s ease-in-out infinite;
    }}
    .butterfly-orbit {{
      animation: orbit-punpun 14s cubic-bezier(0.42, 0.08, 0.58, 0.92) infinite;
    }}
    .butterfly-flap {{
      animation: wing-flap 0.44s ease-in-out infinite;
    }}
    .halo-pulse {{
      animation: halo-glow 0.88s ease-in-out infinite;
    }}
    .rain-drop {{
      animation-name: rain-fall;
      animation-timing-function: linear;
      animation-iteration-count: infinite;
    }}
    .star-twinkle {{
      animation-name: twinkle;
      animation-timing-function: ease-in-out;
      animation-iteration-count: infinite;
    }}

    /* Staggered opacity-only boot reveal (prevents Chromium wide-group tile clipping) */
    .boot-1 {{ animation: boot-in 0.36s ease-out 0.04s backwards; }}
    .boot-2 {{ animation: boot-in 0.36s ease-out 0.12s backwards; }}
    .boot-3 {{ animation: boot-in 0.36s ease-out 0.20s backwards; }}
    .boot-4 {{ animation: boot-in 0.36s ease-out 0.28s backwards; }}
    .boot-5 {{ animation: boot-in 0.36s ease-out 0.36s backwards; }}
    .boot-6 {{ animation: boot-in 0.36s ease-out 0.44s backwards; }}
    .boot-7 {{ animation: boot-in 0.36s ease-out 0.52s backwards; }}

    @keyframes blink {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}

    @keyframes live-pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.25; }}
    }}

    @keyframes levitate {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-6px); }}
    }}

    @keyframes shadow-pulse {{
      0%, 100% {{ opacity: 0.85; transform: scaleX(1); }}
      50% {{ opacity: 0.45; transform: scaleX(0.84); }}
    }}

    @keyframes manga-shimmer {{
      0%, 93%, 100% {{ transform: translate(0px, 0px); opacity: 1; }}
      94.5% {{ transform: translate(1.4px, 0px); opacity: 0.84; }}
      96% {{ transform: translate(-1.1px, 0.4px); opacity: 0.94; }}
      97.5% {{ transform: translate(0px, 0px); opacity: 1; }}
    }}

    /* Graceful 3D-feel figure-8 orbit around Punpun's umbrella, face, and floating silhouette */
    @keyframes orbit-punpun {{
      0%   {{ transform: translate(318px, 246px) rotate(-14deg) scale(1.04); opacity: 1; }}
      14%  {{ transform: translate(352px, 146px) rotate(-24deg) scale(0.92); opacity: 0.92; }}
      28%  {{ transform: translate(238px, 68px)  rotate(-6deg)  scale(0.84); opacity: 0.82; }}
      43%  {{ transform: translate(92px, 114px)  rotate(18deg)  scale(0.90); opacity: 0.90; }}
      58%  {{ transform: translate(88px, 266px)  rotate(20deg)  scale(1.06); opacity: 1; }}
      73%  {{ transform: translate(178px, 368px) rotate(-10deg) scale(1.08); opacity: 1; }}
      87%  {{ transform: translate(324px, 344px) rotate(-24deg) scale(0.98); opacity: 0.96; }}
      100% {{ transform: translate(318px, 246px) rotate(-14deg) scale(1.04); opacity: 1; }}
    }}

    @keyframes wing-flap {{
      0%, 100% {{ transform: scaleX(1) scaleY(1); }}
      50% {{ transform: scaleX(0.30) scaleY(1.06); }}
    }}

    @keyframes halo-glow {{
      0%, 100% {{ opacity: 0.92; }}
      50% {{ opacity: 0.45; }}
    }}

    @keyframes rain-fall {{
      0% {{ transform: translateY(0px); opacity: 0; }}
      14% {{ opacity: 0.34; }}
      84% {{ opacity: 0.24; }}
      100% {{ transform: translateY(490px); opacity: 0; }}
    }}

    @keyframes twinkle {{
      0%, 100% {{ opacity: 0.85; }}
      50% {{ opacity: 0.16; }}
    }}

    @keyframes boot-in {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      .punpun-float, .punpun-glitch, .shadow-breathe,
      .butterfly-orbit, .butterfly-flap, .halo-pulse,
      .rain-drop, .star-twinkle, .live-dot {{
        animation: none;
      }}
      .butterfly-orbit {{
        transform: translate(318px, 246px) rotate(-14deg);
      }}
      .boot-1, .boot-2, .boot-3, .boot-4, .boot-5, .boot-6, .boot-7 {{
        animation: none;
      }}
    }}
  ]]></style>

  <!-- Outer Seamless Midnight Frame -->
  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="12"
        fill="url(#bg-canvas)" stroke="url(#frame-border-grad)" stroke-width="1"/>

  <!-- Subtle Top Atmospheric Meta -->
  <text x="24" y="25" class="top-meta" xml:space="preserve">oyasumi.punpun // midnight.rain</text>
  <text x="934" y="25" text-anchor="end" class="top-meta" xml:space="preserve">SEC-HUD // <tspan class="live-dot">●</tspan> SYNCED</text>

{left_scene_svg}

  <!-- Subtle Fading Violet Atmospheric Divider -->
  <line x1="422" y1="36" x2="422" y2="478" stroke="url(#v-divider-grad)" stroke-width="1"/>
  <text x="422" y="258" text-anchor="middle" font-size="8" fill="{t['violet_primary']}" opacity="0.65">◆</text>

{right_hud_svg}

  <!-- Poetic Minimal Footer -->
  <line x1="20" y1="487" x2="{SVG_WIDTH - 20}" y2="487" stroke="url(#h-divider-grad)" stroke-width="1"/>
  <text x="24" y="506" class="footer-quote boot-7" xml:space="preserve">☾  &quot;{_xml(quote)}&quot;</text>
  <text x="934" y="506" text-anchor="end" class="footer-sync boot-7" xml:space="preserve">LAST_SYNC: {_xml(stats.synced_at_utc)}  ·  SRC: {_xml(source_tag)}</text>
</svg>
"""


def generate_dashboard(
    image_path: Path | str = config.SOURCE_IMAGE,
    output_path: Path | str = config.OUTPUT_SVG,
    username: str = config.GITHUB_USERNAME,
    mode: RenderMode = config.ASCII_MODE,  # type: ignore[assignment]
    quote: str = config.DEFAULT_QUOTE,
    use_fallback: bool = False,
    with_repo_cards: bool = True,
) -> Path:
    """Run full pipeline: image -> ASCII/Braille + live GitHub stats -> animated SVGs."""
    art = image_to_ascii(image_path=image_path, mode=mode)
    stats = fetch_github_stats(username=username, use_fallback_only=use_fallback)
    svg_content = build_svg(stats=stats, art=art, quote=quote)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_content, encoding="utf-8")

    # Also regenerate clickable 2x2 repo cards & sync README block when updating the default output
    is_default_target = out.resolve() == config.OUTPUT_SVG.resolve()
    if with_repo_cards and is_default_target and stats.showcase_repos:
        cards = generate_repo_cards(stats.showcase_repos, output_dir=config.REPOS_ASSETS_DIR)
        sync_readme_repo_cards(cards, readme_path=config.README_PATH)
        print(f"[generate_svg] Wrote {len(cards)} clickable repo cards -> {config.REPOS_ASSETS_DIR}")

    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the animated Oyasumi Punpun Violet Butterfly GitHub Profile SVG."
    )
    parser.add_argument("--user", default=config.GITHUB_USERNAME, help="GitHub username")
    parser.add_argument(
        "--image", default=str(config.SOURCE_IMAGE), help="Source Punpun image path"
    )
    parser.add_argument(
        "--output", default=str(config.OUTPUT_SVG), help="Output SVG file path"
    )
    parser.add_argument(
        "--mode",
        choices=("braille", "ascii"),
        default=config.ASCII_MODE,
        help="ASCII art rendering mode",
    )
    parser.add_argument("--quote", default=config.DEFAULT_QUOTE, help="Footer quote")
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="Use offline fallback metrics instead of live GitHub API",
    )
    args = parser.parse_args()

    out = generate_dashboard(
        image_path=args.image,
        output_path=args.output,
        username=args.user,
        mode=args.mode,
        quote=args.quote,
        use_fallback=args.fallback,
    )
    print(f"[generate_svg] Wrote animated SVG dashboard -> {out}")


if __name__ == "__main__":
    main()
