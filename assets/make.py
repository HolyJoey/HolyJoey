#!/usr/bin/env python3
"""Draws the profile README's section headings, repo cards, buttons and footer
as SVGs in the style of terminal.svg, and writes README.md around them.

terminal.svg is drawn by hand and left alone. Run from anywhere:

    python3 assets/make.py

Each SVG carries its own subset of JetBrains Mono (Nerd Font Mono), so GitHub,
which loads no outside fonts into an <img>, shows the same letters everywhere.
Needs fontTools and brotli (Debian: python3-fonttools python3-brotli).
"""

import base64
import html
import io
import logging
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONTS = Path.home() / ".local/share/fonts/JetBrainsMonoNerd"
REGULAR = FONTS / "JetBrainsMonoNerdFontMono-Regular.ttf"
BOLD = FONTS / "JetBrainsMonoNerdFontMono-Bold.ttf"

# terminal.svg's colours.
BG = "#131313"
RED = "#de0000"
DEEP = "#820000"
EDGE = "#2a2a2a"
WHITE = "#ffffff"
TEXT = "#ebebeb"
BODY = "#b5b5b5"
MUTED = "#8a8a8a"
TAG = "#9a9a9a"

GH = "https://github.com/HolyJoey/"

# fontTools warns about each Nerd Font table it drops; those don't matter here.
logging.getLogger("fontTools.subset").setLevel(logging.ERROR)
ADVANCE = 0.6  # JetBrains Mono: every glyph is 600/1000 em wide.

# Each section: its folder, its column count, and its repos as
# (repo, shown name, description, tags, stars, extra).
SECTIONS = [
    ("~/switch-ports", 1, [
        ("buckshot-roulette-nx", None,
         "Buckshot Roulette running natively on the Switch, on a custom deko3d renderer. "
         "Online multiplayer with PC crossplay.",
         ["GDScript", "homebrew", "deko3d"], 1, {}),
    ]),
    ("~/desktop-tools", 2, [
        ("Lghub", None, "Logitech G HUB, reverse-engineered for Linux.",
         ["Python", "reverse engineering"], 1, {}),
        ("attack-shark-x11", None, "Attack Shark X11 mouse config on Linux.",
         ["Python", "hardware"], 0, {}),
        ("Debian-Hyprland", None,
         "My whole Hyprland setup for Debian 13. One script installs it all, unattended.",
         ["Shell", "dotfiles"], 0, {}),
        ("yapfast", None, "Yapfast fork restyled to look like Discord's own app.",
         ["Rust", "fork"], 0, {}),
    ]),
    ("~/bo2-requiem", 2, [
        ("Requiem-FOV-Patcher", None,
         "Up to 160 FOV for Zombies and Multiplayer on Switch and Android. "
         "Patches your own files in the browser.",
         ["HTML", "Switch", "Android"], 3, {}),
        ("BO2-Requiem-Zombies-Declassified", "Zombies-Declassified",
         "Zombies Declassified 2.0.5 fixed for Switch and Android: crash fixes, "
         "loading screens, map art, faster loading.",
         ["Switch", "Android"], 2, {}),
        ("BO2-TranZit-Revamped-2024-Mod-Source-Codes", "BO2-TranZit-Revamped",
         "Ultimateman's TranZit Revamped ported to Switch: lobby crash fix, precompiled "
         "scripts, new ammo counter. Plus a QOL version.",
         ["GSC", "port"], 2, {"wide": True}),
    ]),
    ("~/gta-v-stand", 3, [
        ("HolyScript", None,
         "Host info, join alerts with language, bounty loops, session hopping, "
         "Bouncy Castle Simulator.", ["Lua"], 1, {}),
        ("Holys-Overlay-V2", None,
         "A drawn overlay: session, host, players, modders, FPS and entity pools.",
         ["Lua"], 1, {}),
        ("Holys-Overlay", None,
         "The original, with a per-player panel: rank, modder status, language, vehicle.",
         ["Lua"], 1, {}),
        ("Holys-Player-Logger", None,
         "Every join to a txt file, with name, Rockstar ID and time.", ["Lua"], 0, {}),
        ("Russian-Roulette", None,
         "Players type playrr in chat and pull the trigger. Lose and they crash.",
         ["Lua"], 0, {}),
        ("Speed-1994", None,
         "The bomb arms at 50 MPH and goes off if you drop below it.", ["Lua"], 0, {}),
        ("PlutoNuker5000", None,
         "Renames every .pluto script in your Stand folder to .lua.", ["Lua"], 0, {}),
        ("Simple-Stand-Console", None,
         "A .bat that tails Stand's log live in a console window.", ["Batch"], 2, {}),
        ("VanishedVehiclesVaporizer", None,
         "Deleted the invisible cars car gifting left behind.", ["Lua"], 0,
         {"retired": True}),
    ]),
]

