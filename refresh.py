"""Render profile statistics using GitHub CLI and Python 3.11+."""
import json
import re
import subprocess
from collections import Counter
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

CARDS = Path(__file__).parent / "cards"
INK, CREAM, LIME, PINK = "#13121b", "#faf7ed", "#cdfb65", "#ff81b1"


class Calendar(HTMLParser):
    """Match the signed-out profile. GraphQL can put different totals on individual dates."""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.days = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.dates[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        if tag == "tool-tip":
            self.current = self.dates.get(attrs.get("for"))

    def handle_data(self, data):
        if self.current:
            match = re.match(r"(No|[\d,]+) contributions? on ", data.strip())
            if match:
                count = match[1]
                self.days[self.current] = 0 if count == "No" else int(count.replace(",", ""))

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.current = None


def public_stats():
    request = Request("https://github.com/users/Mi-Yomi/contributions",
                      headers={"Accept-Language": "en-US", "User-Agent": "Mi-Yomi-profile"})
    calendar = Calendar()
    with urlopen(request, timeout=25) as response:
        calendar.feed(response.read().decode("utf-8"))
    calendar.close()
    if not calendar.days or len(calendar.dates) != len(calendar.days):
        raise ValueError("Incomplete public contribution calendar")
    pages = subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                     "users/Mi-Yomi/repos?type=owner&per_page=100"])
    repos = [repo for page in json.loads(pages) for repo in page if not repo["private"]]
    return calendar.days, repos


def text(x, y, s, size, color=INK, *, mono=False, align="start", fit=0):
    font = "Consolas,monospace" if mono else "Arial,Helvetica,sans-serif"
    spacing = 0.6 if mono else -size * (0.073 if size >= 64 else 0.035)
    width = f' textLength="{fit}" lengthAdjust="spacingAndGlyphs"' if fit else ""
    return (f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{color}" font-family="{font}" '
            f'font-weight="700" font-size="{size}" letter-spacing="{spacing:.1f}"{width}>{escape(str(s))}</text>')


def rect(x, y, w, h, color, radius=5, opacity=1):
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{radius}" fill="{color}" opacity="{opacity}"/>')


def card(name, w, h, alt, colors, items):
    inner = "\n".join(items)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">
