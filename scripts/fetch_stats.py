"""Live GitHub telemetry fetcher (GraphQL + REST) with graceful local fallback.

Collects real-time profile stats for `agumusfu`:
  - Core metrics (stars, public repos, commits year/all-time, followers, streaks)
  - Cumulative Star History timeline + monochrome Unicode sparkline
  - Top 5 languages by byte weight
  - Top 3 pinned / starred repositories spotlight
  - Activity pulse (last commit relative time + 30-day commit count)
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

try:
    from scripts import config
except ImportError:
    import config  # type: ignore

GITHUB_API_URL = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
SPARK_CHARS = "▁▂▃▄▅▆▇█"
REQUEST_TIMEOUT = 15


@dataclass
class LanguageStat:
    name: str
    bytes_count: int
    percent: float


@dataclass
class RepoSpotlight:
    name: str
    stars: int
    language: str
    is_pinned: bool = False
    forks: int = 0
    description: str = ""
    url: str = ""
    pushed_relative: str = "n/a"


@dataclass
class GitHubStats:
    username: str
    total_stars: int
    public_repos: int
    followers: int
    commits_year: int
    commits_all_time: int
    current_streak: int
    longest_streak: int
    commits_last_30d: int
    last_commit_relative: str
    star_history_counts: list[int] = field(default_factory=list)
    star_history_sparkline: str = "▁▁▁▁▁▁▁▁▁▁▁▁"
    star_history_labels: tuple[str, str] = ("-12m", "now")
    activity_30d_sparkline: str = "▁▁▁▁▁▁▁▁▁▁▁▁"
    top_languages: list[LanguageStat] = field(default_factory=list)
    top_repos: list[RepoSpotlight] = field(default_factory=list)
    showcase_repos: list[RepoSpotlight] = field(default_factory=list)
    synced_at_utc: str = ""
    data_source: str = "rest"  # "graphql" | "rest" | "fallback"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_relative_time(iso_ts: str | None, now: datetime | None = None) -> str:
    """Convert an ISO-8601 UTC timestamp into compact relative text (e.g. '3h ago')."""
    if not iso_ts:
        return "n/a"
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    except ValueError:
        return "n/a"

    ref = now or _utc_now()
    delta = ref - dt
    secs = max(0, int(delta.total_seconds()))
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    days = secs // 86400
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def build_sparkline(
    values: list[int],
    width: int = 12,
    aggregate: str = "max",
) -> str:
    """Render a numeric series as monochrome Unicode sparkline blocks.

    When len(values) > width, aggregates each bucket using 'max' (ideal for
    cumulative timelines like Star History) or 'sum' (ideal for daily commits).
    """
    if not values:
        return SPARK_CHARS[0] * width

    n = len(values)
    if n > width:
        series: list[int] = []
        for i in range(width):
            start = int(i * n / width)
            end = max(start + 1, int((i + 1) * n / width))
            chunk = values[start:end]
            series.append(sum(chunk) if aggregate == "sum" else max(chunk))
    elif n < width:
        series = []
        for i in range(width):
            idx = min(n - 1, int(round(i * (n - 1) / max(1, width - 1))))
            series.append(values[idx])
    else:
        series = list(values)

    lo = min(series)
    hi = max(series)
    if hi <= 0:
        return SPARK_CHARS[0] * len(series)
    if hi == lo:
        return SPARK_CHARS[-1] * len(series)

    chars: list[str] = []
    span = hi - lo
    levels = len(SPARK_CHARS) - 1
    for v in series:
        idx = int(round(((v - lo) / span) * levels))
        idx = max(0, min(levels, idx))
        chars.append(SPARK_CHARS[idx])
    return "".join(chars)


def build_star_history_buckets(
    starred_timestamps: list[datetime],
    buckets: int = 12,
    now: datetime | None = None,
) -> tuple[list[int], str, tuple[str, str]]:
    """Aggregate stargazer timestamps into cumulative counts + Unicode sparkline."""
    ref = now or _utc_now()
    if not starred_timestamps:
        counts = [0] * buckets
        start_label = (ref - timedelta(days=365)).strftime("%Y-%m")
        end_label = ref.strftime("%Y-%m")
        return counts, build_sparkline(counts, width=buckets), (start_label, end_label)

    sorted_ts = sorted(starred_timestamps)
    first_ts = sorted_ts[0]
    # Ensure at least a 30-day window so single-day bursts still show a clean curve
    if (ref - first_ts).total_seconds() < 30 * 86400:
        start_ts = ref - timedelta(days=30)
    else:
        start_ts = first_ts

    total_span = max(1.0, (ref - start_ts).total_seconds())
    counts: list[int] = []
    idx = 0
    total = len(sorted_ts)
    for b in range(buckets):
        cutoff = start_ts + timedelta(seconds=total_span * ((b + 1) / buckets))
        while idx < total and sorted_ts[idx] <= cutoff:
            idx += 1
        counts.append(idx)

    # Guarantee final bucket equals total stargazers
    counts[-1] = total
    spark = build_sparkline(counts, width=buckets)
    labels = (start_ts.strftime("%Y-%m"), ref.strftime("%Y-%m"))
    return counts, spark, labels


def compute_streaks(daily_counts: dict[date, int], today: date) -> tuple[int, int]:
    """Compute (current_streak, longest_streak) from a mapping of date -> count."""
    if not daily_counts:
        return 0, 0

    active_days = sorted(d for d, c in daily_counts.items() if c > 0)
    if not active_days:
        return 0, 0

    # Longest streak across all recorded days
    longest = 1
    run = 1
    for i in range(1, len(active_days)):
        if (active_days[i] - active_days[i - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    # Current streak: allow today to still be 0 if yesterday was active
    anchor = today if daily_counts.get(today, 0) > 0 else today - timedelta(days=1)
    current = 0
    cursor = anchor
    while daily_counts.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


def compute_top_languages(lang_bytes: dict[str, int], top_n: int = 5) -> list[LanguageStat]:
    """Compute sorted top N languages with normalized percentages summing nicely."""
    filtered = {k: v for k, v in lang_bytes.items() if v > 0 and k}
    total = sum(filtered.values())
    if total <= 0:
        return []

    ordered = sorted(filtered.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    return [
        LanguageStat(name=name, bytes_count=size, percent=round((size / total) * 100.0, 1))
        for name, size in ordered
    ]


def _select_showcase_repos(
    username: str,
    pinned: list[RepoSpotlight],
    all_own: list[RepoSpotlight],
    limit: int = config.REPO_CARD_COUNT,
) -> list[RepoSpotlight]:
    """Order showcase repos: GitHub pinned -> featured cybersecurity repos -> stars/recent."""
    selected: list[RepoSpotlight] = []
    seen: set[str] = set()

    def _add(item: RepoSpotlight) -> None:
        key = item.name.lower()
        if key not in seen and key != username.lower():
            seen.add(key)
            if not item.description:
                item.description = config.REPO_FALLBACK_DESCRIPTIONS.get(
                    item.name, f"{item.language} project by @{username}."
                )
            if not item.url:
                item.url = f"https://github.com/{username}/{item.name}"
            selected.append(item)

    # 1. Pinned repositories first
    for item in pinned:
        _add(item)

    # 2. Featured security repos from config
    by_lower = {r.name.lower(): r for r in all_own}
    for feat_name in config.FEATURED_REPOS:
        if len(selected) >= limit:
            break
        match = by_lower.get(feat_name.lower())
        if match:
            _add(match)

    # 3. Remaining slots filled by starred / recently active own repos
    for item in all_own:
        if len(selected) >= limit:
            break
        _add(item)

    return selected[:limit]


def _graphql_post(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "punpun-readme-bot",
    }
    resp = requests.post(
        GITHUB_GRAPHQL_URL,
        json={"query": query, "variables": variables},
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        raise RuntimeError(f"GraphQL error: {payload['errors']}")
    return payload["data"]


def _fetch_stargazer_timestamps_rest(
    session: requests.Session,
    owner: str,
    repo_names: list[str],
) -> list[datetime]:
    """Fetch stargazer timestamps using the star+json media type for repos with stars."""
    timestamps: list[datetime] = []
    headers = {"Accept": "application/vnd.github.star+json"}

    for repo in repo_names:
        page = 1
        while page <= 5:  # Cap at 500 stars per repo to stay fast & within limits
            url = f"{GITHUB_API_URL}/repos/{owner}/{repo}/stargazers?per_page=100&page={page}"
            resp = session.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
            if resp.status_code != 200:
                break
            items = resp.json()
            if not items:
                break
            for item in items:
                raw_ts = item.get("starred_at")
                if raw_ts:
                    try:
                        timestamps.append(datetime.fromisoformat(raw_ts.replace("Z", "+00:00")))
                    except ValueError:
                        pass
            if len(items) < 100:
                break
            page += 1
    return timestamps


def _fetch_via_graphql(username: str, token: str) -> GitHubStats:
    """Primary authenticated path: GraphQL for full metrics, streaks, languages, & pins."""
    now = _utc_now()
    year_start = datetime(now.year, 1, 1, 0, 0, 0, tzinfo=timezone.utc).isoformat()
    now_iso = now.isoformat()

    primary_query = """
    query($login: String!, $yearStart: DateTime!, $now: DateTime!) {
      user(login: $login) {
        followers { totalCount }
        publicRepos: repositories(privacy: PUBLIC, ownerAffiliations: OWNER) {
          totalCount
        }
        pinnedItems(first: 6, types: REPOSITORY) {
          nodes {
            ... on Repository {
              name
              url
              description
              stargazerCount
              forkCount
              pushedAt
              primaryLanguage { name }
            }
          }
        }
        repositories(
          first: 100
          ownerAffiliations: OWNER
          privacy: PUBLIC
          orderBy: { field: PUSHED_AT, direction: DESC }
        ) {
          nodes {
            name
            url
            description
            isFork
            stargazerCount
            forkCount
            pushedAt
            primaryLanguage { name }
            languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        yearContrib: contributionsCollection(from: $yearStart, to: $now) {
          totalCommitContributions
          restrictedContributionsCount
          contributionYears
        }
        rollingContrib: contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """

    data = _graphql_post(
        primary_query,
        {"login": username, "yearStart": year_start, "now": now_iso},
        token,
    )
    user = data.get("user")
    if not user:
        raise RuntimeError(f"GitHub user {username!r} not found via GraphQL.")

    followers = user["followers"]["totalCount"]
    public_repos = user["publicRepos"]["totalCount"]

    repo_nodes = user["repositories"]["nodes"] or []
    own_repos = [r for r in repo_nodes if not r.get("isFork")]
    if not own_repos:
        own_repos = repo_nodes

    total_stars = sum(r.get("stargazerCount", 0) for r in repo_nodes)
    starred_repo_names = [r["name"] for r in repo_nodes if r.get("stargazerCount", 0) > 0]

    # Aggregate language bytes across owned non-fork repos
    lang_bytes: dict[str, int] = defaultdict(int)
    for r in own_repos:
        for edge in (r.get("languages") or {}).get("edges") or []:
            node = edge.get("node") or {}
            if node.get("name"):
                lang_bytes[node["name"]] += int(edge.get("size", 0))
    top_languages = compute_top_languages(lang_bytes, top_n=5)

    # Build rich RepoSpotlight objects for pinned & own repos
    pinned_nodes = [n for n in (user.get("pinnedItems") or {}).get("nodes") or [] if n]
    pinned_list = [
        RepoSpotlight(
            name=p["name"],
            stars=int(p.get("stargazerCount", 0)),
            forks=int(p.get("forkCount", 0)),
            language=(p.get("primaryLanguage") or {}).get("name") or "Code",
            description=(p.get("description") or "").strip(),
            url=p.get("url") or f"https://github.com/{username}/{p['name']}",
            pushed_relative=format_relative_time(p.get("pushedAt"), now=now),
            is_pinned=True,
        )
        for p in pinned_nodes
    ]
    sorted_own_nodes = sorted(
        [r for r in own_repos if r["name"].lower() != username.lower()] or own_repos,
        key=lambda r: (int(r.get("stargazerCount", 0)), r.get("pushedAt") or ""),
        reverse=True,
    )
    own_list = [
        RepoSpotlight(
            name=r["name"],
            stars=int(r.get("stargazerCount", 0)),
            forks=int(r.get("forkCount", 0)),
            language=(r.get("primaryLanguage") or {}).get("name") or "Code",
            description=(r.get("description") or "").strip(),
            url=r.get("url") or f"https://github.com/{username}/{r['name']}",
            pushed_relative=format_relative_time(r.get("pushedAt"), now=now),
            is_pinned=False,
        )
        for r in sorted_own_nodes
    ]
    showcase_repos = _select_showcase_repos(
        username, pinned=pinned_list, all_own=own_list, limit=config.REPO_CARD_COUNT
    )
    spotlight = showcase_repos[:3]

    # Current year commits + batched all-time commits across contribution years
    year_contrib = user["yearContrib"]
    commits_year = int(year_contrib.get("totalCommitContributions", 0)) + int(
        year_contrib.get("restrictedContributionsCount", 0)
    )
    contrib_years = sorted(year_contrib.get("contributionYears") or [now.year], reverse=True)
    prior_years = [y for y in contrib_years if y != now.year][:10]

    commits_all_time = commits_year
    if prior_years:
        aliases = []
        for yr in prior_years:
            aliases.append(
                f'y{yr}: contributionsCollection(from: "{yr}-01-01T00:00:00Z", '
                f'to: "{yr}-12-31T23:59:59Z") {{ '
                f"totalCommitContributions restrictedContributionsCount }}"
            )
        history_query = f"""
        query($login: String!) {{
          user(login: $login) {{
            {" ".join(aliases)}
          }}
        }}
        """
        hist_data = _graphql_post(history_query, {"login": username}, token)
        hist_user = hist_data.get("user") or {}
        for yr in prior_years:
            entry = hist_user.get(f"y{yr}") or {}
            commits_all_time += int(entry.get("totalCommitContributions", 0)) + int(
                entry.get("restrictedContributionsCount", 0)
            )

    # Daily contribution calendar -> streaks + 30-day pulse
    daily_counts: dict[date, int] = {}
    weeks = ((user.get("rollingContrib") or {}).get("contributionCalendar") or {}).get("weeks") or []
    for week in weeks:
        for day in week.get("contributionDays") or []:
            d = date.fromisoformat(day["date"])
            daily_counts[d] = int(day.get("contributionCount", 0))

    today = now.date()
    current_streak, longest_streak = compute_streaks(daily_counts, today=today)

    last_30_dates = [today - timedelta(days=i) for i in range(29, -1, -1)]
    last_30_series = [daily_counts.get(d, 0) for d in last_30_dates]
    commits_last_30d = sum(last_30_series)
    activity_spark = build_sparkline(last_30_series, width=14, aggregate="sum")

    # Most recent push/commit timestamp from repos
    latest_push = max(
        (r.get("pushedAt") or "" for r in own_repos),
        default="",
    )
    last_commit_rel = format_relative_time(latest_push or None, now=now)

    # Fetch exact stargazer timestamps via REST with the same token
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "User-Agent": "punpun-readme-bot",
        }
    )
    star_ts = _fetch_stargazer_timestamps_rest(session, username, starred_repo_names)
    star_counts, star_spark, star_labels = build_star_history_buckets(star_ts, buckets=12, now=now)

    return GitHubStats(
        username=username,
        total_stars=total_stars,
        public_repos=public_repos,
        followers=followers,
        commits_year=commits_year,
        commits_all_time=commits_all_time,
        current_streak=current_streak,
        longest_streak=longest_streak,
        commits_last_30d=commits_last_30d,
        last_commit_relative=last_commit_rel,
        star_history_counts=star_counts,
        star_history_sparkline=star_spark,
        star_history_labels=star_labels,
        activity_30d_sparkline=activity_spark,
        top_languages=top_languages,
        top_repos=spotlight,
        showcase_repos=showcase_repos,
        synced_at_utc=now.strftime("%Y-%m-%d %H:%M UTC"),
        data_source="graphql",
    )


def _fetch_via_rest(username: str) -> GitHubStats:
    """Unauthenticated public REST API path for local runs without a token."""
    now = _utc_now()
    session = requests.Session()
    session.headers.update(
        {
            "Accept": "application/vnd.github+json",
            "User-Agent": "punpun-readme-bot",
        }
    )

    user_resp = session.get(f"{GITHUB_API_URL}/users/{username}", timeout=REQUEST_TIMEOUT)
    user_resp.raise_for_status()
    user = user_resp.json()

    repos_resp = session.get(
        f"{GITHUB_API_URL}/users/{username}/repos?per_page=100&sort=pushed",
        timeout=REQUEST_TIMEOUT,
    )
    repos_resp.raise_for_status()
    repos = repos_resp.json()

    own_repos = [r for r in repos if not r.get("fork")]
    if not own_repos:
        own_repos = repos

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    public_repos = int(user.get("public_repos", len(repos)))
    followers = int(user.get("followers", 0))

    # Language bytes across owned repos (respecting unauthenticated rate limit)
    lang_bytes: dict[str, int] = defaultdict(int)
    fallback_lang_weights: dict[str, int] = defaultdict(int)
    remaining = int(repos_resp.headers.get("X-RateLimit-Remaining", "20"))
    for repo in own_repos[:18]:
        if repo.get("language"):
            fallback_lang_weights[repo["language"]] += max(1, int(repo.get("size", 1)) * 1024)
        if remaining <= 4:
            continue
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        lr = session.get(lang_url, timeout=REQUEST_TIMEOUT)
        remaining = int(lr.headers.get("X-RateLimit-Remaining", str(remaining - 1)))
        if lr.status_code == 200:
            for lang, byte_count in lr.json().items():
                lang_bytes[lang] += int(byte_count)

    # Avoid mixing exact /languages source bytes with coarse repo.size KB estimates
    effective_lang_bytes = lang_bytes if lang_bytes else fallback_lang_weights
    top_languages = compute_top_languages(effective_lang_bytes, top_n=5)

    # Showcase & spotlight repos (featured security repos prioritized over homework)
    candidate_repos = [r for r in own_repos if r["name"].lower() != username.lower()] or own_repos
    sorted_own = sorted(
        candidate_repos,
        key=lambda r: (int(r.get("stargazers_count", 0)), r.get("pushed_at") or ""),
        reverse=True,
    )
    own_list = [
        RepoSpotlight(
            name=r["name"],
            stars=int(r.get("stargazers_count", 0)),
            forks=int(r.get("forks_count", 0)),
            language=r.get("language") or "Code",
            description=(r.get("description") or "").strip(),
            url=r.get("html_url") or f"https://github.com/{username}/{r['name']}",
            pushed_relative=format_relative_time(r.get("pushed_at"), now=now),
            is_pinned=False,
        )
        for r in sorted_own
    ]
    showcase_repos = _select_showcase_repos(
        username, pinned=[], all_own=own_list, limit=config.REPO_CARD_COUNT
    )
    spotlight = showcase_repos[:3]

    # Public events -> recent commits, 30-day activity sparkline, approximate streak
    daily_counts: dict[date, int] = defaultdict(int)
    last_commit_iso: str | None = None
    commits_last_30d = 0
    cutoff_30d = now - timedelta(days=30)

    events_resp = session.get(
        f"{GITHUB_API_URL}/users/{username}/events/public?per_page=100",
        timeout=REQUEST_TIMEOUT,
    )
    if events_resp.status_code == 200:
        for ev in events_resp.json():
            ev_type = ev.get("type")
            created_raw = ev.get("created_at")
            if not created_raw:
                continue
            try:
                ev_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            except ValueError:
                continue

            weight = 0
            if ev_type == "PushEvent":
                payload = ev.get("payload") or {}
                weight = int(payload.get("size") or len(payload.get("commits") or []) or 1)
                if last_commit_iso is None:
                    last_commit_iso = created_raw
            elif ev_type in ("CreateEvent", "PullRequestEvent", "IssuesEvent"):
                weight = 1

            if weight > 0:
                daily_counts[ev_dt.date()] += weight
                if ev_dt >= cutoff_30d and ev_type == "PushEvent":
                    commits_last_30d += weight

    # Merge repo pushed_at timestamps so fresh pushes (or CreateEvent repos) are never missed
    latest_repo_push = max((r.get("pushed_at") or "" for r in own_repos), default="") or None
    if latest_repo_push:
        try:
            repo_dt = datetime.fromisoformat(latest_repo_push.replace("Z", "+00:00"))
            daily_counts[repo_dt.date()] = max(daily_counts[repo_dt.date()], 1)
            if not last_commit_iso:
                last_commit_iso = latest_repo_push
            else:
                ev_dt = datetime.fromisoformat(last_commit_iso.replace("Z", "+00:00"))
                if repo_dt > ev_dt:
                    last_commit_iso = latest_repo_push
        except ValueError:
            pass

    # Best-effort commit totals via GitHub Search API (works without token for public commits)
    commits_year = 0
    commits_all_time = 0
    try:
        sc_all = session.get(
            f"{GITHUB_API_URL}/search/commits?q=author:{username}&per_page=1",
            headers={"Accept": "application/vnd.github.cloak-preview+json"},
            timeout=REQUEST_TIMEOUT,
        )
        if sc_all.status_code == 200:
            commits_all_time = int(sc_all.json().get("total_count", 0))
        sc_year = session.get(
            f"{GITHUB_API_URL}/search/commits?q=author:{username}+committer-date:>={now.year}-01-01&per_page=1",
            headers={"Accept": "application/vnd.github.cloak-preview+json"},
            timeout=REQUEST_TIMEOUT,
        )
        if sc_year.status_code == 200:
            commits_year = int(sc_year.json().get("total_count", 0))
    except requests.RequestException:
        pass

    # If search API returned 0 or was throttled, never under-report below observed 30d pushes
    commits_year = max(commits_year, commits_last_30d)
    commits_all_time = max(commits_all_time, commits_year)

    today = now.date()
    current_streak, longest_streak = compute_streaks(daily_counts, today=today)
    last_30_series = [daily_counts.get(today - timedelta(days=i), 0) for i in range(29, -1, -1)]
    activity_spark = build_sparkline(last_30_series, width=14, aggregate="sum")

    starred_repo_names = [r["name"] for r in repos if int(r.get("stargazers_count", 0)) > 0]
    star_ts = _fetch_stargazer_timestamps_rest(session, username, starred_repo_names)
    star_counts, star_spark, star_labels = build_star_history_buckets(star_ts, buckets=12, now=now)

    return GitHubStats(
        username=username,
        total_stars=total_stars,
        public_repos=public_repos,
        followers=followers,
        commits_year=commits_year,
        commits_all_time=commits_all_time,
        current_streak=current_streak,
        longest_streak=longest_streak,
        commits_last_30d=commits_last_30d,
        last_commit_relative=format_relative_time(last_commit_iso, now=now),
        star_history_counts=star_counts,
        star_history_sparkline=star_spark,
        star_history_labels=star_labels,
        activity_30d_sparkline=activity_spark,
        top_languages=top_languages,
        top_repos=spotlight,
        showcase_repos=showcase_repos,
        synced_at_utc=now.strftime("%Y-%m-%d %H:%M UTC"),
        data_source="rest",
    )


def get_fallback_stats(username: str = config.GITHUB_USERNAME) -> GitHubStats:
    """Offline / rate-limit fallback telemetry for deterministic local preview."""
    now = _utc_now()
    sample_stars = [0, 0, 1, 1, 2, 3, 4, 5, 7, 9, 11, 14]
    sample_activity = [0, 1, 2, 0, 3, 4, 1, 2, 5, 3, 1, 4, 2, 3]
    fallback_repos = [
        RepoSpotlight(
            name="SiberVarlikZafiyetYonetim",
            stars=6,
            forks=1,
            language="C#",
            description="Siber Varlık ve Zafiyet Yönetim Sistemi",
            url=f"https://github.com/{username}/SiberVarlikZafiyetYonetim",
            pushed_relative="5d ago",
            is_pinned=True,
        ),
        RepoSpotlight(
            name="codesentinel",
            stars=5,
            forks=2,
            language="Python",
            description="Enterprise-grade secret & malicious code scanner with GUI",
            url=f"https://github.com/{username}/codesentinel",
            pushed_relative="2mo ago",
            is_pinned=True,
        ),
        RepoSpotlight(
            name="network-security-scorer",
            stars=3,
            forks=0,
            language="Python",
            description=config.REPO_FALLBACK_DESCRIPTIONS["network-security-scorer"],
            url=f"https://github.com/{username}/network-security-scorer",
            pushed_relative="2mo ago",
            is_pinned=True,
        ),
        RepoSpotlight(
            name="offline-password-vault",
            stars=2,
            forks=0,
            language="Python",
            description=config.REPO_FALLBACK_DESCRIPTIONS["offline-password-vault"],
            url=f"https://github.com/{username}/offline-password-vault",
            pushed_relative="2mo ago",
            is_pinned=False,
        ),
    ]
    return GitHubStats(
        username=username,
        total_stars=14,
        public_repos=15,
        followers=8,
        commits_year=128,
        commits_all_time=342,
        current_streak=5,
        longest_streak=19,
        commits_last_30d=34,
        last_commit_relative="3h ago",
        star_history_counts=sample_stars,
        star_history_sparkline=build_sparkline(sample_stars, width=12),
        star_history_labels=((now - timedelta(days=365)).strftime("%Y-%m"), now.strftime("%Y-%m")),
        activity_30d_sparkline=build_sparkline(sample_activity, width=14),
        top_languages=[
            LanguageStat("C#", 185000, 54.2),
            LanguageStat("Python", 112000, 32.8),
            LanguageStat("PowerShell", 21000, 6.2),
            LanguageStat("Shell", 14500, 4.3),
            LanguageStat("HTML", 8500, 2.5),
        ],
        top_repos=fallback_repos[:3],
        showcase_repos=fallback_repos,
        synced_at_utc=now.strftime("%Y-%m-%d %H:%M UTC"),
        data_source="fallback",
    )


def fetch_github_stats(
    username: str = config.GITHUB_USERNAME,
    token: str | None = None,
    use_fallback_only: bool = False,
) -> GitHubStats:
    """Fetch telemetry via GraphQL (if token set) -> public REST -> offline fallback."""
    if use_fallback_only:
        return get_fallback_stats(username)

    resolved_token = token or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or ""
    resolved_token = resolved_token.strip()

    if resolved_token:
        try:
            return _fetch_via_graphql(username, resolved_token)
        except Exception as exc:
            print(f"[fetch_stats] GraphQL fetch failed ({exc}); falling back to REST...")

    try:
        return _fetch_via_rest(username)
    except Exception as exc:
        print(f"[fetch_stats] Public REST fetch failed ({exc}); using offline fallback...")
        return get_fallback_stats(username)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live GitHub telemetry for Punpun HUD.")
    parser.add_argument("--user", default=config.GITHUB_USERNAME, help="GitHub username")
    parser.add_argument("--fallback", action="store_true", help="Return local fallback stats")
    args = parser.parse_args()

    stats = fetch_github_stats(username=args.user, use_fallback_only=args.fallback)
    print(json.dumps(asdict(stats), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