# The section's count says repos or scripts.
NOUNS = {"~/gta-v-stand": "script"}

# Every image has this transparent margin all round, and the README places
# them edge to edge, so cards, headings and buttons keep even 10 px gaps and
# line up on both sides.
MARGIN = 5


# Card widths in SVG units, margins included: the README shows them at 100%,
# 50% and a third of its ~870 px column, so a unit is about a pixel.
FULL = 870
WIDTHS = {1: FULL - 2 * MARGIN, 2: FULL / 2 - 2 * MARGIN, 3: FULL / 3 - 2 * MARGIN}
README_WIDTHS = {1: "100%", 2: "50%", 3: "33.33%"}

PAD = 18
TITLE_SIZE = 14.5
BODY_SIZE = 12.5
LINE = 20
TAG_SIZE = 11

STAR = ("M6.5 1.2l1.55 3.2 3.5.5-2.53 2.47.6 3.48L6.5 9.2 3.38 10.85l.6-3.48L1.45 4.9l3.5-.5Z")


def width(text, size):
    return len(text) * size * ADVANCE


def wrap(text, size, room):
    per_line = max(1, int(room // (size * ADVANCE)))
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if len(trial) <= per_line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def esc(text):
    return html.escape(text, quote=True)


def font_face(chars, bold):
    """An @font-face of just these characters, as a base64 WOFF2."""
    source = BOLD if bold else REGULAR
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = []
    options.name_IDs = []
    options.notdef_outline = True
    options.hinting = False
    font = TTFont(source)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text="".join(sorted(set(chars))) or " ")
    subsetter.subset(font)
    out = io.BytesIO()
    font.flavor = "woff2"
    font.save(out)
    data = base64.b64encode(out.getvalue()).decode()
    weight = 700 if bold else 400
    return (f"@font-face{{font-family:HJM;font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")


class Svg:
    def __init__(self, w, h, label):
        self.w, self.h, self.label = w, h, label
        self.parts = []
        self.regular = set()
        self.bold = set()
        self.style = ""

    def text(self, x, y, content, size, fill, bold=False, anchor="start", opacity=None):
        (self.bold if bold else self.regular).update(content)
        extra = f' text-anchor="{anchor}"' if anchor != "start" else ""
        extra += ' font-weight="700"' if bold else ""
        extra += f' opacity="{opacity}"' if opacity is not None else ""
        self.parts.append(
            f'<text x="{x:g}" y="{y:g}" font-size="{size:g}" fill="{fill}"{extra}>{esc(content)}</text>')

    def raw(self, part):
        self.parts.append(part)

    def render(self):
        faces = []
        if self.regular:
            faces.append(font_face(self.regular, False))
        if self.bold:
            faces.append(font_face(self.bold, True))
        style = "".join(faces) + "text{font-family:HJM,'JetBrainsMono Nerd Font Mono',ui-monospace,monospace;white-space:pre}" + self.style
        w, h = self.w + 2 * MARGIN, self.h + 2 * MARGIN
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" '
                f'width="{w:g}" height="{h:g}" role="img" aria-label="{esc(self.label)}">\n'
                f"<style>{style}</style>\n<g transform=\"translate({MARGIN} {MARGIN})\">\n"
                + "\n".join(self.parts) + "\n</g>\n</svg>\n")


def frame(svg, stroke=DEEP):
    svg.raw(f'<rect x="1" y="1" width="{svg.w - 2:g}" height="{svg.h - 2:g}" rx="12" '
            f'fill="{BG}" stroke="{stroke}" stroke-width="2"/>')


def arrow(x, y, w, h, fill, notch):
    """A powerline segment: a block with a point on its right, and a notch on
    its left when it follows another."""
    tip = h / 2
    points = [(x, y), (x + w, y), (x + w + tip * 0.8, y + h / 2), (x + w, y + h), (x, y + h)]
    if notch:
        points.append((x + tip * 0.8, y + h / 2))
    return f'<polygon points="{" ".join(f"{a:g},{b:g}" for a, b in points)}" fill="{fill}"/>'


