#!/usr/bin/env python3
"""Update dynamic sections (latest repositories & recent activity) in README.md."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "vimalsamdramathanvs")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path(__file__).resolve().parents[2] / "README.md"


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


def truncate(text: str | None, limit: int = 92) -> str:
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
        return f"- **`{date_str}`** — {action.capitalize()} [PR #{num}]({pr_url}) in [**{short_repo}**]({repo_url})"

    if etype == "IssuesEvent":
        action = payload.get("action", "updated")
        issue = payload.get("issue", {})
        num = issue.get("number")
        issue_url = issue.get("html_url", repo_url)
        return f"- **`{date_str}`** — {action.capitalize()} [issue #{num}]({issue_url}) in [**{short_repo}**]({repo_url})"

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
        return f"- **`{date_str}`** — Reviewed [PR #{num}]({pr_url}) in [**{short_repo}**]({repo_url})"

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
    print("README.md updated successfully.")


if __name__ == "__main__":
    main()
