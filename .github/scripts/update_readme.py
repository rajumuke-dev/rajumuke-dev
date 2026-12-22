"""Regenerate the marked README sections from the GitHub API. Standard library only."""

import json
import os
import re
import sys
import urllib.parse
import urllib.request

USER = os.environ.get("GITHUB_USER", "rajumuke-dev")
README = os.environ.get("README_PATH", "README.md")
HIDDEN_TOPIC = "learning-project"


def get(path: str):
    req = urllib.request.Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json"})
    if token := os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def activity() -> str:
    query = (
        'query($u:String!){user(login:$u){contributionsCollection{totalCommitContributions '
        'totalPullRequestContributions totalIssueContributions totalPullRequestReviewContributions '
        'contributionCalendar{totalContributions}}}}'
    )
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"u": USER}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        c = json.load(resp)["data"]["user"]["contributionsCollection"]
    return (
        f"<p align=\"center\"><b>{c['contributionCalendar']['totalContributions']}</b> contributions in the last year: "
        f"{c['totalCommitContributions']} commits, {c['totalPullRequestContributions']} pull requests, "
        f"{c['totalIssueContributions']} issues, {c['totalPullRequestReviewContributions']} reviews</p>"
    )


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def link(item: dict) -> str:
    title = cell(item["title"]).replace('"', "'")
    return f'[#{item["number"]}]({item["html_url"]} "{title}")'


def contributions() -> str:
    query = urllib.parse.quote(f"author:{USER} -user:{USER}")
    items, page = [], 1
    while True:
        data = get(f"/search/issues?q={query}&per_page=100&page={page}")
        items += data["items"]
        if not data["items"] or len(items) >= data["total_count"]:
            break
        page += 1

    repos: dict[str, dict] = {}
    for it in items:
        name = it["repository_url"].split("/repos/", 1)[1]
        r = repos.setdefault(name, {"merged": [], "open": [], "closed": [], "issues": []})
        if pr := it.get("pull_request"):
            r["merged" if pr.get("merged_at") else it["state"]].append(it)
        else:
            r["issues"].append(it)
    for name, r in repos.items():
        r["stars"] = get(f"/repos/{name}")["stargazers_count"]

    def issue_mark(it: dict) -> str:
        if it["state"] == "open":
            return "🐛"
        return "✅" if it.get("state_reason") == "completed" else "⚪"

    rows = []
    for name, r in sorted(repos.items(), key=lambda kv: (-len(kv[1]["merged"]), -kv[1]["stars"], kv[0].lower())):
        prs = [f"✅ {link(i)}" for i in r["merged"]] + [f"🟡 {link(i)}" for i in r["open"]] + [f"⚪ {link(i)}" for i in r["closed"]]
        issues = [f"{issue_mark(i)} {link(i)}" for i in r["issues"]]
        rows.append(f"| [{name}](https://github.com/{name}) | {r['stars']:,} | {' '.join(prs) or '—'} | {' '.join(issues) or '—'} |")

    prs_total = sum(len(r["merged"]) + len(r["open"]) + len(r["closed"]) for r in repos.values())
    merged = sum(len(r["merged"]) for r in repos.values())
    issues_total = sum(len(r["issues"]) for r in repos.values())
    return "\n".join([
        f"**{prs_total}** pull requests (**{merged}** merged) and **{issues_total}** issues reported across **{len(repos)}** projects.",
        "",
        "✅ merged or fixed · 🟡 in review · 🐛 open issue · ⚪ closed",
        "",
        "| Project | ⭐ Stars | Pull requests | Issues reported |",
        "|---|---:|---|---|",
        *rows,
    ])


def projects() -> str:
    repos = get(f"/users/{USER}/repos?per_page=100&type=owner&sort=pushed")
    rows = [
        f"| [{r['name']}]({r['html_url']}) | {cell(re.sub(r'⭐.*$', '', r['description'] or ''))} | {r['language'] or '—'} | {r['stargazers_count']} |"
        for r in repos
        if not (r["fork"] or r["archived"] or r["private"] or r["name"] == USER or HIDDEN_TOPIC in r.get("topics", []))
    ]
    return "\n".join(["| Project | What it does | Language | ⭐ |", "|---|---|---|---:|", *rows])


def replace(text: str, section: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {section}:START -->\n).*?(\n<!-- {section}:END -->)", re.DOTALL)
    if not pattern.search(text):
        sys.exit(f"missing {section} markers in {README}")
    return pattern.sub(lambda m: m.group(1) + body + m.group(2), text)


def main() -> None:
    with open(README, encoding="utf-8") as f:
        text = f.read()
    new = replace(replace(replace(text, "CONTRIBUTIONS", contributions()), "PROJECTS", projects()), "ACTIVITY", activity())
    if new != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(new)
    print("updated" if new != text else "unchanged")


if __name__ == "__main__":
    main()
