#!/usr/bin/env python3
"""Update dynamic sections and generate the Black & Red GraphQL telemetry SVG."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "vimalsamdramathanvs")
TOKEN = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
ROOT_DIR = Path(__file__).resolve().parents[2]
README_PATH = ROOT_DIR / "README.md"
SVG_PATH = ROOT_DIR / ".github" / "assets" / "telemetry.svg"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    repositoriesContributedTo(
      first: 1
      contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, PULL_REQUEST_REVIEW]
    ) {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
    }
  }
}
"""


def github_get(url: str) -> object:
    """Perform an authenticated GET request against the GitHub REST API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def github_graphql(query: str, variables: dict) -> dict:
    """Perform an authenticated GraphQL request against the GitHub API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=payload, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]


def truncate(text: str | None, limit: int = 80) -> str:
    """Clean whitespace and truncate description to fit a compact table cell."""
    if not text:
        return "_No description provided_"
    cleaned = " ".join(text.split()).replace("|", "\\|")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def format_date(iso_ts: str | None) -> str:
    """Format an ISO-8601 timestamp as YYYY-MM-DD."""
    if not iso_ts:
        return "—"
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def compute_streaks(weeks: list[dict]) -> tuple[int, int]:
    """Compute (current_streak, longest_streak) from contributionCalendar weeks."""
    days = [day for w in weeks for day in w.get("contributionDays", [])]
    if not days:
        return 0, 0

    longest = 0
    running = 0
    for d in days:
        if d["contributionCount"] > 0:
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    # Current streak: allow today to be 0 if yesterday had contributions
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    yesterday_str = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["date"] == today_str and days[idx]["contributionCount"] == 0:
        idx -= 1
    if idx >= 0 and days[idx]["date"] in (today_str, yesterday_str):
        while idx >= 0 and days[idx]["contributionCount"] > 0:
            current += 1
            idx -= 1

    return current, longest


def render_telemetry_svg(
    total_contributions: int,
    commits: int,
    prs: int,
    issues: int,
    reviews: int,
    contributed_to: int,
    current_streak: int,
    longest_streak: int,
    weeks: list[dict],
) -> str:
    """Render a sleek Black & Red SVG telemetry card from exact GraphQL stats."""
    recent_weeks = weeks[-14:] if len(weeks) >= 14 else weeks
    weekly_totals = [
        sum(d["contributionCount"] for d in w.get("contributionDays", []))
        for w in recent_weeks
    ]
    max_week = max(weekly_totals) if weekly_totals and max(weekly_totals) > 0 else 1

    bars_svg = []
    bar_width = 16
    bar_gap = 6
    chart_x = 528
    chart_y_bottom = 188
    chart_max_h = 56
    for i, val in enumerate(weekly_totals):
        h = max(4, int((val / max_week) * chart_max_h)) if val > 0 else 3
        x = chart_x + i * (bar_width + bar_gap)
        y = chart_y_bottom - h
        fill = "#FF1E3C" if val >= max_week * 0.65 else ("#DC2626" if val > 0 else "#27272A")
        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="{bar_width}" height="{h}" rx="3" fill="{fill}" />'
        )
    bars_markup = "\n    ".join(bars_svg)
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="220" viewBox="0 0 860 220" role="img" aria-label="GitHub Contribution Telemetry">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#09090B" />
      <stop offset="55%" stop-color="#110709" />
      <stop offset="100%" stop-color="#1D060A" />
    </linearGradient>
    <linearGradient id="redAccent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FF1E3C" />
      <stop offset="100%" stop-color="#991B1B" />
    </linearGradient>
  </defs>

  <rect x="1" y="1" width="858" height="218" rx="14" fill="url(#bgGrad)" stroke="#7F1D1D" stroke-width="1.5" />
  <rect x="1" y="1" width="858" height="4" rx="2" fill="url(#redAccent)" />

  <!-- Header -->
  <text x="28" y="36" fill="#F4F4F5" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="16" font-weight="700" letter-spacing="0.4">
    CONTRIBUTION TELEMETRY (LAST 12 MONTHS)
  </text>
  <text x="832" y="36" text-anchor="end" fill="#A1A1AA" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">
    SYNCED {updated_at}
  </text>
  <line x1="28" y1="50" x2="832" y2="50" stroke="#27272A" stroke-width="1" />

  <!-- Left KPI Grid -->
  <g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">
    <rect x="28" y="66" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="42" y="88" fill="#A1A1AA" font-size="11" font-weight="600">TOTAL CONTRIBUTIONS</text>
    <text x="42" y="116" fill="#FF2E4C" font-size="24" font-weight="800">{total_contributions}</text>

    <rect x="190" y="66" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="204" y="88" fill="#A1A1AA" font-size="11" font-weight="600">PULL REQUESTS</text>
    <text x="204" y="116" fill="#F4F4F5" font-size="24" font-weight="800">{prs}</text>

    <rect x="352" y="66" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="366" y="88" fill="#A1A1AA" font-size="11" font-weight="600">COMMITS</text>
    <text x="366" y="116" fill="#F4F4F5" font-size="24" font-weight="800">{commits}</text>

    <rect x="28" y="140" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="42" y="162" fill="#A1A1AA" font-size="11" font-weight="600">REPOS CONTRIBUTED</text>
    <text x="42" y="190" fill="#F4F4F5" font-size="24" font-weight="800">{contributed_to}</text>

    <rect x="190" y="140" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="204" y="162" fill="#A1A1AA" font-size="11" font-weight="600">CURRENT STREAK</text>
    <text x="204" y="190" fill="#F87171" font-size="22" font-weight="800">{current_streak}d</text>

    <rect x="352" y="140" width="150" height="62" rx="8" fill="#121215" stroke="#3F1D22" />
    <text x="366" y="162" fill="#A1A1AA" font-size="11" font-weight="600">LONGEST STREAK</text>
    <text x="366" y="190" fill="#F4F4F5" font-size="22" font-weight="800">{longest_streak}d</text>
  </g>

  <!-- Right Weekly Velocity Chart -->
  <rect x="516" y="66" width="316" height="136" rx="8" fill="#121215" stroke="#3F1D22" />
  <text x="530" y="88" fill="#A1A1AA" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="11" font-weight="600">
    14-WEEK CONTRIBUTION VELOCITY
  </text>
  <text x="818" y="88" text-anchor="end" fill="#F87171" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">
    ISSUES {issues} · REVIEWS {reviews}
  </text>
  <g>
    {bars_markup}
  </g>
