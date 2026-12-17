"""Generate a self-contained, pure-CSS animated Oyasumi Punpun SVG GitHub HUD.

Zero JavaScript: all animations (cursor blink, atmospheric rain/dust drift,
CRT scanline sweep, intermittent manga jitter, staggered boot reveal) use
GitHub-safe CSS @keyframes inside the SVG <style> block.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from scripts import config
    from scripts.fetch_stats import GitHubStats, fetch_github_stats
    from scripts.image_to_ascii import AsciiArtResult, RenderMode, image_to_ascii
except ImportError:
    import config  # type: ignore
    from fetch_stats import GitHubStats, fetch_github_stats  # type: ignore
    from image_to_ascii import AsciiArtResult, RenderMode, image_to_ascii  # type: ignore

SVG_WIDTH = 960
SVG_HEIGHT = 520

# Deterministic atmospheric rain/dust/star particles (x, y_start, glyph, dur_s, delay_s, opacity, size)
# Includes gentle raindrops around Punpun's umbrella (left column) and ambient static across the HUD.
_PARTICLES: tuple[tuple[int, int, str, float, float, float, float], ...] = (
    (42, -10, "·", 9.5, -2.1, 0.34, 12.0),
    (78, -20, ".", 11.2, -6.4, 0.28, 13.0),
    (112, -15, "·", 8.4, -1.2, 0.30, 11.0),
    (148, -25, "*", 13.5, -8.7, 0.22, 10.0),
    (186, -12, "·", 10.1, -4.5, 0.32, 12.0),
    (226, -18, ".", 9.0, -7.2, 0.26, 13.0),
    (264, -10, "+", 14.2, -3.6, 0.18, 10.0),
    (302, -22, "·", 8.8, -5.9, 0.34, 12.0),
    (342, -14, ".", 11.8, -0.8, 0.28, 13.0),
    (366, -16, "·", 10.4, -9.1, 0.24, 11.0),
    (438, -20, "·", 12.6, -4.0, 0.18, 11.0),
    (512, -15, ".", 14.0, -9.8, 0.16, 12.0),
    (594, -18, "*", 15.5, -2.5, 0.14, 10.0),
    (672, -12, "·", 11.9, -6.2, 0.18, 11.0),
    (748, -24, "+", 16.0, -11.4, 0.14, 10.0),
    (828, -14, "·", 12.4, -3.3, 0.18, 11.0),
    (898, -18, ".", 13.2, -7.8, 0.16, 12.0),
    (932, -10, "·", 10.8, -1.9, 0.20, 11.0),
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


def _format_ascii_bar(percent: float, width: int = 16) -> str:
    clamped = max(0.0, min(100.0, percent))
    filled = int(round((clamped / 100.0) * width))
    if clamped > 0 and filled == 0:
        filled = 1
    return ("█" * filled) + ("░" * (width - filled))


def _build_star_step_chart(
    counts: list[int],
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    """Render a crisp monochrome stepped line chart for cumulative Star History."""
    series = counts if counts else [0] * 12
    n = len(series)
    max_val = max(series) if series else 0

    # Subtle dotted horizontal guide lines
    mid_y = y + height / 2.0
    bot_y = y + height
    guides = (
        f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + width:.1f}" y2="{y:.1f}" '
        f'stroke="#1c2128" stroke-width="1" stroke-dasharray="2,3"/>'
        f'<line x1="{x:.1f}" y1="{mid_y:.1f}" x2="{x + width:.1f}" y2="{mid_y:.1f}" '
        f'stroke="#1c2128" stroke-width="1" stroke-dasharray="2,3"/>'
        f'<line x1="{x:.1f}" y1="{bot_y:.1f}" x2="{x + width:.1f}" y2="{bot_y:.1f}" '
        f'stroke="#262c36" stroke-width="1"/>'
    )

    if max_val <= 0:
        # Clean flat baseline when awaiting first star
        return (
            f"{guides}"
            f'<line x1="{x:.1f}" y1="{bot_y - 1:.1f}" x2="{x + width:.1f}" y2="{bot_y - 1:.1f}" '
            f'stroke="#8b949e" stroke-width="1.4" stroke-dasharray="4,2"/>'
            f'<circle cx="{x + width:.1f}" cy="{bot_y - 1:.1f}" r="2.2" fill="#e6edf3"/>'
        )

    step_x = width / max(1, n - 1)
    line_pts: list[tuple[float, float]] = []
    for i, val in enumerate(series):
        px = x + i * step_x
        ratio = val / max_val
        py = bot_y - (ratio * (height - 4.0)) - 2.0
        if i > 0:
            # Stepped horizontal segment before vertical step
            line_pts.append((px, line_pts[-1][1]))
        line_pts.append((px, py))

    poly_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in line_pts)
    area_pts = f"{x:.1f},{bot_y:.1f} {poly_str} {x + width:.1f},{bot_y:.1f}"
    end_x, end_y = line_pts[-1]

    return (
        f"{guides}"
        f'<polygon points="{area_pts}" fill="url(#spark-fill)"/>'
        f'<polyline points="{poly_str}" fill="none" stroke="#e6edf3" '
        f'stroke-width="1.5" stroke-linejoin="miter"/>'
        f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="2.4" fill="#ffffff"/>'
    )


def _build_activity_bars(
    sparkline: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    """Render a crisp 14-column monochrome activity bar graph mirroring the sparkline."""
    blocks = "▁▂▃▄▅▆▇█"
    chars = list(sparkline) if sparkline else ["▁"] * 14
    n = len(chars)
    gap = 3.0
    bar_w = max(4.0, (width - gap * (n - 1)) / n)
    bot_y = y + height

    parts = [
        f'<line x1="{x:.1f}" y1="{bot_y:.1f}" x2="{x + width:.1f}" y2="{bot_y:.1f}" '
        f'stroke="#262c36" stroke-width="1"/>'
    ]
    for i, ch in enumerate(chars):
        level = blocks.find(ch)
        if level < 0:
            level = 0
        ratio = (level / 7.0) if level > 0 else 0.08
        bh = max(2.0, ratio * (height - 2.0))
        bx = x + i * (bar_w + gap)
        by = bot_y - bh
        fill = "#e6edf3" if level >= 4 else ("#8b949e" if level >= 1 else "#262c36")
        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
            f'rx="1" fill="{fill}"/>'
        )
    return "".join(parts)


def _render_punpun_panel(art: AsciiArtResult) -> str:
    """Build the left-column manga panel containing Punpun ASCII/Braille art."""
    # Panel rect: x=18, y=44, w=364, h=434 (center x = 200)
    panel_x, panel_y, panel_w, panel_h = 18, 44, 364, 434
    center_x = panel_x + panel_w / 2.0

    # Render art lines centered cleanly inside y=78..468
    row_count = max(1, len(art.lines))
    top_y = 87.0
    line_step = min(11.3, 382.0 / row_count)
    css_class = "punpun-braille" if art.mode == "braille" else "punpun-ascii"

    text_lines: list[str] = []
    for idx, raw_line in enumerate(art.lines):
        ly = top_y + idx * line_step
        escaped = _xml(raw_line)
        text_lines.append(
            f'      <text x="{center_x:.1f}" y="{ly:.1f}" text-anchor="middle" '
            f'class="{css_class}" xml:space="preserve">{escaped}</text>'
        )

    art_block = "\n".join(text_lines)
    mode_tag = "BRAILLE-2x4" if art.mode == "braille" else "ASCII-RAMP"

    # Manga corner brackets (L-ticks) for crisp print-panel framing
    x1, y1 = panel_x, panel_y
    x2, y2 = panel_x + panel_w, panel_y + panel_h
    tick = 10

    return f"""  <!-- LEFT COLUMN: OYASUMI PUNPUN MANGA PANEL -->
  <g class="boot-1">
    <rect x="{panel_x}" y="{panel_y}" width="{panel_w}" height="{panel_h}" rx="4"
          fill="{config.THEME['bg_panel']}" stroke="{config.THEME['border']}" stroke-width="1"/>
    <!-- Subtle halftone texture inside manga panel -->
    <rect x="{panel_x + 1}" y="{panel_y + 1}" width="{panel_w - 2}" height="{panel_h - 2}" rx="3"
          fill="url(#manga-dots)" opacity="0.55"/>

    <!-- Manga corner ticks -->
    <path d="M{x1},{y1 + tick} L{x1},{y1} L{x1 + tick},{y1}
             M{x2 - tick},{y1} L{x2},{y1} L{x2},{y1 + tick}
             M{x1},{y2 - tick} L{x1},{y2} L{x1 + tick},{y2}
             M{x2 - tick},{y2} L{x2},{y2} L{x2},{y2 - tick}"
          fill="none" stroke="{config.THEME['ink_muted']}" stroke-width="1.2"/>

    <!-- Panel header strip -->
    <text x="{panel_x + 12}" y="{panel_y + 18}" class="panel-meta" xml:space="preserve">PANEL 01 // PUNPUN_UMBRELLA.INK</text>
    <text x="{x2 - 12}" y="{panel_y + 18}" text-anchor="end" class="panel-meta-dim" xml:space="preserve">[{mode_tag}]</text>
    <line x1="{panel_x + 10}" y1="{panel_y + 25}" x2="{x2 - 10}" y2="{panel_y + 25}"
          stroke="#1c2128" stroke-width="1"/>

    <!-- Clipped Punpun ASCII/Braille art + subtle glitch & CRT scanline sweep -->
    <g clip-path="url(#left-panel-clip)">
      <g class="punpun-glitch">
{art_block}
      </g>
      <rect x="{panel_x}" y="{panel_y + 26}" width="{panel_w}" height="30"
            fill="url(#scanline-grad)" class="crt-scanline"/>
    </g>
  </g>"""


def _render_right_hud(stats: GitHubStats) -> str:
    """Build the right-column cybersecurity terminal HUD."""
    rx, ry, rw, rh = 398, 44, 544, 434
    inner_x = 416
    inner_right = 924

    # 3x2 core metrics grid (3 cards * 164px + 2 gaps * 8px = 508px)
    metrics = [
        ("STARS", f"★ {stats.total_stars:,}"),
        ("PUBLIC REPOS", f"{stats.public_repos:,}"),
        ("FOLLOWERS", f"{stats.followers:,}"),
        ("COMMITS (YR/ALL)", f"{stats.commits_year:,} / {stats.commits_all_time:,}"),
        ("STREAK (CUR/MAX)", f"{stats.current_streak}d / {stats.longest_streak}d"),
        ("PULSE (30D/LAST)", f"{stats.commits_last_30d} · {stats.last_commit_relative}"),
    ]

    metric_cards: list[str] = []
    for idx, (label, val) in enumerate(metrics):
        col = idx % 3
        row = idx // 3
        cx = inner_x + col * 172
        cy = 124 + row * 40
        metric_cards.append(
            f'      <rect x="{cx}" y="{cy}" width="164" height="34" rx="3" '
            f'fill="{config.THEME["bg_inset"]}" stroke="#21262d" stroke-width="1"/>'
            f'<text x="{cx + 9}" y="{cy + 12}" class="metric-label" xml:space="preserve">{_xml(label)}</text>'
            f'<text x="{cx + 9}" y="{cy + 27}" class="metric-value" xml:space="preserve">{_xml(val)}</text>'
        )
    metrics_svg = "\n".join(metric_cards)

    # Star history stepped line chart (left) & 30d commit activity histogram (right)
    star_chart = _build_star_step_chart(
        stats.star_history_counts, x=428, y=231, width=234, height=27
    )
    activity_bars = _build_activity_bars(
        stats.activity_30d_sparkline, x=690, y=231, width=222, height=27
    )
    start_lbl, end_lbl = stats.star_history_labels
    star_status = (
        f"peak {max(stats.star_history_counts)}★"
        if stats.total_stars > 0
        else "awaiting first ★"
    )

    # Top Languages (up to 5 rows, strictly aligned monospace bars)
    lang_rows: list[str] = []
    langs = stats.top_languages[:5]
    if not langs:
        lang_rows.append(
            f'      <text x="{inner_x}" y="320" class="muted-mono" xml:space="preserve">'
            f"no language telemetry yet</text>"
        )
    else:
        for i, lang in enumerate(langs):
            ly = 315 + i * 15
            lname = _truncate(lang.name, 11)
            bar = _format_ascii_bar(lang.percent, width=18)
            line_str = f"{lname:<11} [{bar}] {lang.percent:5.1f}%"
            size_str = _format_bytes(lang.bytes_count)
            lang_rows.append(
                f'      <text x="{inner_x}" y="{ly}" class="lang-row" xml:space="preserve">{_xml(line_str)}</text>'
                f'<text x="{inner_right}" y="{ly}" text-anchor="end" class="lang-bytes" xml:space="preserve">{_xml(size_str)}</text>'
            )
        # If fewer than 5 languages are present, show a subtle cybersecurity stack note
        # so the panel keeps clean vertical balance without awkward dead space.
        if len(langs) <= 3:
            note_y = 315 + len(langs) * 15 + 6
            lang_rows.append(
                f'      <text x="{inner_x}" y="{note_y}" class="sec-note" xml:space="preserve">'
                f'sec_stack :: {_xml(config.SECURITY_INTERESTS)}</text>'
            )
    langs_svg = "\n".join(lang_rows)

    # Top 3 Pinned / Starred Repos Spotlight
    repo_rows: list[str] = []
    repos = stats.top_repos[:3]
    for i, repo in enumerate(repos):
        ry_row = 418 + i * 20
        rname = _truncate(repo.name, 28)
        pin_mark = "◆" if repo.is_pinned else "▸"
        pin_badge = " [PIN]" if repo.is_pinned else ""
        lang_tag = f"[{_truncate(repo.language, 12)}]"
        star_tag = f"★ {repo.stars:,}"
        if i % 2 == 0:
            repo_rows.append(
                f'      <rect x="{inner_x - 4}" y="{ry_row - 12}" width="516" height="17" rx="2" '
                f'fill="#11151c" opacity="0.7"/>'
            )
        repo_rows.append(
            f'      <text x="{inner_x}" y="{ry_row}" class="repo-name" xml:space="preserve">'
            f'{_xml(f"{pin_mark} {rname}{pin_badge}")}</text>'
            f'<text x="852" y="{ry_row}" text-anchor="end" class="repo-lang" xml:space="preserve">{_xml(lang_tag)}</text>'
            f'<text x="{inner_right}" y="{ry_row}" text-anchor="end" class="repo-stars" xml:space="preserve">{_xml(star_tag)}</text>'
        )
    repos_svg = "\n".join(repo_rows)

    return f"""  <!-- RIGHT COLUMN: CYBERSECURITY TERMINAL TELEMETRY HUD -->
  <g>
    <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="4"
          fill="{config.THEME['bg_panel']}" stroke="{config.THEME['border']}" stroke-width="1"/>

    <!-- Section 1: Terminal Boot & Identity Header -->
    <g class="boot-2">
      <text x="{inner_x}" y="66" class="prompt-cmd" xml:space="preserve">$ whoami --sec-telemetry <tspan class="cursor">█</tspan></text>
      <text x="{inner_x}" y="87" class="handle-title header-glitch" xml:space="preserve">{_xml(config.DISPLAY_HANDLE)}</text>
      <rect x="802" y="73" width="122" height="18" rx="2" fill="#11151c" stroke="#30363d" stroke-width="1"/>
      <text x="863" y="85" text-anchor="middle" class="sec-badge" xml:space="preserve">CYBERSEC · DEV</text>
      <text x="{inner_x}" y="105" class="tagline" xml:space="preserve">{_xml(config.ROLE_TAGLINE)}</text>
      <line x1="{inner_x}" y1="115" x2="{inner_right}" y2="115" stroke="#21262d" stroke-width="1"/>
    </g>

    <!-- Section 2: Core Metrics 3x2 Grid -->
    <g class="boot-3">
{metrics_svg}
    </g>

    <!-- Section 3: Star History & 30D Activity Pulse -->
    <g class="boot-4">
      <rect x="{inner_x}" y="208" width="508" height="72" rx="3"
            fill="#0e1218" stroke="#21262d" stroke-width="1"/>
      <line x1="676" y1="216" x2="676" y2="272" stroke="#1c2128" stroke-width="1"/>

      <!-- Left: Star History -->
      <text x="428" y="222" class="chart-title" xml:space="preserve">STAR_HISTORY</text>
      <text x="662" y="222" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"{start_lbl}..{end_lbl}")}</text>
      {star_chart}
      <text x="428" y="272" class="spark-unicode" xml:space="preserve">[{_xml(stats.star_history_sparkline)}]</text>
      <text x="662" y="272" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(star_status)}</text>

      <!-- Right: 30D Activity Pulse -->
      <text x="690" y="222" class="chart-title" xml:space="preserve">ACTIVITY_PULSE (30D)</text>
      <text x="912" y="222" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"{stats.commits_last_30d} commits")}</text>
      {activity_bars}
      <text x="690" y="272" class="spark-unicode" xml:space="preserve">[{_xml(stats.activity_30d_sparkline)}]</text>
      <text x="912" y="272" text-anchor="end" class="chart-meta" xml:space="preserve">{_xml(f"last: {stats.last_commit_relative}")}</text>
    </g>

    <!-- Section 4: Top Languages -->
    <g class="boot-5">
      <text x="{inner_x}" y="298" class="section-heading" xml:space="preserve">// TOP_LANGUAGES  [byte weight]</text>
{langs_svg}
    </g>

    <!-- Section 5: Top Pinned / Starred Repos Spotlight -->
    <g class="boot-6">
      <line x1="{inner_x}" y1="384" x2="{inner_right}" y2="384" stroke="#21262d" stroke-width="1"/>
      <text x="{inner_x}" y="399" class="section-heading" xml:space="preserve">// REPO_SPOTLIGHT [pinned / active]</text>
{repos_svg}
    </g>
  </g>"""


def _render_atmosphere() -> str:
    """Build subtle falling monochrome ASCII rain/dust/star particles."""
    nodes: list[str] = []
    for x, y, glyph, dur, delay, opacity, size in _PARTICLES:
        nodes.append(
            f'    <text x="{x}" y="{y}" font-size="{size:.1f}" opacity="{opacity:.2f}" '
            f'class="particle" style="animation-duration:{dur:.1f}s;animation-delay:{delay:.1f}s">'
            f"{_xml(glyph)}</text>"
        )
    return "\n".join(nodes)


def build_svg(
    stats: GitHubStats,
    art: AsciiArtResult,
    quote: str = config.DEFAULT_QUOTE,
) -> str:
    """Assemble the complete self-contained SVG document."""
    t = config.THEME
    source_tag = stats.data_source.upper()
    atmosphere_svg = _render_atmosphere()
    left_panel_svg = _render_punpun_panel(art)
    right_hud_svg = _render_right_hud(stats)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" aria-label="{_xml(stats.username)} Oyasumi Punpun Animated GitHub Telemetry HUD">
  <title>{_xml(stats.username)} — Oyasumi Punpun Terminal HUD</title>
  <defs>
    <pattern id="manga-dots" width="8" height="8" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="0.6" fill="{t['ink_bright']}" opacity="0.08"/>
    </pattern>

    <linearGradient id="scanline-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['scanline']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['scanline']}" stop-opacity="0.09"/>
      <stop offset="100%" stop-color="{t['scanline']}" stop-opacity="0"/>
    </linearGradient>

    <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['ink_bright']}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{t['ink_bright']}" stop-opacity="0.01"/>
    </linearGradient>

    <clipPath id="inner-clip">
      <rect x="2" y="33" width="{SVG_WIDTH - 4}" height="{SVG_HEIGHT - 68}" rx="4"/>
    </clipPath>

    <clipPath id="left-panel-clip">
      <rect x="20" y="70" width="360" height="406" rx="2"/>
    </clipPath>
  </defs>

  <style><![CDATA[
    .mono, text {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, 'Liberation Mono', monospace;
    }}
    .chrome-title {{
      font-size: 11px;
      fill: {t['ink_secondary']};
      letter-spacing: 0.4px;
    }}
    .chrome-right {{
      font-size: 10px;
      fill: {t['ink_muted']};
      letter-spacing: 0.3px;
    }}
    .live-dot {{
      fill: {t['ink_bright']};
      animation: live-pulse 2.6s ease-in-out infinite;
    }}
    .panel-meta {{
      font-size: 9.5px;
      fill: {t['ink_muted']};
      letter-spacing: 0.5px;
    }}
    .panel-meta-dim {{
      font-size: 9.5px;
      fill: {t['ink_dim']};
      letter-spacing: 0.4px;
    }}
    .punpun-braille {{
      font-family: 'Segoe UI Symbol', 'Apple Braille', 'Noto Sans Symbols 2', 'DejaVu Sans Mono', 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
      font-size: 10.6px;
      fill: {t['ink_primary']};
      letter-spacing: 0px;
    }}
    .punpun-ascii {{
      font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
      font-size: 10px;
      fill: {t['ink_primary']};
      letter-spacing: 0.2px;
    }}
    .prompt-cmd {{
      font-size: 11px;
      fill: {t['ink_muted']};
    }}
    .handle-title {{
      font-size: 15.5px;
      font-weight: 700;
      fill: {t['ink_bright']};
      letter-spacing: 0.4px;
    }}
    .sec-badge {{
      font-size: 9.5px;
      font-weight: 600;
      fill: {t['ink_primary']};
      letter-spacing: 0.8px;
    }}
    .tagline {{
      font-size: 10.5px;
      fill: {t['ink_muted']};
    }}
    .metric-label {{
      font-size: 8.5px;
      fill: {t['ink_muted']};
      letter-spacing: 0.6px;
    }}
    .metric-value {{
      font-size: 12px;
      font-weight: 700;
      fill: {t['ink_primary']};
    }}
    .chart-title {{
      font-size: 9.5px;
      font-weight: 700;
      fill: {t['ink_primary']};
      letter-spacing: 0.5px;
    }}
    .chart-meta {{
      font-size: 9px;
      fill: {t['ink_muted']};
    }}
    .spark-unicode {{
      font-size: 9.5px;
      fill: {t['ink_secondary']};
    }}
    .section-heading {{
      font-size: 10px;
      font-weight: 600;
      fill: {t['ink_muted']};
      letter-spacing: 0.6px;
    }}
    .lang-row {{
      font-size: 11px;
      fill: {t['ink_primary']};
    }}
    .lang-bytes {{
      font-size: 9.5px;
      fill: {t['ink_muted']};
    }}
    .sec-note {{
      font-size: 10px;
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
      font-size: 10px;
      fill: {t['ink_muted']};
    }}
    .repo-stars {{
      font-size: 10.5px;
      font-weight: 600;
      fill: {t['ink_secondary']};
    }}
    .footer-quote {{
      font-size: 10.5px;
      fill: {t['ink_muted']};
      font-style: italic;
    }}
    .footer-sync {{
      font-size: 9.5px;
      fill: {t['ink_muted']};
      letter-spacing: 0.4px;
    }}
    .particle {{
      fill: {t['ink_primary']};
      animation-name: rain-fall;
      animation-timing-function: linear;
      animation-iteration-count: infinite;
    }}
    .cursor {{
      fill: {t['ink_bright']};
      animation: blink 1.05s steps(1, end) infinite;
    }}
    .crt-scanline {{
      animation: scanline-sweep 7.5s ease-in-out infinite;
    }}
    .punpun-glitch {{
      animation: manga-glitch 8s steps(1, end) infinite;
    }}
    .header-glitch {{
      animation: text-flicker 7s linear infinite;
    }}

    /* Staggered terminal boot-up reveal (opacity-only prevents Chromium SVG tile clipping) */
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
      0%, 100% {{ opacity: 0.95; }}
      50% {{ opacity: 0.25; }}
    }}

    @keyframes rain-fall {{
      0% {{ transform: translateY(0px); opacity: 0; }}
      12% {{ opacity: 0.34; }}
      85% {{ opacity: 0.26; }}
      100% {{ transform: translateY(485px); opacity: 0; }}
    }}

    @keyframes scanline-sweep {{
      0%, 10% {{ transform: translateY(-40px); opacity: 0; }}
      20% {{ opacity: 0.95; }}
      82% {{ opacity: 0.85; }}
      95%, 100% {{ transform: translateY(430px); opacity: 0; }}
    }}

    @keyframes manga-glitch {{
      0%, 91%, 100% {{ transform: translate(0px, 0px); opacity: 1; }}
      92% {{ transform: translate(1.8px, 0px); opacity: 0.82; }}
      93.5% {{ transform: translate(-1.4px, 0.5px); opacity: 0.94; }}
      95% {{ transform: translate(0.8px, -0.4px); opacity: 0.78; }}
      96.5% {{ transform: translate(0px, 0px); opacity: 1; }}
    }}

    @keyframes text-flicker {{
      0%, 94%, 100% {{ opacity: 1; }}
      95% {{ opacity: 0.55; }}
      96% {{ opacity: 1; }}
      97.5% {{ opacity: 0.72; }}
      98.5% {{ opacity: 1; }}
    }}

    @keyframes boot-in {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      .particle, .crt-scanline, .punpun-glitch, .header-glitch, .live-dot {{
        animation: none;
      }}
      .boot-1, .boot-2, .boot-3, .boot-4, .boot-5, .boot-6, .boot-7 {{
        opacity: 1;
        animation: none;
      }}
    }}
  ]]></style>

  <!-- Outer GitHub Dark Mode Frame -->
  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="8"
        fill="{t['bg_outer']}" stroke="{t['border']}" stroke-width="1"/>

  <!-- Top Terminal Chrome Bar -->
  <g>
    <circle cx="22" cy="17" r="3.5" fill="none" stroke="{t['ink_muted']}" stroke-width="1"/>
    <circle cx="36" cy="17" r="3.5" fill="none" stroke="{t['ink_muted']}" stroke-width="1"/>
    <circle cx="50" cy="17" r="3.5" fill="{t['ink_muted']}"/>
    <text x="66" y="21" class="chrome-title" xml:space="preserve">tty0 // oyasumi-punpun :: {_xml(config.DISPLAY_HANDLE)}</text>
    <text x="940" y="21" text-anchor="end" class="chrome-right" xml:space="preserve">SEC-HUD // <tspan class="live-dot">●</tspan> SYNCED</text>
    <line x1="1" y1="33" x2="{SVG_WIDTH - 1}" y2="33" stroke="{t['border']}" stroke-width="1"/>
  </g>

  <!-- Atmospheric Monochrome Rain / Dust Layer -->
  <g clip-path="url(#inner-clip)" aria-hidden="true">
{atmosphere_svg}
  </g>

{left_panel_svg}

{right_hud_svg}

  <!-- Bottom Existential Manga Footer Bar -->
  <line x1="1" y1="487" x2="{SVG_WIDTH - 1}" y2="487" stroke="{t['border']}" stroke-width="1"/>
  <text x="18" y="508" class="footer-quote boot-7" xml:space="preserve">&gt; &quot;{_xml(quote)}&quot;</text>
  <text x="942" y="508" text-anchor="end" class="footer-sync boot-7" xml:space="preserve">LAST_SYNC: {_xml(stats.synced_at_utc)}  //  SRC: {_xml(source_tag)}</text>
</svg>
"""


def generate_dashboard(
    image_path: Path | str = config.SOURCE_IMAGE,
    output_path: Path | str = config.OUTPUT_SVG,
    username: str = config.GITHUB_USERNAME,
    mode: RenderMode = config.ASCII_MODE,  # type: ignore[assignment]
    quote: str = config.DEFAULT_QUOTE,
    use_fallback: bool = False,
) -> Path:
    """Run full pipeline: image -> ASCII/Braille + live GitHub stats -> animated SVG."""
    art = image_to_ascii(image_path=image_path, mode=mode)
    stats = fetch_github_stats(username=username, use_fallback_only=use_fallback)
    svg_content = build_svg(stats=stats, art=art, quote=quote)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_content, encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the animated Oyasumi Punpun GitHub Profile SVG."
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
