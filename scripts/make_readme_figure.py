"""Draw the README's mark, hero and results figure. Standard library only.

    python scripts/make_readme_figure.py

Writes six SVGs into `docs/assets/`, a light and a dark file of each, and
prints the README's result table:

  mark-*.svg        a net whose mesh tightens to one corner, one knot; no data
  hero-*.svg        the same net as a band: defects above, the audit's mesh,
                    the fines of the ones that fell through; a drawing, no data
  fig-floors-*.svg  mean expected loss per world across the scan-noise regimes
                    for the deterministic floors and the best measured agent,
                    read from `results/v2/analysis.json`

Nothing in the figure is typed here. The floors are named below; the agent is
whichever `agent_*` arm has the lowest loss over all regimes in the file. The
positions, the axis ticks, the world count and every table cell are read or
computed from that file, so a rerun after `scripts/build_v2_tables.py` redraws
the picture and reprints the table.
"""
from __future__ import annotations

import json
import math
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
ANALYSIS = ROOT / "results" / "v2" / "analysis.json"
GRID = "neutral_r250"
NOISES = ["clean", "mild_scan", "noisy_scan"]
FLOORS = ["malha_rules", "ocr_rules", "ocr_rules_book4"]
STRONG_FLOOR = "ocr_rules_book4"

# One accent, green, with a value per ground. docs/brand.md has the ladder.
PALETTE = {
    "light": {
        "ink": "#111111", "accent": "#2e8b1e", "muted": "#666660",
        "mid": "#b9b8ab", "rule": "#d9d8cb",
    },
    "dark": {
        "ink": "#fffff5", "accent": "#6fd35a", "muted": "#9a9a90",
        "mid": "#4d5662", "rule": "#2f3742",
    },
}
# Light strokes look heavier on the dark ground, so the dark files draw thinner.
THIN = {"light": 1.0, "dark": 0.9}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

Point = tuple[float, float]


def n(value: float) -> str:
    """A coordinate, without a trailing `.0`."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def svg(width: float, height: float, title: str, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(width)} {n(height)}" role="img">'
        f"<title>{title}</title>\n" + "\n".join(body) + "\n</svg>\n"
    )


# -- the one primitive: a net of two families of parallel diagonals ---------------


def clip(poly: list[Point], crop: list[Point]) -> list[Point]:
    """Sutherland-Hodgman: `poly` cut to the convex polygon `crop`."""
    m = len(crop)
    area = sum(crop[i][0] * crop[(i + 1) % m][1] - crop[(i + 1) % m][0] * crop[i][1] for i in range(m))
    sign = 1 if area > 0 else -1
    out = poly
    for i in range(m):
        a, b = crop[i], crop[(i + 1) % m]
        src, out = out, []
        side = [sign * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) for p in src]
        for j, p in enumerate(src):
            q, sp, sq = src[(j + 1) % len(src)], side[j], side[(j + 1) % len(src)]
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def stroke(p0: Point, p1: Point, width: float) -> list[Point]:
    """A line as a filled quadrilateral, so the files hold fills only."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    return [
        (p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny),
        (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny),
    ]


