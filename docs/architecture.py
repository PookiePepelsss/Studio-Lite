"""Builds the README's architecture diagram (light and dark SVGs) into docs/images. Run: python docs/architecture.py"""

import os

from charts import MODES, OUT, svg

WIDTH, HEIGHT = 760, 668
FILL = {"light": {"box": "#f6f7f8", "own": "#fef1ea"}, "dark": {"box": "#161b22", "own": "#2a1a12"}}
JOBS = [
    ("Read code", "reader.py", "features.py"),
    ("Edit, undo", "history.py", "quality.py"),
    ("Play tests", "play.py", "itemtest.py"),
    ("Models", "models.py", "pieces.py"),
    ("Pictures", "extras.py", "jobs.py"),
]
STORED = ["copy of the scripts", "undo copies", "long answers", "saved helpers", "lines already shown"]


def diagram(m, fill):
    body = []

    def text(x, y, words, size=13, colour="text", weight=400, anchor="middle"):
        body.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{m[colour]}">{words}</text>')

    def box(x, y, width, height, title, *lines, own=False):
        body.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="8" fill="{fill["own" if own else "box"]}" stroke="{m["after" if own else "axis"]}"/>')
        line = y + (height - 17 * len(lines)) / 2 + 5
        text(x + width / 2, line, title, weight=600)
        for number, words in enumerate(lines, start=1):
            text(x + width / 2, line + 17 * number, words, 12, "muted")

    def arrow(x1, y1, x2, y2, both=False):
        start = ' marker-start="url(#tip)"' if both else ""
        body.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{m["muted"]}" stroke-width="1.5" marker-end="url(#tip)"{start}/>')

    body.append(f'<defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 Z" fill="{m["muted"]}"/></marker></defs>')
    text(24, 34, "How Studio Lite works", 18, weight=600, anchor="start")
    text(24, 56, "The agent sends one call. Studio Lite makes the many small ones and sends back a short answer.", 13, "muted", anchor="start")

    box(24, 80, 476, 48, "AI agent", "Claude Code or another MCP client")
    arrow(200, 130, 200, 178)
    text(190, 158, "one call for a whole job", 12, "muted", anchor="end")
    arrow(324, 178, 324, 130)
    text(334, 158, "short answer", 12, "muted", anchor="start")

    body.append(f'<rect x="24" y="180" width="476" height="268" rx="10" fill="none" stroke="{m["after"]}" stroke-width="2"/>')
    text(38, 202, "Studio Lite", 14, "after", 600, "start")
    box(38, 214, 448, 46, "server.py", "the short tool list; runs several steps in one call", own=True)
    arrow(262, 262, 262, 284, both=True)
    for number, (title, *files) in enumerate(JOBS):
        box(38 + number * 91, 286, 84, 72, title, *files, own=True)
    arrow(262, 360, 262, 382, both=True)
    box(38, 384, 448, 50, "core.py", "adds Luau helpers (prelude.luau), cuts answers short", own=True)

    box(560, 214, 176, 144, "~/.studio-lite", *STORED)
    arrow(502, 286, 558, 286, both=True)
    text(530, 277, "keeps", 12, "muted")
    box(560, 384, 176, 50, "luau-lsp", "Luau type checker")
    arrow(502, 409, 558, 409, both=True)
    text(530, 400, "checks", 12, "muted")

    arrow(200, 450, 200, 498)
    text(190, 478, "every small call it needs", 12, "muted", anchor="end")
    arrow(324, 498, 324, 450)
    text(334, 478, "full results", 12, "muted", anchor="start")
    box(24, 500, 476, 48, "StudioMCP.exe", "Roblox's own Studio MCP")
    arrow(262, 550, 262, 582, both=True)
    text(274, 571, "Luau, mouse and keys, pictures", 12, "muted", anchor="start")
    box(24, 584, 476, 60, "Roblox Studio", "your place: Edit, or the server and client while playing")
    return svg(WIDTH, HEIGHT, m, "".join(body), "How Studio Lite works")


def main():
    os.makedirs(OUT, exist_ok=True)
    for mode, palette in MODES.items():
        with open(os.path.join(OUT, f"architecture-{mode}.svg"), "w", encoding="utf-8") as handle:
            handle.write(diagram(palette, FILL[mode]))
    print("diagram written to", OUT)


if __name__ == "__main__":
    main()
