#!/usr/bin/env python3
"""neofetch-style card for the GitHub profile README  ->  assets/neofetch.svg

GitHub workflows (.github/workflows/neofetch.yml runs it daily) refreshes the numbers itself:
the repo list, stars and followers come from the GitHub API, then every repo is cloned to
count languages, commits and lines changed.

Locally:
  python3 neofetch.py --offline          re-render from the numbers saved in neofetch.json
  python3 neofetch.py --repos-dir DIR --repos 11 --stars 3 --followers 3
                                         count from repos already cloned into DIR

Change what the card says in info_rows() below. Standard library only.
"""
import argparse
import base64
import collections
import datetime as dt
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from html import escape

USER = os.environ.get("GH_USER", "kerthmfy")
NAME = "kerth"
HERE = os.path.dirname(os.path.abspath(__file__))
SVG_OUT = os.path.join(HERE, "assets", "neofetch.svg")
DATA = os.path.join(HERE, "neofetch.json")
FONTS = os.path.join(HERE, "assets", "font")

# --------------------------------------------------------------------------- counting
EXT = {
    ".m": "Objective-C", ".mm": "Objective-C", ".x": "Logos", ".xm": "Logos", ".xi": "Logos",
    ".py": "Python", ".kt": "Kotlin", ".kts": "Kotlin", ".java": "Java", ".swift": "Swift",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".html": "HTML", ".htm": "HTML",
    ".css": "CSS", ".scss": "CSS", ".js": "JavaScript", ".mjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".c": "C", ".cpp": "C++", ".cc": "C++",
    ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".lua": "Lua",
}
VENDORED = re.compile(
    r"(^|/)(\.git|node_modules|vendor|vendors|third[_-]?party|external|deps|Pods|Carthage|mbedtls"
    r"|build|dist|__pycache__|\.?venv|\.?theos|\.gradle)(/|$)", re.I)
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Podfile.lock",
             "Gemfile.lock", "Cargo.lock", "composer.lock"}


def count_languages(repo_dir):
    """Bytes of source per language in the repo's current tree (vendored code skipped)."""
    found, headers = collections.Counter(), 0
    for root, dirs, files in os.walk(repo_dir):
        rel = os.path.relpath(root, repo_dir)
        dirs[:] = [d for d in dirs if not VENDORED.search(os.path.join(rel, d))]
        for f in files:
            p = os.path.join(root, f)
            if os.path.islink(p) or ".min." in f:
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext == ".h":
                headers += os.path.getsize(p)
            elif ext in EXT:
                found[EXT[ext]] += os.path.getsize(p)
    if headers:  # headers belong to whichever C-family language the repo actually uses
        found["Objective-C" if found["Objective-C"] else "C"] += headers
    return found


def git(repo_dir, *args):
    return subprocess.run(["git", "-C", repo_dir, *args], capture_output=True, text=True, check=True).stdout


def git_stats(repo_dir):
    commits = int(git(repo_dir, "rev-list", "--count", "HEAD").strip() or 0)
    added = deleted = 0
    for line in git(repo_dir, "log", "--numstat", "--format=").splitlines():
        parts = line.split("\t")
        if len(parts) != 3 or parts[0] == "-":
            continue
        path = parts[2]
        if VENDORED.search(path) or os.path.basename(path) in LOCKFILES:
            continue
        added += int(parts[0])
        deleted += int(parts[1])
    dates = git(repo_dir, "log", "--format=%as").split()
    return commits, added, deleted, min(dates) if dates else None


def summarize(repo_dirs, repos, stars, followers):
    langs = collections.Counter()
    commits = added = deleted = 0
    firsts = []
    for d in repo_dirs:
        langs.update(count_languages(d))
        c, a, r, first = git_stats(d)
        commits, added, deleted = commits + c, added + a, deleted + r
        if first:
            firsts.append(first)
    return {
        "repos": repos, "stars": stars, "followers": followers,
        "commits": commits, "added": added, "deleted": deleted,
        "first_commit": min(firsts) if firsts else dt.date.today().isoformat(),
        "languages": dict(langs.most_common()),
        "updated": dt.date.today().isoformat(),
    }


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "neofetch-readme"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def gather_from_github():
    user = api(f"/users/{USER}")
    repos, page = [], 1
    while True:
        batch = api(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in own)
    # the profile repo itself only holds this card, so it stays out of the code stats
    code = [r for r in own if r["name"].lower() != USER.lower()]
    with tempfile.TemporaryDirectory() as tmp:
        dirs = []
        for r in code:
            dest = os.path.join(tmp, r["name"])
            subprocess.run(["git", "clone", "--quiet", "--no-tags", "--single-branch", r["clone_url"], dest], check=True)
            dirs.append(dest)
        return summarize(dirs, user["public_repos"], stars, user["followers"])