class Net:
    """Lines at +theta and -theta, at the same graded positions in both families.

    The outermost lines close the net into a rhombus with its coarse corner on
    the left and its fine corner on the right. `at(i, j)` is the crossing of
    line `i` of one family with line `j` of the other; halves land mid-cell.
    """

    def __init__(self, positions: list[float], theta: float, width: float, left: Point):
        self.s, self.w = positions, width
        self.e1 = (math.cos(theta), math.sin(theta))
        self.e2 = (math.cos(theta), -math.sin(theta))
        self.left = left
        self.reach = (width / 2) / math.sin(2 * theta)

    def point(self, u: float, v: float) -> Point:
        return (
            self.left[0] + u * self.e1[0] + v * self.e2[0],
            self.left[1] + u * self.e1[1] + v * self.e2[1],
        )

    def at(self, i: float, j: float) -> Point:
        def pos(k: float) -> float:
            lo = math.floor(k)
            hi = min(lo + 1, len(self.s) - 1)
            return self.s[lo] + (k - lo) * (self.s[hi] - self.s[lo])

        return self.point(pos(i), pos(j))

    def path(self) -> str:
        end, r = self.s[-1], self.reach
        crop = [
            self.point(-r, -r), self.point(end + r, -r),
            self.point(end + r, end + r), self.point(-r, end + r),
        ]
        polys = []
        for p in self.s:
            polys.append(clip(stroke(self.point(p, -end), self.point(p, 2 * end), self.w), crop))
            polys.append(clip(stroke(self.point(-end, p), self.point(2 * end, p), self.w), crop))
        return "".join("M" + "L".join(f"{n(x)} {n(y)}" for x, y in poly) + "Z" for poly in polys)


def dot(c: Point, r: float, fill: str) -> str:
    return f'<circle cx="{n(c[0])}" cy="{n(c[1])}" r="{n(r)}" fill="{fill}"/>'


# -- mark ---------------------------------------------------------------------------


def mark(theme: str) -> str:
    p = PALETTE[theme]
    theta, width, knot = math.radians(34), 3.2, 6.5
    positions = [0.0, 24.0, 40.0, 50.0]
    half_h = positions[-1] * math.sin(theta) + width / 2 / math.cos(theta)
    pad = width / 2 / math.sin(theta)
    net = Net(positions, theta, width, (pad, half_h))
    body = [f'<path fill="{p["ink"]}" d="{net.path()}"/>', dot(net.at(2, 1), knot, p["accent"])]
    return svg(2 * (pad + positions[-1] * math.cos(theta)), 2 * half_h, "malha", body)


# -- hero ---------------------------------------------------------------------------

