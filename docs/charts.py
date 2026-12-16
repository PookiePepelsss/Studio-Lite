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
        body.append(f'<text x="{x:.1f}" y="{axis_y + 18}" font-size="12" text-anchor="middle" fill="{m["muted"]}">{tick:,}{unit}</text>')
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


def tokens_chart(m):
    rows = [
        ("Screenshots (477)", 790, 215, "~790k", "~215k"),
        ("Luau code sent (2,728 runs)", 670, 535, "~670k", "~535k"),
        ("Play tests (~100)", 300, 100, "~300k", "~100k"),
        ("Script reads and console", 250, 130, "~250k", "~130k"),
        ("Model imports and meshes", 200, 75, "~200k", "~75k"),
        ("Code searches", 80, 30, "~80k", "~30k"),
        ("Other Studio results", 110, 110, "~110k", "~110k"),
    ]
    return paired_bars(
        m, rows, "k", 800, [0, 200, 400, 600, 800], 210, 760,
        "Tokens in one long Studio session",
        "About 2.4 million tokens before, about 1.2 million after: roughly half saved",
        "Measured on a real 4,500-call session; after values are estimates per item (ranges shown at their midpoint).",
    )


def calls_chart(m):
    rows = [
        ("Model import (zip to block)", 15, 1, "~15 steps", "1 call"),
        ("Play test", 6.5, 1, "5-8 calls", "1 call"),
        ("Undo a bad edit", 3, 1, "rewrite by hand", "1 call"),
    ]
    return paired_bars(
        m, rows, "", 16, [0, 4, 8, 12, 16], 210, 760,
        "Calls per job",
        "Each call is a round trip the AI waits on, so fewer calls means a faster session",
        "Play test: about 8 s in one call. Model import: about 15 s in one call. Undo before: an estimate.",
    )


def unit_chart(m):
    width = 760
    panels = [
        ("Tool descriptions loaded per session", "characters", 106000, 7300, "106,000", "7,300", [0, 25000, 50000, 75000, 100000]),
        ("One screenshot", "tokens", 1650, 450, "~1,650", "~450", [0, 500, 1000, 1500]),
    ]
    body = [
        f'<text x="24" y="34" font-size="18" font-weight="600" fill="{m["text"]}">Cost per item</text>',
        f'<text x="24" y="56" font-size="13" fill="{m["muted"]}">Each panel has its own scale</text>',
        legend(m, 24, 80, [("Before: Roblox Studio MCP", "before"), ("After: Studio Lite", "after")]),
    ]
    left, right = 24, 90
    plot = width - left - right
    thick, gap = 16, 2
    y = 112
    for title, unit, before, after, before_text, after_text, ticks in panels:
        scale_max = max(ticks[-1], before) * 1.08
        body.append(f'<text x="{left}" y="{y}" font-size="14" font-weight="600" fill="{m["text"]}">{title}</text>')
        top = y + 14
        axis_y = top + thick * 2 + gap + 8
        for tick in ticks:
            x = left + plot * tick / scale_max
            body.append(f'<line x1="{x:.1f}" y1="{top - 4}" x2="{x:.1f}" y2="{axis_y}" stroke="{m["grid"]}" stroke-width="1"/>')
            body.append(f'<text x="{x:.1f}" y="{axis_y + 16}" font-size="12" text-anchor="middle" fill="{m["muted"]}">{tick:,}</text>')
        body.append(f'<text x="{width - 20}" y="{axis_y + 16}" font-size="12" text-anchor="end" fill="{m["muted"]}">{unit}</text>')
        for offset, value, text, key in ((0, before, before_text, "before"), (thick + gap, after, after_text, "after")):
            w = plot * value / scale_max
            body.append(bar(left, top + offset, w, thick, m[key]))
            body.append(f'<text x="{left + w + 6:.1f}" y="{top + offset + thick - 3}" font-size="12" fill="{m["text"]}">{text}</text>')
        y = axis_y + 50
    height = y - 14
    return svg(width, height, m, "".join(body), "Cost per item"), height


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, build in (("tokens", tokens_chart), ("calls", calls_chart), ("per-item", unit_chart)):
        for mode, palette in MODES.items():
            content, _ = build(palette)
            with open(os.path.join(OUT, f"{name}-{mode}.svg"), "w", encoding="utf-8") as handle:
                handle.write(content)
    print("charts written to", OUT)


if __name__ == "__main__":
    main()