# --------------------------------------------------------------------------- drawing
FS, CW, LH = 14, 8.4, 18          # font size, char advance (JetBrains Mono = .6em), line height
G, Y, O, R, P, B = "#72d35a", "#f7c948", "#f5923e", "#f0625f", "#c77dff", "#4cb5f5"   # rainbow, top to bottom
TXT, DIM, WHITE = "#d6dde4", "#6e7681", "#f0f6fc"
LANG_COLOR = {
    "Objective-C": "#58a6ff", "Python": "#ffd343", "HTML": "#f0883e", "Kotlin": "#bc8cff",
    "JavaScript": "#7ee787", "Logos": "#ff7b9c", "Shell": "#56d4dd", "CSS": "#d2a8ff",
    "Swift": "#ff8f5e", "C": "#a5b0bd", "TypeScript": "#3fa7ff", "Java": "#e5a35a",
}


def kv(key, value, color, width=10):
    return [(key.ljust(width), color, True), (value, TXT, False)]


def lang_lines(langs):
    total = sum(langs.values()) or 1
    top = list(langs.items())[:6]
    shares = [(n, b / total) for n, b in top]
    rest = 1 - sum(s for _, s in shares)
    # 40-cell bar, largest-remainder rounding so the cells always add up to 40
    cells = 40
    raw = [(n, s * cells) for n, s in shares] + ([("Other", rest * cells)] if rest > 0.005 else [])
    counts = {n: int(v) for n, v in raw}
    for n, v in sorted(raw, key=lambda x: x[1] - int(x[1]), reverse=True)[: cells - sum(counts.values())]:
        counts[n] += 1
    bar = [("Languages ", Y, True)] + [("█" * counts[n], LANG_COLOR.get(n, DIM), False, "bar") for n, _ in raw if counts[n]]
    legend = []
    for i in range(0, len(shares), 3):
        row = [(" " * 10, TXT, False)]
        for n, s in shares[i:i + 3]:
            row += [("■ ", LANG_COLOR.get(n, DIM), False), (f"{n} {round(s * 100)}%  ", TXT, False)]
        legend.append(row)
    return [bar] + legend


def uptime(first_iso, today):
    first = dt.date.fromisoformat(first_iso)
    y, m, d = today.year - first.year, today.month - first.month, today.day - first.day
    if d < 0:
        m -= 1
        d += (today.replace(day=1) - dt.timedelta(days=1)).day
    if m < 0:
        y -= 1
        m += 12
    parts = [f"{n} {u}{'s' if n != 1 else ''}" for n, u in ((y, "year"), (m, "month"), (d, "day")) if n]
    return ", ".join(parts) or "0 days"


def info_rows(d):
    today = dt.date.fromisoformat(d["updated"])
    head = len(NAME) + 1 + len(USER)
    return [
        [(NAME, G, True), ("@", WHITE, True), (USER, G, True)],
        [("─" * head, DIM, False)],
        kv("OS", "FleshOS, unfortunately.", G),
        kv("Kernel", "everybody says linux so.. linux", G),
        kv("Uptime", f"{uptime(d['first_commit'], today)} since first commit", G),
        kv("Packages", f"{d['repos']} repos, 1 cydia source", G),
        kv("Theme", " i love skeuomorphism, always will be.", G),
        kv("Status", "alive", G),
        [],
        *lang_lines(d["languages"]),
        kv("Targets", " Legacy iOS · iPods · Android · yes  ", Y),
        [],
        kv("Building", "Marquee · Matinee · synclassic · Scrubbey", O),
        kv("", "ylite · imdb-ios6-revival · shrinkdatvidboi", O),
        [],
        kv("Web", "kerthmfy.github.io/thegoat", R),
        kv("Bluesky", "@kerthfyadao.bsky.social", R),
        kv("Mastodon", "@kerthfyadao@mastodon.social", R),
        kv("LinkedIn", "in/kerthfyadao", R),
        kv("Hire me", "..im begging at this point", R),
        [],
        kv("GitHub", f"{d['repos']} repos · {d['stars']} stars · {d['followers']} followers", P),
        kv("Commits", f"{d['commits']:,} · +{d['added']:,} / -{d['deleted']:,} lines", P),
        [],
        [("███", c, False, "swatch") for c in ("#484f58", "#ff7b72", "#3fb950", "#d29922", "#58a6ff", "#bc8cff", "#39c5cf", "#b1bac4")],
        [("███", c, False, "swatch") for c in ("#6e7681", "#ffa198", "#56d364", "#e3b341", "#79c0ff", "#d2a8ff", "#56d4dd", "#ffffff")],
    ]