</svg>
"""


def update_telemetry_svg() -> None:
    """Fetch exact GraphQL contribution stats and write .github/assets/telemetry.svg."""
    data = github_graphql(GRAPHQL_QUERY, {"login": USERNAME})
    user = data["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal.get("weeks", [])
    current_streak, longest_streak = compute_streaks(weeks)

    svg = render_telemetry_svg(
        total_contributions=cal["totalContributions"],
        commits=cc["totalCommitContributions"],
        prs=cc["totalPullRequestContributions"],
        issues=cc["totalIssueContributions"],
        reviews=cc["totalPullRequestReviewContributions"],
        contributed_to=user["repositoriesContributedTo"]["totalCount"],
        current_streak=current_streak,
        longest_streak=longest_streak,
        weeks=weeks,
    )
    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(svg, encoding="utf-8")


def build_latest_repos_section() -> str:
    """Fetch top 5 recently pushed public repositories (original & OSS forks)."""
    url = f"https://api.github.com/users/{USERNAME}/repos?type=owner&sort=pushed&per_page=100"
    repos = github_get(url)
    if not isinstance(repos, list):
        return "_Unable to load repositories._"

    filtered = [
        r
        for r in repos
        if not r.get("private") and r.get("name") != USERNAME
    ][:5]

    if not filtered:
        return "_No public repositories found._"

    lines = [
        "| Repository | Description | Language | Type | Last Push |",
        "| :--- | :--- | :---: | :---: | :---: |",
    ]
    for repo in filtered:
        name = repo["name"]
        html_url = repo["html_url"]
        desc = truncate(repo.get("description"), limit=80)
        lang = repo.get("language") or "—"
        kind = "OSS Fork" if repo.get("fork") else "Original"
        pushed = format_date(repo.get("pushed_at"))
        lines.append(
            f"| [**{name}**]({html_url}) | {desc} | `{lang}` | `{kind}` | `{pushed}` |"
        )

    return "\n".join(lines)


def describe_event(event: dict) -> str | None:
    """Convert a GitHub public event into a concise, readable markdown line."""
    etype = event.get("type")
    repo_name = event.get("repo", {}).get("name", "")
    repo_url = f"https://github.com/{repo_name}"
    short_repo = repo_name.split("/", 1)[-1]
    payload = event.get("payload", {})
    date_str = format_date(event.get("created_at"))

    if etype == "PushEvent":
        count = payload.get("size") or len(payload.get("commits", [])) or 1
        branch = (payload.get("ref") or "").replace("refs/heads/", "")
        branch_note = f" on `{branch}`" if branch else ""
        noun = "commit" if count == 1 else "commits"
        return f"- **`{date_str}`** — Pushed {count} {noun}{branch_note} to [**{short_repo}**]({repo_url})"

    if etype == "CreateEvent":
        ref_type = payload.get("ref_type", "repository")
        ref = payload.get("ref")
        if ref_type == "repository":
            return f"- **`{date_str}`** — Created repository [**{short_repo}**]({repo_url})"
        return f"- **`{date_str}`** — Created {ref_type} `{ref}` in [**{short_repo}**]({repo_url})"

    if etype == "PullRequestEvent":
        action = payload.get("action", "updated")
        pr = payload.get("pull_request", {})
        num = pr.get("number")
        pr_url = pr.get("html_url", repo_url)
        label = f"PR #{num}" if num else "PR"
        return f"- **`{date_str}`** — {action.capitalize()} [{label}]({pr_url}) in [**{short_repo}**]({repo_url})"

    if etype == "IssuesEvent":
        action = payload.get("action", "updated")
        issue = payload.get("issue", {})
        num = issue.get("number")
        issue_url = issue.get("html_url", repo_url)
        label = f"issue #{num}" if num else "issue"
        return f"- **`{date_str}`** — {action.capitalize()} [{label}]({issue_url}) in [**{short_repo}**]({repo_url})"

    if etype == "IssueCommentEvent":
        issue = payload.get("issue", {})
        num = issue.get("number")
        issue_url = issue.get("html_url", repo_url)
        ref = f"#{num}" if num else "thread"
        return f"- **`{date_str}`** — Commented on [{ref}]({issue_url}) in [**{short_repo}**]({repo_url})"

    if etype == "PullRequestReviewEvent":
        pr = payload.get("pull_request", {})
        num = pr.get("number")
        pr_url = pr.get("html_url", repo_url)
        label = f"PR #{num}" if num else "PR"
        return f"- **`{date_str}`** — Reviewed [{label}]({pr_url}) in [**{short_repo}**]({repo_url})"

    if etype == "ForkEvent":
        return f"- **`{date_str}`** — Forked [**{short_repo}**]({repo_url})"

    if etype == "ReleaseEvent":
        tag = payload.get("release", {}).get("tag_name", "release")
        return f"- **`{date_str}`** — Published `{tag}` in [**{short_repo}**]({repo_url})"

    return None


def build_recent_activity_section() -> str:
    """Fetch up to 5 recent public GitHub events."""
    url = f"https://api.github.com/users/{USERNAME}/events/public?per_page=30"
    events = github_get(url)
    if not isinstance(events, list):
        return "_Unable to load recent activity._"

    items: list[str] = []
    for ev in events:
        line = describe_event(ev)
        if line:
            items.append(line)
        if len(items) >= 5:
            break

    if not items:
        return "_No recent public activity in the last 90 days._"

    return "\n".join(items)


def replace_block(content: str, marker: str, body: str) -> str:
    """Replace content between <!-- MARKER:START --> and <!-- MARKER:END -->."""
    pattern = re.compile(
        rf"(<!--\s*{re.escape(marker)}:START\s*-->).*?(<!--\s*{re.escape(marker)}:END\s*-->)",
        re.DOTALL,
    )
    replacement = rf"\1\n{body}\n\2"
    updated, count = pattern.subn(replacement, content, count=1)
    if count == 0:
        raise ValueError(f"Marker {marker} not found in README.md")
    return updated


def main() -> None:
    content = README_PATH.read_text(encoding="utf-8")

    try:
        update_telemetry_svg()
    except (urllib.error.URLError, RuntimeError, KeyError) as exc:
        print(f"Skipping telemetry SVG update: {exc}")

    try:
        latest_repos = build_latest_repos_section()
        content = replace_block(content, "LATEST_REPOS", latest_repos)
    except (urllib.error.URLError, ValueError) as exc:
        print(f"Skipping LATEST_REPOS update: {exc}")

    try:
        recent_activity = build_recent_activity_section()
        content = replace_block(content, "RECENT_ACTIVITY", recent_activity)
    except (urllib.error.URLError, ValueError) as exc:
        print(f"Skipping RECENT_ACTIVITY update: {exc}")

    README_PATH.write_text(content, encoding="utf-8")
    print("README.md and telemetry.svg updated successfully.")


if __name__ == "__main__":
    main()
