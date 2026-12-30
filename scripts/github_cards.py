"""Write the profile's GitHub, CodersRank and music cards with fresh numbers.

- stats.svg: the github-stats-extended stats numbers, drawn as a green terminal (stats_card.py).
- langs.svg: the most used languages, aggregated from the GitHub REST API and
  drawn as a heartbeat (langs_card.py). The public top-langs card service is
  currently unavailable, so this reads the byte counts straight from GitHub.
- github.svg: both of them side by side in one image, which the README shows
  full width so the edges line up.
- coderank.svg: the CodersRank score, rank and language badges, drawn as a
  green terminal (coderank_card.py). The linked CodersRank profile belongs to
  the same person's main handle (albatany), because qiho-acebreaker has no
  CodersRank profile yet.
- music.svg: what AceBreaker420 is listening to on Last.fm, redrawn as a green
  terminal (music_card.py). The workflow refreshes it every 30 minutes.

Usage: python3 scripts/github_cards.py dist
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import coderank_card
import langs_card
import music_card
import stats_card

SERVICE = "https://github-stats-extended.vercel.app/api"
GITHUB_API = "https://api.github.com"
STATS = {"rank_icon": "github", "custom_title": "root@qiho-acebreaker:~$ neofetch",
         "show_icons": "true", "include_all_commits": "true", "theme": "onedark"}
GAP = 12  # space between the two cards in github.svg
UA = "github-profile-cards"


def _token():
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def fresh(path, user, params, attempts=3):
    query = urllib.parse.urlencode({"username": user, **params, "v": time.time_ns()})
    req = urllib.request.Request(f"{SERVICE}{path}?{query}", headers={"User-Agent": UA})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError) as e:
            err = f"{path or '/'}: {e}"
            print(f"attempt {attempt + 1}: {err}", file=sys.stderr)
            if attempt < attempts - 1:
                time.sleep(10 * (attempt + 1))
    raise RuntimeError(err)


def gh_get(path, attempts=3):
    """GET a GitHub REST path (authenticated when GITHUB_TOKEN is available)."""
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    token = _token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{GITHUB_API}{path}", headers=headers)
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            err = f"{path}: {e}"
            print(f"attempt {attempt + 1}: {err}", file=sys.stderr)
            if attempt < attempts - 1:
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(err)


def fetch_top_langs(user, limit=langs_card.COUNT):
    """Aggregate language bytes across the user's public repos.

    Forks are included on purpose: qiho-acebreaker is a second account that
    mirrors the same person's projects from the main handle, so skipping
    forks would leave the languages card empty.
    """
    repos, page = [], 1
    while True:
        query = urllib.parse.urlencode({"per_page": 100, "type": "owner", "sort": "pushed", "page": page})
        batch = gh_get(f"/users/{urllib.parse.quote(user)}/repos?{query}")
        if not isinstance(batch, list):
            raise RuntimeError(f"unexpected GitHub repos response for {user}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    per_repo = []
    for repo in repos:
        if not repo.get("size"):
            continue
        full_name = repo.get("full_name")
        if not full_name:
            continue
        counts = gh_get(f"/repos/{full_name}/languages")
        if isinstance(counts, dict) and counts:
            per_repo.append(counts)
    return langs_card.aggregate(per_repo, limit)


def _size(svg):
    m = re.match(r'\s*<svg\b[^>]*?\bwidth="(\d+)"[^>]*?\bheight="(\d+)"', svg)
    return int(m.group(1)), int(m.group(2))


def _title(svg):
    m = re.search(r"<title[^>]*>(.*?)</title>", svg, re.S)
    return m.group(1).strip() if m else ""


def _nest(svg, prefix, x):
    """The card as a nested <svg> at x, its ids renamed so the two cards never clash."""
    for name in set(re.findall(r'\bid="([\w-]+)"', svg)):
        svg = re.sub(rf'(\bid="|url\(#|aria-labelledby="){re.escape(name)}(?=[")])', rf"\g<1>{prefix}-{name}", svg)
    return re.sub(r"^<svg\b", f'<svg x="{x}" y="0"', svg.strip(), count=1)


def combine(left, right, gap=GAP):
    """Both cards in one SVG, side by side and top-aligned."""
    (lw, lh), (rw, rh) = _size(left), _size(right)
    w, h = lw + gap + rw, max(lh, rh)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="cards-t">\n'
            f'<title id="cards-t">{_title(left)}; {_title(right)}</title>\n'
            f"{_nest(left, 'stats', 0)}\n{_nest(right, 'langs', lw + gap)}\n</svg>\n")


def music_card_svg():
    try:
        return music_card.card()
    except Exception as e:  # keep the branch fresh even while Last.fm is down
        print(f"music card fallback: {e}", file=sys.stderr)
        return music_card.render({"tracks": []}, note="Last.fm is not answering right now")


def main():
    user = os.environ.get("GITHUB_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "qiho-acebreaker"
    out = sys.argv[1] if len(sys.argv) > 1 else "dist"
    os.makedirs(out, exist_ok=True)

    stats = stats_card.parse(fresh("", user, STATS))
    langs = fetch_top_langs(user)
    coderank, coderank_data = coderank_card.card()
    cards = {
        "stats.svg": stats_card.render(stats),
        "langs.svg": langs_card.render(langs),
        "coderank.svg": coderank,
        "music.svg": music_card_svg(),
    }
    cards["github.svg"] = combine(cards["stats.svg"], cards["langs.svg"])

    for name, svg in cards.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(svg)
    print(f"wrote {out}/stats.svg (" + ", ".join(f"{l} {v}" for _, l, v in stats["rows"]) + f", rank {stats['rank']})")
    print(f"wrote {out}/langs.svg: " + ", ".join(f'{l["name"]} {l["pct"]:.1f}%' for l in langs))
    print(f"wrote {out}/coderank.svg: top {coderank_data['top']}%, {coderank_card.fmt_score(coderank_data['score'])}, " +
          ", ".join(f"top {b['rank']} {b['language']} {b['country']}" for b in coderank_data["badges"]))
    music_title = cards["music.svg"].split('<title id="t">', 1)[1].split("<", 1)[0] if '<title id="t">' in cards["music.svg"] else "music"
    print(f"wrote {out}/music.svg: {music_title}")
    print(f"wrote {out}/github.svg (both, side by side)")


if __name__ == "__main__":
    main()