def shape(kind, x, y, n, c):
    """Solid blocks drawn as shapes: block glyphs leave hairline seams between characters."""
    w = n * CW
    if kind == "bar":
        return (f'<rect x="{x:.1f}" y="{y - 11}" width="{w:.1f}" height="11" fill="{c}"/>'
                f'<rect x="{x:.1f}" y="{y - 11}" width="{w:.1f}" height="4.5" fill="#fff" opacity=".22"/>')
    if kind == "swatch":
        return f'<rect x="{x:.1f}" y="{y - 13}" width="{w:.1f}" height="18" fill="{c}"/>'
    return ""


def text_row(segs, x, y, delay=None):
    bold_attr = ' font-weight="bold"'
    spans, shapes, col = [], [], 0
    for seg in segs:
        t, c, bold = seg[:3]
        if len(seg) > 3:
            shapes.append(shape(seg[3], x + col * CW, y, len(t), c))
            t = " " * len(t)
        spans.append(f'<tspan fill="{c}"{bold_attr if bold else ""}>{escape(t)}</tspan>')
        col += len(t)
    anim = f' class="o" style="animation-delay:{delay:.2f}s"' if delay is not None else ""
    return f'<g{anim}><text x="{x:.1f}" y="{y}" xml:space="preserve">{"".join(spans)}</text>{"".join(shapes)}</g>'


def gel(cx, cy, dark, base, light, rim, gid):
    return (f'<radialGradient id="{gid}" cx=".5" cy=".8" r=".8"><stop offset="0" stop-color="{light}"/>'
            f'<stop offset=".55" stop-color="{base}"/><stop offset="1" stop-color="{dark}"/></radialGradient>'
            f'<circle cx="{cx}" cy="{cy}" r="6.5" fill="url(#{gid})" stroke="{rim}"/>'
            f'<ellipse cx="{cx}" cy="{cy - 2.7:.1f}" rx="4" ry="2.6" fill="url(#gelHi)"/>')


