"""Draw the README's mark, hero and results figure. Standard library only.

    python scripts/make_readme_figure.py

Writes six SVGs into `docs/assets/`, a light and a dark file of each, and
prints the README's result table:

  mark-*.svg        a net whose mesh tightens to one corner, one knot; no data
  hero-*.svg        the same net drawn wide; a drawing, no data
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

# One accent, green, with a value per ground. docs/brand.md has the contrast.
PALETTE = {
    "light": {"ink": "#111111", "accent": "#2e8b1e", "muted": "#666660"},
    "dark": {"ink": "#fffff5", "accent": "#6fd35a", "muted": "#9a9a90"},
}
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


def graded(total: float, gaps: int, ratio: float) -> list[float]:
    """`gaps + 1` positions from 0 to `total`; each gap is `ratio` times the last."""
    first = total * (1 - ratio) / (1 - ratio**gaps)
    out = [0.0]
    for i in range(gaps):
        out.append(out[-1] + first * ratio**i)
    return out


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


def ring(c: Point, r: float, width: float, colour: str) -> str:
    """A ring as an even-odd fill, so there is no stroke to scale."""
    def circle(rad: float) -> str:
        x, y = c
        return (
            f"M{n(x - rad)} {n(y)}A{n(rad)} {n(rad)} 0 1 0 {n(x + rad)} {n(y)}"
            f"A{n(rad)} {n(rad)} 0 1 0 {n(x - rad)} {n(y)}Z"
        )

    return f'<path fill="{colour}" fill-rule="evenodd" d="{circle(r)}{circle(r - width)}"/>'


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

# Cells a loose ring sits in, and crossings a knot is caught on. Rings only
# where the opening is wider than a ring; knots only where it is narrower.
HERO_RINGS = [(0.5, 0.5), (0.5, 2.5), (2.5, 1.5)]
HERO_KNOTS = [(6, 5), (7, 8), (8, 6)]


def hero(theme: str) -> str:
    p = PALETTE[theme]
    w, h, pad, width, knot = 880.0, 290.0, 8.0, 2.4, 7.5
    theta = math.atan2(h / 2 - pad, w / 2 - pad)
    side = (w / 2 - pad) / math.cos(theta)
    net = Net(graded(side, 10, 0.8), theta, width, (pad, h / 2))
    body = [f'<path fill="{p["ink"]}" d="{net.path()}"/>']
    body += [ring(net.at(i, j), knot, width, p["muted"]) for i, j in HERO_RINGS]
    body += [dot(net.at(i, j), knot, p["accent"]) for i, j in HERO_KNOTS]
    title = "A net whose mesh tightens from left to right, with knots caught only in the fine part"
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


def figure(theme: str, arms: list[str], loss: dict[str, list[float]], worlds: int) -> str:
    p = PALETTE[theme]
    width, height = 880.0, 446.0
    top, base = 22.0, 352.0
    xs = [136.0, 346.0, 556.0]
    peak = max(max(v) for v in loss.values())

    def y(value: float) -> float:
        return base - (value / peak) * (base - top)

    body = [f'<g font-family="{FONT}" font-size="23">']
    for t in ticks(peak):
        body.append(
            f'<path d="M96 {n(y(t))}H{n(xs[-1] + 24)}" stroke="{p["muted"]}" '
            f'stroke-opacity="0.35" stroke-width="1.5"/>'
        )
        body.append(f'<text x="84" y="{n(y(t) + 8)}" text-anchor="end" fill="{p["muted"]}">{t:,}</text>')
    for x, noise in zip(xs, NOISES):
        label = noise.replace("_", " ")
        body.append(f'<text x="{n(x)}" y="388" text-anchor="middle" fill="{p["muted"]}">{label}</text>')

    labels = spread([y(loss[arm][-1]) + 8 for arm in arms], 27)
    for arm, label_y in zip(arms, labels):
        agent, strong = arm.startswith("agent_"), arm == STRONG_FLOOR
        colour = p["accent"] if strong else p["ink"] if agent else p["muted"]
        weight = 3.5 if (agent or strong) else 2.5
        pts = [(x, y(v)) for x, v in zip(xs, loss[arm])]
        line = "M" + "L".join(f"{n(px)} {n(py)}" for px, py in pts)
        body.append(f'<path d="{line}" fill="none" stroke="{colour}" stroke-width="{weight}"/>')
        body += [dot(pt, 6.5 if (agent or strong) else 5, colour) for pt in pts]
        bold = ' font-weight="600"' if (agent or strong) else ""
        fill = p["ink"] if (agent or strong) else p["muted"]
        body.append(f'<text x="{n(xs[-1] + 18)}" y="{n(label_y)}" fill="{fill}"{bold}>{arm}</text>')
    foot = f"mean expected loss per world in R$, {worlds} worlds per point; lower is better"
    body.append(f'<text x="0" y="436" fill="{p["muted"]}">{foot}</text>')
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