def heading(path, count):
    size, h = 13, 30
    svg = Svg(WIDTHS[1], 40, f"HolyJoey {path}: ls, {count}")
    y = 5
    first = width("HolyJoey", size) + 24
    svg.raw(arrow(0, y, first, h, RED, False))
    svg.text(12, y + 20, "HolyJoey", size, WHITE, bold=True)
    second = width(path, size) + 30
    x2 = first
    svg.raw(arrow(x2, y, second, h, DEEP, True))
    svg.text(x2 + 20, y + 20, path, size, WHITE, bold=True)
    x3 = x2 + second + 26
    svg.text(x3, y + 20, "❯", 14, RED, bold=True)
    svg.text(x3 + 16, y + 20, "ls", 14, TEXT)
    rule_start = x3 + 16 + width("ls", 14) + 14
    count_w = width(count, 12)
    svg.raw(f'<rect x="{rule_start:g}" y="{y + h / 2:g}" width="{svg.w - count_w - 14 - rule_start:g}" '
            f'height="1" fill="{EDGE}"/>')
    svg.text(svg.w, y + 20, count, 12, MUTED, anchor="end")
    return svg


def card(name, shown, text, tags, stars, extra, columns):
    w = WIDTHS[1 if extra.get("wide") else columns]
    title = shown or name
    lines = wrap(text, BODY_SIZE, w - 2 * PAD)
    return w, title, lines


def draw_card(w, h, title, lines, tags, stars, retired, label):
    svg = Svg(w, h, label)
    frame(svg)
    group_open = '<g opacity="0.6">' if retired else "<g>"
    svg.raw(group_open)
    svg.text(PAD, 34, "❯", TITLE_SIZE, RED, bold=True)
    svg.text(PAD + width("❯ ", TITLE_SIZE), 34, title, TITLE_SIZE, WHITE, bold=True)
    if stars:
        count = str(stars)
        cx = w - PAD - width(count, 12)
        svg.raw(f'<path d="{STAR}" transform="translate({cx - 17:g} 23)" fill="none" '
                f'stroke="{MUTED}" stroke-width="1.3" stroke-linejoin="round"/>')
        svg.text(w - PAD, 34, count, 12, MUTED, anchor="end")
    for i, line in enumerate(lines):
        svg.text(PAD, 62 + i * LINE, line, BODY_SIZE, BODY)
    x, ty = PAD, h - PAD - 20
    chips = [(tag, EDGE, TAG) for tag in tags] + ([("retired", DEEP, "#ff6b6b")] if retired else [])
    for tag, stroke, colour in chips:
        tw = width(tag, TAG_SIZE) + 14
        svg.raw(f'<rect x="{x + 0.5:g}" y="{ty + 0.5:g}" width="{tw:g}" height="19" rx="4" '
                f'fill="none" stroke="{stroke}"/>')
        svg.text(x + 7, ty + 14, tag, TAG_SIZE, colour)
        x += tw + 6
    svg.raw("</g>")
    return svg


def button(label, primary):
    size = 12
    w = width(label, size) + (44 if primary else 28)
    svg = Svg(w, 34, label)
    if primary:
        svg.raw(f'<rect x="0" y="0" width="{w:g}" height="34" rx="6" fill="{RED}"/>')
        # An arrow out of a box, as for a link that leaves GitHub.
        svg.raw(f'<g transform="translate(14 10)" fill="none" stroke="{WHITE}" stroke-width="1.6" '
                f'stroke-linecap="round" stroke-linejoin="round"><path d="M8 1h5v5"/><path d="M6 8 13 1"/>'
                f'<path d="M13 8.5V12a1 1 0 0 1-1 1H2a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1h3.5"/></g>')
        svg.text(36, 22, label, size, WHITE, bold=True)
    else:
        svg.raw(f'<rect x="0.5" y="0.5" width="{w - 1:g}" height="33" rx="6" fill="{BG}" stroke="{DEEP}"/>')
        svg.text(14, 22, label, size, TEXT)
    return svg