<title>{escape(alt)}</title>
<style>
@media (prefers-reduced-motion:no-preference){{
 .chart{{transform-origin:center bottom;transform-box:fill-box;animation:grow .85s ease-out}}
}}
@keyframes grow{{from{{transform:scaleY(.05)}}}}
</style>
<defs><linearGradient id="bg" x2="1" y2=".6"><stop stop-color="{colors[0]}"/><stop offset="1" stop-color="{colors[1]}"/></linearGradient>
<clipPath id="frame">{rect(8,8,w-16,h-16,INK,31)}</clipPath></defs>
<g clip-path="url(#frame)">
{rect(8,8,w-16,h-16,'url(#bg)',31)}
{inner}
</g>
</svg>
'''
    (CARDS / f"{name}.svg").write_text(svg, encoding="utf-8", newline="\n")


def bars(counts, labels, floor, height, base, accent):
    step = 378 / len(counts)
    top = max(counts)
    out = ['<g class="chart">']
    for i, count in enumerate(counts):
        h = max(3, height * count / max(1, top))
        best = count and count == top
        out.append(rect(36 + step * i, floor - h, step - 6, h, accent if best else base, 5, 1 if best else .36))
    out.append("</g>")
    for i, label in enumerate(labels):
        out.append(text(round(33 + step * (i + .5), 1), floor + 22, label, 15, base, mono=True, align="middle"))
    return out


def activity(days, repos):
    by_month, by_weekday = Counter(), Counter()
    active = streak = best = 0
    for d, n in days.items():
        by_month[d.replace(day=1)] += n
        by_weekday[d.weekday()] += n
        active += n > 0
        streak = streak + 1 if n else 0
        best = max(best, streak)
    total = sum(days.values())
    peak = max(days, key=days.get)
    left = [
        *[f'<circle cx="404" cy="48" r="{r}" fill="none" stroke="white" opacity=".21"/>' for r in range(46,131,18)],
        text(36, 55, "GITHUB  /  LAST 365 DAYS", 15, LIME, mono=True),
        text(30, 172, f"{total:,}", min(135, 600 // len(f"{total:,}")), CREAM),
        text(36, 212, "contribution" if total == 1 else "contributions", 31, CREAM),
        '<path fill="#cdfb65" d="M377 130Q379 165 413 166Q379 168 377 202Q375 168 341 166Q375 165 377 130"/>',
        *bars(list(by_month.values()), [d.strftime("%b")[0] for d in by_month], 325, 91, CREAM, LIME),
        rect(33, 370, 187, 78, CREAM, 16, .13),
        rect(230, 370, 187, 78, CREAM, 16, .13),
        text(49, 398, "PUBLIC REPOS", 14, CREAM, mono=True),
        text(49, 434, len(repos), 33, CREAM),
        text(246, 398, "PEAK DAY", 14, CREAM, mono=True),
        text(246, 434, f"{days[peak]} on {peak:%b} {peak.day}" if total else "—", 24, CREAM,
             fit=152 if days[peak] >= 100 else 0),
    ]
    card("activity", 450, 480, f"{total} contributions in the last 365 days. {len(repos)} public repositories.",
         ("#3e0bf0", "#6b39ff"), left)

    rate = round(100 * active / 365)
    unit_x = 47 + 65 * len(str(best)) if best < 100 else 197
    right = [
        text(36, 55, "LONGEST STREAK", 15, mono=True),
        '<path d="M286 48q8 -10 16 0t16 0t16 0t16 0t16 0t16 0t16 0" stroke="#abce51" stroke-width="4" fill="none"/>',
        text(31, 171, best, 129 if best < 100 else 103),
        text(unit_x, 132, "day" if best == 1 else "days", 38),
        text(unit_x, 168, "in a row", 26),
        f'<circle cx="362" cy="131" r="48" stroke="{INK}" stroke-opacity=".17" stroke-width="9" fill="none"/>',
        f'<circle cx="362" cy="131" r="48" pathLength="100" stroke-dasharray="{rate} 100" '
        f'transform="rotate(-90 362 131)" stroke="{INK}" stroke-linecap="round" stroke-width="9" fill="none"/>',
        text(362, 135, f"{rate}%", 28, align="middle"),
        text(362, 156, "ACTIVE", 12, mono=True, align="middle"),
        rect(35, 201, 380, 54, INK, 27),
        text(225, 237, f"{active} active {'day' if active == 1 else 'days'} out of 365", 24, LIME, align="middle"),
    ]
    # Same Sunday-first week layout as GitHub, including the partial first week.
    start = (min(days).weekday() + 1) % 7
    for i, n in enumerate(days.values(), start):
        x, y = 40 + 7.1 * (i // 7), 277 + 7.1 * (i % 7)
        opacity = min(1, .49 + n / 20) if n else .14
        right.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" fill="{INK}" opacity="{opacity:.2f}"/>')
    right.extend(bars([by_weekday[i] for i in range(7)], "Mon Tue Wed Thu Fri Sat Sun".split(), 419, 75, INK, INK))
    card("days", 450, 480, f"Longest streak of {best} days. {active} active days in the last 365.",
         ("#c6fa52", "#e2f7a9"), right)


def languages(repos):
    counts = Counter(r["language"] for r in repos
                     if not r["fork"] and r["name"] != "Mi-Yomi" and r["language"])
    total = counts.total()
    rows = sorted(counts.items(), key=lambda row: (-row[1], row[0]))
    if len(rows) > 6:
        rows = rows[:5] + [("Other", sum(n for _, n in rows[5:]))]
    if not total:
        raise ValueError("No public repositories with a primary language")
    top, n = rows[0]
    palette = [LIME, PINK, "#ff9365", "#42e3c7", CREAM, "#c2aaff"]
    items = [
        '<circle cx="822" cy="3" r="104" fill="#ff79ab"/>',
        '<path d="M762 80l-67 32" stroke="#cdfb65" stroke-width="36" stroke-linecap="round"/>',
        '<path d="M824 85v54m-27-27h54m-46-19 38 38m0-38-38 38" stroke="#faf7ed" stroke-width="6" stroke-linecap="round"/>',
        text(41, 54, f"PRIMARY LANGUAGE  /  {total} PUBLIC REPOS  /  NO FORKS", 16, LIME, mono=True),
        text(37, 144, top, 92, CREAM, fit=425 if len(top) > 8 else 0),
        text(626, 144, f"{n / total:.0%}", 58, LIME, align="end"),
    ]
    pos = 42
    for (label, count), color in zip(rows, palette):
        width = 816 * count / total
        items.append(rect(pos, 173, max(.5, width - 3), 21, color, 4))
        pos += width
    for i, ((label, count), color) in enumerate(zip(rows, palette)):
        x = 42 + i * 816 / len(rows)
        items.extend([rect(x, 224, 13, 13, color, 3),
                      text(round(x+21), 237, label, 18, CREAM, fit=102 if len(label) > 10 else 0)])
    card("languages", 900, 280, f"Primary language by repository count. {top} leads with {n} of {total}.",
         ("#7142fa", "#4210ea"), items)


if __name__ == "__main__":
    days, repos = public_stats()
    end = max(days)
    days = {d: days[d] for d in sorted(days) if d > end - timedelta(days=365)}
    if len(days) != 365 or not repos:
        raise ValueError("Incomplete GitHub data")
    activity(days, repos)
    languages(repos)
    print(f"Calendar through {end}, {sum(days.values())} contributions, {len(repos)} public repositories.")
