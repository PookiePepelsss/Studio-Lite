"""Builds the README charts (light and dark SVGs) into docs/images. Run: python docs/charts.py"""

import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")

MODES = {
    "light": {"surface": "#ffffff", "text": "#191919", "muted": "#666666", "grid": "#e6e6e6", "axis": "#bdbdbd", "before": "#257de0", "after": "#f47230"},
    "dark": {"surface": "#0d1117", "text": "#efefef", "muted": "#9c9c9c", "grid": "#262b33", "axis": "#4a4f57", "before": "#338ced", "after": "#e76624"},
}
FONT = "font-family=\"-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif\""


def bar(x, y, width, height, colour, radius=4):
    """A horizontal bar anchored at x, rounded only at its data end."""
    if width <= 0:
        return ""
    r = min(radius, width / 2, height / 2)
    return (
        f'<path d="M{x:.1f},{y:.1f} H{x + width - r:.1f} Q{x + width:.1f},{y:.1f} {x + width:.1f},{y + r:.1f} '
        f'V{y + height - r:.1f} Q{x + width:.1f},{y + height:.1f} {x + width - r:.1f},{y + height:.1f} H{x:.1f} Z" fill="{colour}"/>'
    )


def legend(m, x, y, labels):
    parts = []
    for label, key in labels:
        parts.append(f'<rect x="{x}" y="{y - 9}" width="12" height="12" rx="3" fill="{m[key]}"/>')
        parts.append(f'<text x="{x + 18}" y="{y + 1}" font-size="13" fill="{m["text"]}">{label}</text>')
        x += 18 + 8 * len(label) + 24
    return "".join(parts)


def svg(width, height, m, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" {FONT}>'
        f"<title>{title}</title>"
        f'<rect width="{width}" height="{height}" rx="10" fill="{m["surface"]}"/>{body}</svg>'
    )


def paired_bars(m, rows, unit, scale_max, ticks, label_width, width, title, subtitle, note=None):
    """Rows of (label, before, after, before_text, after_text); one shared axis."""
    left, right, top = label_width, 70, 92
    plot = width - left - right
    thick, gap, row_gap = 13, 2, 20
    row_h = thick * 2 + gap + row_gap
    height = top + row_h * len(rows) + 46 + (22 if note else 0)
    body = [
        f'<text x="24" y="34" font-size="18" font-weight="600" fill="{m["text"]}">{title}</text>',
        f'<text x="24" y="56" font-size="13" fill="{m["muted"]}">{subtitle}</text>',
        legend(m, 24, 80, [("Before: Roblox Studio MCP", "before"), ("After: Studio Lite", "after")]),
    ]
    axis_y = top + row_h * len(rows) - row_gap + 6
    for tick in ticks:
        x = left + plot * tick / scale_max
        body.append(f'<line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{axis_y}" stroke="{m["grid"]}" stroke-width="1"/>')
        body.append(f'<text x="{x:.1f}" y="{axis_y + 18}" font-size="12" text-anchor="middle" fill="{m["muted"]}">{f"{tick:,}{unit}" if tick else 0}</text>')
    body.append(f'<line x1="{left}" y1="{top - 6}" x2="{left}" y2="{axis_y}" stroke="{m["axis"]}" stroke-width="1"/>')
    for i, (label, before, after, before_text, after_text) in enumerate(rows):
        y = top + i * row_h
        body.append(f'<text x="{left - 12}" y="{y + thick + 5}" font-size="13" text-anchor="end" fill="{m["text"]}">{label}</text>')
        for offset, value, text, key in ((0, before, before_text, "before"), (thick + gap, after, after_text, "after")):
            w = plot * value / scale_max
            body.append(bar(left, y + offset, w, thick, m[key]))
            body.append(f'<text x="{left + w + 6:.1f}" y="{y + offset + thick - 2}" font-size="12" fill="{m["text"]}">{text}</text>')
    if note:
        body.append(f'<text x="24" y="{height - 16}" font-size="12" fill="{m["muted"]}">{note}</text>')
    return svg(width, height, m, "".join(body), title), height


# (job, tokens before, tokens after, calls before, calls after): docs/benchmark.py, 30 rounds added up, 2026-12-25
JOBS = [
    ("Look at models and the map", 698351, 54734, 420, 60),
    ("Find and read code", 398106, 171453, 2220, 150),
    ("Sort, name and size models", 218790, 131730, 150, 60),
    ("Play test with pictures", 153360, 14580, 240, 30),
    ("Edit scripts, swap images", 32190, 15226, 420, 120),
    ("Load the Studio Lite skill", 0, 22170, 0, 30),
]
SOURCE = "Same ten jobs done both ways, 30 rounds, with the same results. Studio Lite used the way its skill says."


def totals(before, after):
    first, second = sum(job[before] for job in JOBS), sum(job[after] for job in JOBS)
    return first, second, round(100 * (1 - second / first))


def tokens_chart(m):
    first, second, less = totals(1, 2)
    rows = [(job, before / 1000, after / 1000, f"{before:,}", f"{after:,}") for job, before, after, _, _ in JOBS]
    return paired_bars(m, rows, "k", 800, [0, 200, 400, 600, 800], 210, 760, f"{less}% fewer tokens", f"{first:,} tokens before, {second:,} after", SOURCE)


def calls_chart(m):
    first, second, less = totals(3, 4)
    rows = [(job, before, after, f"{before:,}", f"{after:,}") for job, _, _, before, after in JOBS]
    return paired_bars(m, rows, "", 2400, [0, 600, 1200, 1800, 2400], 210, 760, f"{less}% fewer calls", f"{first:,} calls before, {second:,} after", SOURCE)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, build in (("tokens-with-skill", tokens_chart), ("calls-with-skill", calls_chart)):
        for mode, palette in MODES.items():
            content, _ = build(palette)
            with open(os.path.join(OUT, f"{name}-{mode}.svg"), "w", encoding="utf-8") as handle:
                handle.write(content)
    print("charts written to", OUT)


if __name__ == "__main__":
    main()