# The hero's words: lowercase Satoshi Medium at 26 units, outlined so the file
# needs no font. A path starts at the top left of its line box; the baseline is
# LABEL_BASE below that and the x-height is LABEL_X.
LABELS = {
    "defects": (
        "M6.87 26.58Q5.02 26.58 3.7 25.73Q2.37 24.88 1.65 23.38Q0.94 21.88 0.94 19.94Q0.94 17.99 "
        "1.66 16.47Q2.38 14.95 3.74 14.07Q5.09 13.19 6.98 13.19Q8.45 13.19 9.61 13.8Q10.77 14.41 "
        "11.4 15.59V7.12H13.84V26.26H11.64L11.45 23.96Q10.82 25.23 9.6 25.91Q8.39 26.58 6.87 26.5"
        "8ZM7.36 24.36Q8.62 24.36 9.52 23.79Q10.41 23.22 10.9 22.2Q11.38 21.18 11.38 19.87Q11.38 "
        "18.55 10.9 17.54Q10.41 16.54 9.52 15.96Q8.62 15.38 7.36 15.38Q6.12 15.38 5.23 15.97Q4.34"
        " 16.55 3.87 17.56Q3.39 18.56 3.39 19.87Q3.39 21.18 3.87 22.19Q4.34 23.21 5.23 23.78Q6.12"
        " 24.36 7.36 24.36ZM21.82 26.58Q19.96 26.58 18.53 25.74Q17.11 24.89 16.3 23.38Q15.5 21.88"
        " 15.5 19.91Q15.5 17.92 16.28 16.41Q17.07 14.9 18.47 14.05Q19.87 13.19 21.7 13.19Q23.52 1"
        "3.19 24.87 13.97Q26.21 14.75 26.95 16.15Q27.69 17.56 27.69 19.45V20.37L16.8 20.39L16.85 "
        "18.75H25.26Q25.26 17.16 24.29 16.2Q23.33 15.23 21.71 15.23Q20.5 15.23 19.63 15.77Q18.76 "
        "16.31 18.29 17.33Q17.83 18.35 17.83 19.79Q17.83 22.09 18.87 23.31Q19.9 24.54 21.86 24.54"
        "Q23.29 24.54 24.21 23.97Q25.12 23.4 25.42 22.32H27.71Q27.26 24.34 25.72 25.46Q24.18 26.5"
        "8 21.82 26.58ZM28.03 13.55H35.36V15.6H28.03ZM35.43 7.23V9.33Q35.21 9.33 34.93 9.33Q34.65"
        " 9.33 34.34 9.33Q33.15 9.33 32.75 9.91Q32.34 10.49 32.34 11.52V26.26H29.91V11.52Q29.91 9"
        ".95 30.44 8.98Q30.96 8.02 31.87 7.57Q32.77 7.12 33.93 7.12Q34.29 7.12 34.68 7.15Q35.08 7"
        ".17 35.43 7.23ZM41.69 26.58Q39.82 26.58 38.4 25.74Q36.97 24.89 36.17 23.38Q35.36 21.88 3"
        "5.36 19.91Q35.36 17.92 36.15 16.41Q36.93 14.9 38.33 14.05Q39.73 13.19 41.57 13.19Q43.39 "
        "13.19 44.73 13.97Q46.07 14.75 46.81 16.15Q47.56 17.56 47.56 19.45V20.37L36.67 20.39L36.7"
        "2 18.75H45.12Q45.12 17.16 44.16 16.2Q43.19 15.23 41.58 15.23Q40.36 15.23 39.49 15.77Q38."
        "62 16.31 38.15 17.33Q37.69 18.35 37.69 19.79Q37.69 22.09 38.73 23.31Q39.77 24.54 41.72 2"
        "4.54Q43.16 24.54 44.07 23.97Q44.99 23.4 45.28 22.32H47.58Q47.12 24.34 45.58 25.46Q44.05 "
        "26.58 41.69 26.58ZM48.41 19.91Q48.41 17.92 49.21 16.41Q50 14.9 51.4 14.05Q52.8 13.19 54."
        "66 13.19Q57.05 13.19 58.64 14.46Q60.22 15.72 60.53 17.83H58.07Q57.76 16.63 56.86 16Q55.9"
        "6 15.37 54.73 15.37Q53.59 15.37 52.71 15.93Q51.82 16.48 51.33 17.49Q50.84 18.5 50.84 19."
        "9Q50.84 21.26 51.3 22.27Q51.77 23.28 52.62 23.84Q53.47 24.39 54.62 24.39Q55.93 24.39 56."
        "86 23.74Q57.79 23.1 58.1 21.96H60.56Q60.31 23.34 59.49 24.37Q58.67 25.41 57.42 26Q56.16 "
        "26.58 54.62 26.58Q52.76 26.58 51.36 25.75Q49.96 24.91 49.19 23.42Q48.41 21.92 48.41 19.9"
        "1ZM60.74 13.55H68.17V15.6H60.74ZM65.67 26.26H63.24V9.56H65.67ZM68.28 22.56H70.61Q70.63 2"
        "3.53 71.32 24.09Q72.01 24.66 73.21 24.66Q74.51 24.66 75.21 24.15Q75.92 23.64 75.92 22.78"
        "Q75.92 22.15 75.55 21.73Q75.17 21.31 74.17 21.07L71.93 20.53Q70.26 20.13 69.43 19.27Q68."
        "61 18.4 68.61 17.01Q68.61 15.83 69.22 14.97Q69.83 14.12 70.92 13.66Q72 13.19 73.4 13.19Q"
        "74.79 13.19 75.82 13.68Q76.86 14.17 77.44 15.06Q78.03 15.94 78.04 17.17H75.72Q75.69 16.1"
        "8 75.06 15.63Q74.43 15.09 73.32 15.09Q72.18 15.09 71.56 15.57Q70.93 16.06 70.93 16.93Q70"
        ".93 18.21 72.8 18.67L75.03 19.2Q76.66 19.58 77.45 20.39Q78.25 21.21 78.25 22.62Q78.25 23"
        ".82 77.61 24.72Q76.97 25.62 75.83 26.1Q74.69 26.58 73.17 26.58Q70.93 26.58 69.61 25.48Q6"
        "8.28 24.38 68.28 22.56Z"
    ),
    "audit": (
        "M5.48 26.58Q3.45 26.58 2.3 25.52Q1.15 24.45 1.15 22.73Q1.15 20.98 2.39 19.93Q3.64 18.88 "
        "5.89 18.69L9.89 18.38V18.03Q9.89 16.95 9.5 16.32Q9.11 15.69 8.43 15.42Q7.76 15.14 6.88 1"
        "5.14Q5.35 15.14 4.51 15.78Q3.67 16.41 3.67 17.57H1.54Q1.54 16.24 2.21 15.26Q2.88 14.27 4"
        ".12 13.73Q5.36 13.19 6.99 13.19Q8.58 13.19 9.76 13.75Q10.94 14.3 11.61 15.43Q12.28 16.56"
        " 12.28 18.29V26.26H10.18L9.94 24.19Q9.44 25.3 8.23 25.94Q7.02 26.58 5.48 26.58ZM6.18 24."
        "68Q7.92 24.68 8.91 23.62Q9.9 22.56 9.9 20.79V20.1L6.67 20.37Q5.03 20.5 4.32 21.11Q3.62 2"
        "1.72 3.62 22.63Q3.62 23.66 4.31 24.17Q5 24.68 6.18 24.68ZM23.39 13.55H25.82V26.26H23.63L"
        "23.38 24.32Q22.84 25.33 21.66 25.96Q20.48 26.58 19.1 26.58Q16.87 26.58 15.66 25.19Q14.46"
        " 23.79 14.46 21.45V13.54H16.9V20.64Q16.9 22.68 17.72 23.54Q18.54 24.4 19.95 24.4Q21.63 2"
        "4.4 22.51 23.35Q23.39 22.3 23.39 20.25ZM33.15 26.58Q31.31 26.58 29.98 25.73Q28.66 24.88 "
        "27.94 23.38Q27.22 21.88 27.22 19.94Q27.22 17.99 27.94 16.47Q28.67 14.95 30.02 14.07Q31.3"
        "8 13.19 33.27 13.19Q34.74 13.19 35.9 13.8Q37.06 14.41 37.69 15.59V7.12H40.12V26.26H37.92"
        "L37.73 23.96Q37.11 25.23 35.89 25.91Q34.67 26.58 33.15 26.58ZM33.65 24.36Q34.9 24.36 35."
        "8 23.79Q36.7 23.22 37.18 22.2Q37.66 21.18 37.66 19.87Q37.66 18.55 37.18 17.54Q36.7 16.54"
        " 35.8 15.96Q34.9 15.38 33.65 15.38Q32.41 15.38 31.52 15.97Q30.62 16.55 30.15 17.56Q29.68"
        " 18.56 29.68 19.87Q29.68 21.18 30.15 22.19Q30.62 23.21 31.52 23.78Q32.41 24.36 33.65 24."
        "36ZM42.62 26.26V13.55H45.05V26.26ZM43.82 10.52Q43.15 10.52 42.68 10.04Q42.2 9.57 42.2 8."
        "91Q42.2 8.24 42.68 7.77Q43.15 7.29 43.82 7.29Q44.48 7.29 44.95 7.77Q45.43 8.24 45.43 8.9"
        "1Q45.43 9.57 44.95 10.04Q44.48 10.52 43.82 10.52ZM46.2 13.55H53.63V15.6H46.2ZM51.13 26.2"
        "6H48.7V9.56H51.13Z"
    ),
    "fines": (
        "M0.42 13.55H7.75V15.6H0.42ZM7.82 7.23V9.33Q7.6 9.33 7.32 9.33Q7.04 9.33 6.73 9.33Q5.54 9"
        ".33 5.13 9.91Q4.73 10.49 4.73 11.52V26.26H2.3V11.52Q2.3 9.95 2.82 8.98Q3.35 8.02 4.26 7."
        "57Q5.16 7.12 6.32 7.12Q6.68 7.12 7.07 7.15Q7.47 7.17 7.82 7.23ZM8.97 26.26V13.55H11.4V26"
        ".26ZM10.18 10.52Q9.51 10.52 9.03 10.04Q8.56 9.57 8.56 8.91Q8.56 8.24 9.03 7.77Q9.51 7.29"
        " 10.18 7.29Q10.84 7.29 11.31 7.77Q11.78 8.24 11.78 8.91Q11.78 9.57 11.31 10.04Q10.84 10."
        "52 10.18 10.52ZM16.34 26.26H13.91V13.55H16.11L16.37 15.5Q16.98 14.41 18.12 13.8Q19.25 13"
        ".19 20.6 13.19Q23.1 13.19 24.28 14.62Q25.47 16.04 25.47 18.47V26.26H23.04V19.03Q23.04 17"
        ".11 22.2 16.26Q21.37 15.41 19.96 15.41Q18.24 15.41 17.29 16.53Q16.34 17.65 16.34 19.51ZM"
        "33.32 26.58Q31.45 26.58 30.03 25.74Q28.6 24.89 27.79 23.38Q26.99 21.88 26.99 19.91Q26.99"
        " 17.92 27.78 16.41Q28.56 14.9 29.96 14.05Q31.36 13.19 33.19 13.19Q35.01 13.19 36.36 13.9"
        "7Q37.7 14.75 38.44 16.15Q39.18 17.56 39.18 19.45V20.37L28.29 20.39L28.35 18.75H36.75Q36."
        "75 17.16 35.78 16.2Q34.82 15.23 33.21 15.23Q31.99 15.23 31.12 15.77Q30.25 16.31 29.78 17"
        ".33Q29.32 18.35 29.32 19.79Q29.32 22.09 30.36 23.31Q31.4 24.54 33.35 24.54Q34.78 24.54 3"
        "5.7 23.97Q36.61 23.4 36.91 22.32H39.21Q38.75 24.34 37.21 25.46Q35.67 26.58 33.32 26.58ZM"
        "39.84 22.56H42.16Q42.18 23.53 42.88 24.09Q43.57 24.66 44.77 24.66Q46.07 24.66 46.77 24.1"
        "5Q47.47 23.64 47.47 22.78Q47.47 22.15 47.1 21.73Q46.73 21.31 45.72 21.07L43.49 20.53Q41."
        "81 20.13 40.99 19.27Q40.16 18.4 40.16 17.01Q40.16 15.83 40.77 14.97Q41.39 14.12 42.47 13"
        ".66Q43.56 13.19 44.96 13.19Q46.35 13.19 47.38 13.68Q48.41 14.17 49 15.06Q49.58 15.94 49."
        "6 17.17H47.27Q47.24 16.18 46.61 15.63Q45.98 15.09 44.87 15.09Q43.73 15.09 43.11 15.57Q42"
        ".49 16.06 42.49 16.93Q42.49 18.21 44.36 18.67L46.59 19.2Q48.22 19.58 49.01 20.39Q49.8 21"
        ".21 49.8 22.62Q49.8 23.82 49.16 24.72Q48.52 25.62 47.38 26.1Q46.24 26.58 44.73 26.58Q42."
        "49 26.58 41.16 25.48Q39.84 24.38 39.84 22.56Z"
    ),
}
LABEL_BASE, LABEL_X = 26.26, 12.71

