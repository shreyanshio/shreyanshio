#!/usr/bin/env python3
"""Generate the profile stats card from GitHub's public REST API.

The commit metric uses GitHub's Search Commits endpoint directly, avoiding
third-party README-card deployments that can be stale or unavailable.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "shreyanshio")
API_ROOT = "https://api.github.com"
OUTPUT = Path("assets/stats-card.svg")
TOKEN = os.environ.get("GH_TOKEN", "").strip()

HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": f"{USERNAME}-github-profile-stats",
    "X-GitHub-Api-Version": "2022-11-28",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def get_json(path: str, params: dict[str, str] | None = None):
    query = f"?{urllib.parse.urlencode(params)}" if params else ""
    url = f"{API_ROOT}{path}{query}"
    last_error = None

    for attempt in range(5):
        request = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"GitHub API returned HTTP {exc.code}: {body[:400]}")
            if exc.code not in (403, 429, 500, 502, 503, 504):
                raise last_error from exc
            retry_after = exc.headers.get("Retry-After")
            delay = int(retry_after) if retry_after and retry_after.isdigit() else min(5 * (attempt + 1), 30)
            print(f"GitHub API HTTP {exc.code}; retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = RuntimeError(f"GitHub API request failed: {exc}")
            delay = min(5 * (attempt + 1), 30)
            print(f"GitHub API connection issue; retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)

    raise last_error or RuntimeError("GitHub API request failed after retries")


def search_count(query: str, endpoint: str) -> int:
    data = get_json(endpoint, {"q": query, "per_page": "1"})
    if data.get("incomplete_results"):
        raise RuntimeError(f"GitHub returned incomplete search results for: {query}")
    return int(data.get("total_count", 0))


def public_repository_stars() -> int:
    total = 0
    page = 1
    while True:
        repos = get_json(
            f"/users/{USERNAME}/repos",
            {"type": "owner", "per_page": "100", "page": str(page)},
        )
        if not isinstance(repos, list):
            raise RuntimeError("Unexpected response while reading public repositories")
        for repo in repos:
            if not repo.get("fork", False):
                total += int(repo.get("stargazers_count", 0))
        if len(repos) < 100:
            return total
        page += 1


def make_svg(commits: int, stars: int, pull_requests: int, issues: int) -> str:
    def fmt(value: int) -> str:
        return f"{value:,}"

    title = f"{USERNAME}'s GitHub public statistics"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="460" height="195" viewBox="0 0 460 195" role="img" aria-labelledby="title desc">
  <title id="title">{escape(title)}</title>
  <desc id="desc">All-time public commits: {fmt(commits)}. Stars on owned public non-fork repositories: {fmt(stars)}. Authored public pull requests: {fmt(pull_requests)}. Authored public issues: {fmt(issues)}.</desc>
  <rect x="0.5" y="0.5" width="459" height="194" rx="5" fill="#0B0D0F" stroke="#303840"/>
  <text x="25" y="34" fill="#D7C6A2" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="700">GitHub Statistics</text>
  <path d="M25 49H435" stroke="#303840"/>
  <text x="25" y="76" fill="#A0A9B2" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.7">ALL-TIME PUBLIC COMMITS</text>
  <text x="25" y="126" fill="#E8EDF0" font-family="Segoe UI, Arial, sans-serif" font-size="43" font-weight="750">{fmt(commits)}</text>
  <text x="25" y="151" fill="#7B8792" font-family="Segoe UI, Arial, sans-serif" font-size="11">Authored commits indexed by GitHub</text>
  <path d="M275 64V169" stroke="#303840"/>
  <g font-family="Segoe UI, Arial, sans-serif">
    <text x="300" y="83" fill="#A0A9B2" font-size="12">Stars earned</text>
    <text x="435" y="83" text-anchor="end" fill="#E8EDF0" font-size="15" font-weight="700">{fmt(stars)}</text>
    <path d="M300 94H435" stroke="#252C33"/>
    <text x="300" y="119" fill="#A0A9B2" font-size="12">Pull requests</text>
    <text x="435" y="119" text-anchor="end" fill="#E8EDF0" font-size="15" font-weight="700">{fmt(pull_requests)}</text>
    <path d="M300 130H435" stroke="#252C33"/>
    <text x="300" y="155" fill="#A0A9B2" font-size="12">Issues</text>
    <text x="435" y="155" text-anchor="end" fill="#E8EDF0" font-size="15" font-weight="700">{fmt(issues)}</text>
  </g>
</svg>
'''


def main() -> None:
    print(f"Fetching public GitHub stats for @{USERNAME}...")
    commits = search_count(f"author:{USERNAME}", "/search/commits")
    pull_requests = search_count(f"author:{USERNAME} is:pr", "/search/issues")
    issues = search_count(f"author:{USERNAME} is:issue", "/search/issues")
    stars = public_repository_stars()

    svg = make_svg(commits, stars, pull_requests, issues)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")

    print(
        "Updated stats card: "
        f"{commits:,} public commits, {stars:,} stars, "
        f"{pull_requests:,} public PRs, {issues:,} public issues."
    )


if __name__ == "__main__":
    main()