def font_face(weight, fname):
    with open(os.path.join(FONTS, fname), "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return (f"@font-face{{font-family:'JBM';font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")


def render(d):
    info = info_rows(d)
    M, TB = 16, 30                                  # outer margin (room for the shadow), title bar
    WW = 860
    tx = M + 22
    y0 = M + TB + 28
    rows_total = 2 + len(info) + 2                  # command, gap, output, gap, final prompt
    WH = TB + 28 + (rows_total - 1) * LH + 20
    W, H = WW + 2 * M, WH + 2 * M
    info_x = tx

    prompt = f"{USER}:~ {NAME}$ "
    cmd = "neofetch"
    t_type, per_key = 0.5, 0.085
    t_enter = t_type + per_key * len(cmd) + 0.25
    t_out, per_row = t_enter + 0.1, 0.04

    body = [text_row([(prompt, TXT, False)], tx, y0)]
    px = tx + CW * len(prompt)
    for i, ch in enumerate(cmd):
        body.append(f'<text x="{px + CW * i:.1f}" y="{y0}" fill="{WHITE}" class="o" '
                    f'style="animation-delay:{t_type + per_key * (i + 1):.2f}s">{ch}</text>')
    xs = ";".join(f"{px + CW * i:.1f}" for i in range(len(cmd) + 1))
    body.append(f'<rect x="{px:.1f}" y="{y0 - 13}" width="{CW}" height="17" fill="{TXT}" class="blink">'
                f'<animate attributeName="x" values="{xs}" calcMode="discrete" begin="{t_type}s" '
                f'dur="{per_key * (len(cmd) + 1):.3f}s" fill="freeze"/>'
                f'<set attributeName="visibility" to="hidden" begin="{t_enter}s"/></rect>')

    for i, segs in enumerate(info):
        if segs:
            body.append(text_row(segs, info_x, y0 + (2 + i) * LH, t_out + per_row * i))

    last = y0 + (rows_total - 1) * LH
    t_done = t_out + per_row * len(info) + 0.2
    body.append(f'<g class="o" style="animation-delay:{t_done:.2f}s">'
                + text_row([(prompt, TXT, False)], tx, last)
                + f'<rect x="{px:.1f}" y="{last - 13}" width="{CW}" height="17" fill="{TXT}" class="blink"/>'
                + f'<text x="{M + WW - 22}" y="{last}" text-anchor="end" fill="{DIM}"># updated {d["updated"]}</text></g>')

    ui = "'Lucida Grande','Lucida Sans Unicode','Helvetica Neue',Helvetica,Arial,sans-serif"
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{NAME}@{USER}: neofetch">
<title>{NAME}@{USER}</title>
<style>
{font_face(400, "JetBrainsMono-Regular-subset.woff2")}
{font_face(700, "JetBrainsMono-Bold-subset.woff2")}
.term text{{font-family:'JBM',Menlo,Monaco,Consolas,'DejaVu Sans Mono','Courier New',monospace;font-size:{FS}px}}
.o{{opacity:0;animation:on .01s linear forwards}}
@keyframes on{{to{{opacity:1}}}}
.blink{{animation:blink 1.1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
</style>
<defs>
  <filter id="shadow" x="-5%" y="-5%" width="110%" height="112%"><feDropShadow dx="0" dy="6" stdDeviation="7" flood-color="#000" flood-opacity=".45"/></filter>
  <filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="40"/></filter>
  <linearGradient id="titlebar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f2f2f2"/><stop offset="1" stop-color="#bfbfbf"/></linearGradient>
  <linearGradient id="gelHi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset="1" stop-color="#fff" stop-opacity=".1"/></linearGradient>
  <clipPath id="win"><rect x="{M}" y="{M}" width="{WW}" height="{WH}" rx="9"/></clipPath>
</defs>
<rect x="{M}" y="{M}" width="{WW}" height="{WH}" rx="9" fill="#0d0f12" filter="url(#shadow)"/>
<g clip-path="url(#win)">
  <rect x="{M}" y="{M}" width="{WW}" height="{WH}" fill="#0d0f12"/>
  <g filter="url(#blur)" opacity=".28">
    <circle cx="{M + WW - 120}" cy="{M + 120}" r="110" fill="#2f6fd6"/>
    <circle cx="{M + WW - 300}" cy="{M + WH - 60}" r="90" fill="#8e44ad"/>
    <circle cx="{M + 140}" cy="{M + WH - 90}" r="80" fill="#127f7f"/>
  </g>
  <path d="M{M} {M + TB}h{WW}v-{TB}h-{WW}z" fill="url(#titlebar)"/>
  <rect x="{M}" y="{M + .5}" width="{WW}" height="1" fill="#fff" opacity=".9"/>
  <rect x="{M}" y="{M + TB}" width="{WW}" height="1" fill="#6b6b6b"/>
</g>
<rect x="{M + .5}" y="{M + .5}" width="{WW - 1}" height="{WH - 1}" rx="8.5" fill="none" stroke="#000" stroke-opacity=".55"/>
{gel(M + 20, M + 15, "#a8231c", "#e2453c", "#ff9d8f", "#8f2a24", "gR")}
{gel(M + 41, M + 15, "#a8700c", "#e9a520", "#ffe08a", "#93670e", "gY")}
{gel(M + 62, M + 15, "#2c7a1f", "#4fb43a", "#a8f08f", "#2b6a20", "gG")}
<g font-family="{ui}" font-size="13" text-anchor="middle">
  <text x="{M + WW / 2}" y="{M + 20}" fill="#fff" opacity=".8">{NAME} — neofetch — 80×24</text>
  <text x="{M + WW / 2}" y="{M + 19}" fill="#2a2a2a">{NAME} — neofetch — 80×24</text>
</g>
<g class="term">
{chr(10).join(body)}
</g>
</svg>
'''
    os.makedirs(os.path.dirname(SVG_OUT), exist_ok=True)
    with open(SVG_OUT, "w") as f:
        f.write(svg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="re-render from neofetch.json")
    ap.add_argument("--repos-dir", help="folder of already-cloned repos (skips the API)")
    ap.add_argument("--repos", type=int, default=0)
    ap.add_argument("--stars", type=int, default=0)
    ap.add_argument("--followers", type=int, default=0)
    a = ap.parse_args()
    if a.offline:
        with open(DATA) as f:
            d = json.load(f)
    elif a.repos_dir:
        dirs = sorted(os.path.join(a.repos_dir, n) for n in os.listdir(a.repos_dir)
                      if os.path.isdir(os.path.join(a.repos_dir, n, ".git")) and n.lower() != USER.lower())
        d = summarize(dirs, a.repos, a.stars, a.followers)
    else:
        d = gather_from_github()
    with open(DATA, "w") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    render(d)
    print(json.dumps({k: v for k, v in d.items() if k != "languages"}), list(d["languages"])[:6])


if __name__ == "__main__":
    main()