# Radius of each defect, left to right. The last one is the one the mesh holds.
HERO_DEFECTS = [11.0, 8.0, 14.0, 10.0, 7.0, 5.0, 11.0]
# The mesh doubles twice along the band. Where each grade starts, in half cells
# of the coarsest one, out of HERO_SPAN.
HERO_GRADES, HERO_SPAN = [0, 7, 12], 16


def strands(x: float, lo: float, hi: float, mid: float, reach: float, slope: float) -> str:
    """The two diagonals through `(x, mid)`, cut to `lo..hi`; empty if nothing is left."""
    a, b = max(x - reach, lo), min(x + reach, hi)
    if a >= b:
        return ""
    ends = [(mid + sign * (a - x) * slope, mid + sign * (b - x) * slope) for sign in (1, -1)]
    return "".join(f"M{n(a)} {n(ya)}L{n(b)} {n(yb)}" for ya, yb in ends)


def hero(theme: str) -> str:
    p = PALETTE[theme]
    w, h, left, x0, mid, rows, half = 880.0, 288.0, 24.0, 168.0, 144.0, 98.0, 43.0
    slope = math.tan(math.radians(34))
    reach = 2 * half
    x1, y0, y1 = x0 + HERO_SPAN * half, mid - reach * slope, mid + reach * slope
    net = [f"M{n(x0)} {n(y0)}H{n(x1)}M{n(x0)} {n(y1)}H{n(x1)}"]
    for grade, start in enumerate(HERO_GRADES):
        step = reach / 2**grade
        # A line still crosses the band from two half cells past its end. Even
        # positions of a finer grade are lines the coarser grade already drew.
        for j in range((HERO_SPAN + 2) * 2**grade // 2):
            if grade == 0 or j % 2:
                net.append(strands(x0 + j * step, x0 + start * half, x1, mid, reach, slope))
    # The caught knot sits on a crossing of the finest grade; the rest step left from it.
    knot = x1 - half
    xs = [knot - rows * k for k in range(len(HERO_DEFECTS))][::-1]
    lines = f'stroke="{p["mid"]}" stroke-width="{n(2 * THIN[theme])}" d="{"".join(net)}"'
    body = [f'<path fill="none" {lines}/>']
    body += [dot((x, mid - rows), r, p["mid"]) for x, r in zip(xs, HERO_DEFECTS)]
    body += [dot((x, mid + rows), r, p["ink"]) for x, r in zip(xs[:-1], HERO_DEFECTS)]
    body.append(dot((knot, mid), HERO_DEFECTS[-1], p["accent"]))
    words = (("defects", mid - rows, "muted"), ("audit", mid, "muted"), ("fines", mid + rows, "ink"))
    for word, y, tone in words:
        at = f"translate({n(left)} {n(y + LABEL_X / 2 - LABEL_BASE)})"
        body.append(f'<path fill="{p[tone]}" transform="{at}" d="{LABELS[word]}"/>')
    title = (
        "Defects fall on the audit's net. Six pass its wide openings and land as fines; "
        "one is caught where the mesh is fine"
    )
    return svg(w, h, title, body)


# -- figure -------------------------------------------------------------------------


def load_grid() -> tuple[list[str], dict[str, list[float]], int]:
    """Arms to draw, their mean loss per regime, and the worlds behind each cell."""
    cells = json.loads(ANALYSIS.read_text())["grid"][GRID]
    complete = {
        arm for arm in {key.split("|")[0] for key in cells}
        if all(f"{arm}|{noise}" in cells for noise in NOISES)
    }
    agents = sorted(a for a in complete if a.startswith("agent_"))
    best = min(agents, key=lambda a: sum(cells[f"{a}|{noise}"]["mean_loss"] for noise in NOISES))
    arms = [FLOORS[0], FLOORS[1], best, FLOORS[2]]
    loss = {arm: [cells[f"{arm}|{noise}"]["mean_loss"] for noise in NOISES] for arm in arms}
    worlds = {cells[f"{arm}|{noise}"]["n_worlds"] for arm in arms for noise in NOISES}
    assert len(worlds) == 1, f"cells differ in n_worlds: {worlds}"
    return arms, loss, worlds.pop()


def ticks(top: float) -> list[int]:
    """Round axis ticks from zero, about four of them, on a 1-2-5 step."""
    raw = top / 4
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    return [int(step * i) for i in range(int(top // step) + 1)]


def spread(ys: list[float], gap: float) -> list[float]:
    """Push label baselines apart until neighbours are at least `gap` apart."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for _ in range(50):
        for a, b in pairwise(order):
            short = gap - (out[b] - out[a])
            if short > 0:
                out[a] -= short / 2
                out[b] += short / 2
    return out


# Right edge of the axis numbers; the rules, the lines and the note start 12 past it.
GUTTER = 84.0


def figure(theme: str, arms: list[str], loss: dict[str, list[float]], worlds: int) -> str:
    p = PALETTE[theme]
    width, height = 880.0, 446.0
    top, base = 22.0, 352.0
    xs = [GUTTER + 52, GUTTER + 262, GUTTER + 472]
    peak = max(max(v) for v in loss.values())

    def y(value: float) -> float:
        return base - (value / peak) * (base - top)

    body = [f'<g font-family="{FONT}" font-size="23">']
    for t in ticks(peak):
        rule = f"M{n(GUTTER + 12)} {n(y(t))}H{n(xs[-1] + 24)}"
        body.append(f'<path d="{rule}" stroke="{p["rule"]}" stroke-width="1.5"/>')
        number = f'x="{n(GUTTER)}" y="{n(y(t) + 8)}" text-anchor="end"'
        body.append(f'<text {number} fill="{p["muted"]}">{t:,}</text>')
    for x, noise in zip(xs, NOISES):
        label = noise.replace("_", " ")
        body.append(f'<text x="{n(x)}" y="388" text-anchor="middle" fill="{p["muted"]}">{label}</text>')

    # The weak floors go first and quiet; the agent and the strongest floor sit on top.
    labels = dict(zip(arms, spread([y(loss[arm][-1]) + 8 for arm in arms], 30)))
    for arm in sorted(arms, key=lambda a: a.startswith("agent_") + 2 * (a == STRONG_FLOOR)):
        agent, strong = arm.startswith("agent_"), arm == STRONG_FLOOR
        key = agent or strong
        colour = p["accent"] if strong else p["ink"] if agent else p["mid"]
        weight = n((3.5 if key else 2) * THIN[theme])
        pts = [(x, y(v)) for x, v in zip(xs, loss[arm])]
        line = "M" + "L".join(f"{n(px)} {n(py)}" for px, py in pts)
        body.append(f'<path d="{line}" fill="none" stroke="{colour}" stroke-width="{weight}"/>')
        body += [dot(pt, 6 if key else 4.5, colour) for pt in pts]
        name = f'x="{n(xs[-1] + 20)}" y="{n(labels[arm])}" fill="{p["ink" if key else "muted"]}"'
        body.append(f"<text {name}>{arm}</text>")
    foot = f"R$ per world, {worlds} worlds per point; lower is better"
    body.append(f'<text x="{n(GUTTER + 12)}" y="436" fill="{p["muted"]}">{foot}</text>')
    body.append("</g>")
    title = "Mean expected loss per world across scan noise: deterministic floors and the best agent"
    return svg(width, height, title, body)


def table(arms: list[str], loss: dict[str, list[float]]) -> str:
    head = "| Arm | " + " | ".join(noise.replace("_", " ") for noise in NOISES) + " |"
    rows = [head, "|---|" + "---:|" * len(NOISES)]
    rows += [f"| `{arm}` | " + " | ".join(f"{v:,.0f}" for v in loss[arm]) + " |" for arm in arms]
    return "\n".join(rows)


def main() -> None:
    arms, loss, worlds = load_grid()
    OUT.mkdir(parents=True, exist_ok=True)
    for theme in PALETTE:
        (OUT / f"mark-{theme}.svg").write_text(mark(theme))
        (OUT / f"hero-{theme}.svg").write_text(hero(theme))
        (OUT / f"fig-floors-{theme}.svg").write_text(figure(theme, arms, loss, worlds))
    print(f"wrote 6 SVGs to {OUT.relative_to(ROOT)}\n")
    print(table(arms, loss))


if __name__ == "__main__":
    main()