def footer():
    svg = Svg(WIDTHS[1], 112, "echo $CONTACT: discord holyjoey. Issues welcome on any repo.")
    frame(svg)
    svg.text(PAD, 32, "❯", 13, RED, bold=True)
    svg.text(PAD + 16, 32, "echo $CONTACT", 13, TEXT)
    svg.text(PAD, 56, "discord ", 13, BODY)
    svg.text(PAD + width("discord ", 13), 56, "holyjoey.", 13, WHITE, bold=True)
    svg.text(PAD + width("discord holyjoey.", 13), 56, " · issues welcome on any repo", 13, BODY)
    seg = width("@joey", 13) + 22
    svg.raw(arrow(PAD, 70, seg, 24, EDGE, False))
    svg.text(PAD + 9, 87, "@joey", 13, TEXT, bold=True)
    svg.raw(f'<rect class="cur" x="{PAD + seg + 20:g}" y="73" width="9" height="18" fill="{TEXT}"/>')
    svg.style = ("@keyframes b{50%{opacity:0}}.cur{animation:b 1.1s steps(1) infinite}"
                 "@media (prefers-reduced-motion:reduce){.cur{animation:none}}")
    return svg


def write(path, svg):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg.render())


def main():
    out = HERE
    readme = [
        '<div align="center">',
        '  <a href="https://github.com/HolyJoey/Debian-Hyprland" title="Get this setup: Debian-Hyprland">',
        '    <img src="assets/terminal.svg" alt="fastfetch on joey@thinkpad: Debian 13, Hyprland, kitty, zsh. '
        'Into modding and reverse engineering. Discord holyjoey." width="746">',
        "  </a>",
        "</div>",
        "",
        "<br>",
    ]
    for path, columns, repos in SECTIONS:
        slug = path.strip("~/")
        noun = NOUNS.get(path, "repo")
        count = f"{len(repos)} {noun}{'s' if len(repos) != 1 else ''}"
        write(out / "sections" / f"{slug}.svg", heading(path, count))
        # Rows of cards: a wide card takes a row of its own. Every card in a
        # row is as tall as the tallest, so the row lines up.
        rows, row = [], []
        for repo in repos:
            if repo[5].get("wide"):
                if row:
                    rows.append(row)
                    row = []
                rows.append([repo])
            else:
                row.append(repo)
                if len(row) == columns:
                    rows.append(row)
                    row = []
        if row:
            rows.append(row)
        # One paragraph a section, its images edge to edge (no whitespace
        # between them, which would widen the gaps), a <br> after each row.
        lines = ["", "<p>", f'<img src="assets/sections/{slug}.svg" alt="{path}" width="100%"><br>']
        for row in rows:
            laid = [card(*repo, columns) for repo in row]
            most = max(len(text) for _, _, text in laid)
            h = 62 + (most - 1) * LINE + 18 + 20 + PAD
            links = []
            for repo, (w, title, text) in zip(row, laid):
                name, _, about, tags, stars, extra = repo
                label = f"{title}: {about}"
                write(out / "cards" / f"{name}.svg",
                      draw_card(w, h, title, text, tags, stars, extra.get("retired"), label))
                share = README_WIDTHS[1 if extra.get("wide") else columns]
                links.append(f'<a href="{GH}{name}"><img src="assets/cards/{name}.svg" '
                             f'alt="{esc(label)}" width="{share}"></a>')
            lines.append("".join(links) + "<br>")
        if path == "~/switch-ports":
            write(out / "buttons" / "build-in-browser.svg", button("build it in your browser", True))
            write(out / "buttons" / "crossplay.svg", button("online · PC crossplay", False))
            lines.append(
                '<a href="https://holyjoey.github.io/buckshot-roulette-nx/"><img src="assets/buttons/build-in-browser.svg" '
                'alt="Build it in your browser" height="44"></a>'
                f'<a href="{GH}buckshot-roulette-nx"><img src="assets/buttons/crossplay.svg" '
                'alt="Online multiplayer with PC crossplay" height="44"></a>')
        lines[-1] = lines[-1].removesuffix("<br>")
        lines.append("</p>")
        readme += lines
    write(out / "footer.svg", footer())
    readme += ["", "<p>", '<img src="assets/footer.svg" alt="Contact: Discord holyjoey. Issues welcome on any repo." width="100%">', "</p>", ""]
    (ROOT / "README.md").write_text("\n".join(readme))


if __name__ == "__main__":
    main()
