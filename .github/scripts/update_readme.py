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


def total_contributions() -> int:
    query = 'query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{totalContributions}}}}'
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"u": USER}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]


def write_badge(total: int) -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="110" viewBox="0 0 495 110">'
        '<rect width="495" height="110" rx="4.5" fill="#0C1014"/>'
        '<text x="247.5" y="60" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif" '
        f'font-size="44" font-weight="700" fill="#2AA889">{total:,}</text>'
        '<text x="247.5" y="88" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif" '
        'font-size="14" fill="#599CAB">public contributions in the last year</text></svg>\n'
    )
    os.makedirs("stats", exist_ok=True)
    with open("stats/contributions.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def write_stats_card() -> None:
    user = get(f"/users/{USER}")
    repos = [r for r in get(f"/users/{USER}/repos?per_page=100&type=owner") if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in repos)
    prs = get("/search/issues?q=" + urllib.parse.quote(f"author:{USER} type:pr -user:{USER}") + "&per_page=1")["total_count"]
    merged = get("/search/issues?q=" + urllib.parse.quote(f"author:{USER} type:pr is:merged -user:{USER}") + "&per_page=1")["total_count"]
    langs: dict[str, int] = {}
    for r in repos:
        if r["language"]:
            langs[r["language"]] = langs.get(r["language"], 0) + 1
    top = sorted(langs.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    font = 'font-family="Segoe UI, Ubuntu, sans-serif"'
    stats = [("Public repositories", len(repos)), ("Stars earned", stars), ("Pull requests to other projects", prs),
             ("Pull requests merged", merged), ("Followers", user["followers"])]
    rows = "".join(f'<text x="25" y="{70 + 25 * i}" {font} font-size="14" fill="#599CAB">{label}</text>'
                   f'<text x="270" y="{70 + 25 * i}" text-anchor="end" {font} font-size="14" font-weight="700" fill="#2AA889">{value:,}</text>'
                   for i, (label, value) in enumerate(stats))
    lang_rows = "".join(f'<text x="310" y="{70 + 25 * i}" {font} font-size="14" fill="#599CAB">{name}</text>'
                        f'<text x="470" y="{70 + 25 * i}" text-anchor="end" {font} font-size="14" font-weight="700" fill="#2AA889">{n} repos</text>'
                        for i, (name, n) in enumerate(top))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="200" viewBox="0 0 495 200">'
        '<rect width="495" height="200" rx="4.5" fill="#0C1014"/>'
        f'<text x="25" y="35" {font} font-size="18" font-weight="600" fill="#2AA889">GitHub stats</text>'
        f'<text x="310" y="35" {font} font-size="18" font-weight="600" fill="#2AA889">Top languages</text>'
        f'{rows}{lang_rows}</svg>\n'
    )
    with open("stats/github-stats.svg", "w", encoding="utf-8") as f:
        f.write(svg)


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

    total = total_contributions()
    write_badge(total)
    write_stats_card()
    prs_total = sum(len(r["merged"]) + len(r["open"]) + len(r["closed"]) for r in repos.values())
    merged = sum(len(r["merged"]) for r in repos.values())
    issues_total = sum(len(r["issues"]) for r in repos.values())
    return "\n".join([
        f"**{total:,}** public contributions in the last year.",
        "",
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
    new = replace(replace(text, "CONTRIBUTIONS", contributions()), "PROJECTS", projects())
    if new != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(new)
    print("updated" if new != text else "unchanged")


if __name__ == "__main__":
    main()
