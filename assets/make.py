#!/usr/bin/env python3
"""Draws the profile README's section headings, repo cards and footer
as SVGs in the style of terminal.svg, and writes README.md around them.

terminal.svg is drawn by hand and left alone. Run from anywhere:

    python3 assets/make.py            # with the stars and releases in repos.json
    python3 assets/make.py --update   # asks GitHub for them first

.github/workflows/update.yml runs the second each week and commits what
changed. Each SVG carries its own subset of the JetBrains Mono in fonts/, so
GitHub, which loads no outside fonts into an <img>, shows the same letters
everywhere. Needs fontTools and brotli (Debian: python3-fonttools
python3-brotli; pip: fonttools brotli).
"""

import argparse
import base64
import datetime
import html
import io
import json
import logging
import os
from pathlib import Path
import urllib.error
import urllib.request

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# JetBrains Mono (Nerd Font Mono), cut to ASCII, ❯, · and ’; see fonts/OFL.txt.
FONTS = HERE / "fonts"
REGULAR = FONTS / "JetBrainsMono-Regular.ttf"
BOLD = FONTS / "JetBrainsMono-Bold.ttf"
# Each repo's stars and latest release, as GitHub last said.
REPOS = HERE / "repos.json"
USER = "HolyJoey"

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
# (repo, shown name, description, tags, extra). Stars and releases come from
# repos.json.
SECTIONS = [
    ("~/switch-homebrew", 1, [
        ("HeliumNX", None,
         "A light launcher that puts your games' own artwork first, in four styles. Homebrew "
         "with 4 cores or 39-bit without a forwarder, quick settings, the SD card on your PC over USB.",
         ["C++", "homebrew", "deko3d"], {}),
        ("buckshot-roulette-nx", None,
         "Buckshot Roulette running natively on the Switch, on a custom deko3d renderer. "
         "Online multiplayer with PC crossplay. Build it in your browser from your own copy.",
         ["GDScript", "homebrew", "deko3d"], {}),
        ("naughty-bear-nx", None,
         "Naughty Bear running natively on the Switch: a port of the Xbox 360 Gold Edition with a "
         "deko3d renderer and frame generation. Build it in your browser from your own copy.",
         ["C++", "homebrew", "deko3d"], {}),
    ]),
    ("~/desktop-tools", 2, [
        ("Lghub", None, "Logitech G HUB, reverse-engineered for Linux.",
         ["Python", "reverse engineering"], {}),
        ("attack-shark-x11", None, "Attack Shark X11 mouse config on Linux.",
         ["Python", "hardware"], {}),
        ("Debian-Hyprland", None,
         "My whole Hyprland setup for Debian 13. One script installs it all, unattended.",
         ["Shell", "dotfiles"], {}),
        ("yapfast", None, "Yapfast fork restyled to look like Discord's own app.",
         ["Rust", "fork"], {}),
    ]),
    ("~/bo2-requiem", 2, [
        ("Requiem-FOV-Patcher", None,
         "Up to 160 FOV for Zombies and Multiplayer on Switch and Android. "
         "Patches your own files in the browser.",
         ["HTML", "Switch", "Android"], {}),
        ("BO2-Requiem-Zombies-Declassified", "Zombies-Declassified",
         "Zombies Declassified 2.0.5 fixed for Switch and Android: crash fixes, "
         "loading screens, map art, faster loading.",
         ["Switch", "Android"], {}),
        ("BO2-TranZit-Revamped-2024-Mod-Source-Codes", "BO2-TranZit-Revamped",
         "Ultimateman's TranZit Revamped ported to Switch: lobby crash fix, precompiled "
         "scripts, new ammo counter. Plus a QOL version.",
         ["GSC", "port"], {"wide": True}),
    ]),
    ("~/gta-v-stand", 3, [
        ("HolyScript", None,
         "Host info, join alerts with language, bounty loops, session hopping, "
         "Bouncy Castle Simulator.", ["Lua"], {}),
        ("Holys-Overlay-V2", None,
         "A drawn overlay: session, host, players, modders, FPS and entity pools.",
         ["Lua"], {}),
        ("Holys-Overlay", None,
         "The original, with a per-player panel: rank, modder status, language, vehicle.",
         ["Lua"], {}),
        ("Holys-Player-Logger", None,
         "Every join to a txt file, with name, Rockstar ID and time.", ["Lua"], {}),
        ("Russian-Roulette", None,
         "Players type playrr in chat and pull the trigger. Lose and they crash.",
         ["Lua"], {}),
        ("Speed-1994", None,
         "The bomb arms at 50 MPH and goes off if you drop below it.", ["Lua"], {}),
        ("PlutoNuker5000", None,
         "Renames every .pluto script in your Stand folder to .lua.", ["Lua"], {}),
        ("Simple-Stand-Console", None,
         "A .bat that tails Stand's log live in a console window.", ["Batch"], {}),
        ("VanishedVehiclesVaporizer", None,
         "Deleted the invisible cars car gifting left behind.", ["Lua"],
         {"retired": True}),
    ]),
]

# The section's count says repos or scripts.
NOUNS = {"~/gta-v-stand": "script"}

# Every image has this transparent margin all round, and the README places
# them edge to edge, so cards and headings keep even 10 px gaps and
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
    font = TTFont(source, recalcTimestamp=False)  # the same bytes on every run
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


# The cursor's blink, as terminal.svg's; still for those who ask for less motion.
BLINK = ("@keyframes b{50%{opacity:0}}.cur{animation:b 1.1s steps(1) infinite}"
         "@media (prefers-reduced-motion:reduce){.cur{animation:none}}")


def heading(path, count, command="ls"):
    size, h = 13, 30
    svg = Svg(WIDTHS[1], 40, f"HolyJoey {path}: {command}" + (f", {count}" if count else ""))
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
    svg.text(x3 + 16, y + 20, command, 14, TEXT)
    # The header's cursor, blinking as it does.
    cursor = x3 + 16 + width(command, 14) + 8
    svg.raw(f'<rect class="cur" x="{cursor:g}" y="{y + 6:g}" width="8" height="17" fill="{TEXT}"/>')
    svg.style = BLINK
    rule_start = cursor + 8 + 14
    # The count, when the command prints one, at the rule's end.
    count_w = width(count, 12) + 14 if count else 0
    svg.raw(f'<rect x="{rule_start:g}" y="{y + h / 2:g}" width="{svg.w - count_w - rule_start:g}" '
            f'height="1" fill="{EDGE}"/>')
    if count:
        svg.text(svg.w, y + 20, count, 12, MUTED, anchor="end")
    return svg


CHIP_H = 20
CHIP_GAP = 6
CHIP_ROW = CHIP_H + 5


def when(day):
    """`4 Dec`, or `4 Dec 2025` before this year."""
    date = datetime.date.fromisoformat(day)
    shown = f"{date.day} {date:%b}"
    return shown if date.year == datetime.date.today().year else f"{shown} {date.year}"


def chips_of(tags, release, retired):
    """(text, filled, stroke, colour) of each chip: the latest release first,
    filled, then the tags, then retired."""
    chips = []
    if release:
        chips.append((f"{release['tag']} · {when(release['date'])}", True, DEEP, WHITE))
    chips += [(tag, False, EDGE, TAG) for tag in tags]
    if retired:
        chips.append(("retired", False, DEEP, "#ff6b6b"))
    return chips


def place_chips(chips, w):
    """Each chip's x and row, starting a row when the next doesn't fit."""
    placed, x, row = [], PAD, 0
    for chip in chips:
        tw = width(chip[0], TAG_SIZE) + 14
        if x > PAD and x + tw > w - PAD:
            x, row = PAD, row + 1
        placed.append((chip, x, row, tw))
        x += tw + CHIP_GAP
    return placed, row + 1


def card(name, shown, text, tags, extra, columns, release):
    w = WIDTHS[1 if extra.get("wide") else columns]
    title = shown or name
    lines = wrap(text, BODY_SIZE, w - 2 * PAD)
    placed, rows = place_chips(chips_of(tags, release, extra.get("retired")), w)
    return w, title, lines, placed, rows


def draw_card(w, h, title, lines, placed, rows, stars, retired, label):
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
    top = h - PAD - CHIP_H - (rows - 1) * CHIP_ROW
    for (text, filled, stroke, colour), x, row, tw in placed:
        ty = top + row * CHIP_ROW
        if filled:
            svg.raw(f'<rect x="{x:g}" y="{ty:g}" width="{tw:g}" height="20" rx="4" fill="{stroke}"/>')
        else:
            svg.raw(f'<rect x="{x + 0.5:g}" y="{ty + 0.5:g}" width="{tw:g}" height="19" rx="4" '
                    f'fill="none" stroke="{stroke}"/>')
        svg.text(x + 7, ty + 14, text, TAG_SIZE, colour, bold=filled)
    svg.raw("</g>")
    return svg


def footer():
    """What `cat discord.txt` prints under the ~/contact heading: the file's
    name, the Discord name, then the header's closing prompt."""
    svg = Svg(WIDTHS[1], 122, 'discord "holyjoey." Issues welcome on any repo.')
    frame(svg)
    svg.text(PAD, 34, "❯", TITLE_SIZE, RED, bold=True)
    svg.text(PAD + width("❯ ", TITLE_SIZE), 34, "discord.txt", TITLE_SIZE, WHITE, bold=True)
    svg.text(PAD, 62, '"holyjoey."', BODY_SIZE, WHITE, bold=True)
    svg.text(PAD + width('"holyjoey."', BODY_SIZE), 62, " · issues welcome on any repo", BODY_SIZE, BODY)
    seg = width("@joey", 13) + 22
    top = svg.h - PAD - 24
    svg.raw(arrow(PAD, top, seg, 24, EDGE, False))
    svg.text(PAD + 9, top + 17, "@joey", 13, TEXT, bold=True)
    svg.raw(f'<rect class="cur" x="{PAD + seg + 20:g}" y="{top + 3:g}" width="9" height="18" fill="{TEXT}"/>')
    svg.style = BLINK
    return svg


def write(path, svg):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg.render())


def api(path):
    """GitHub's answer to a GET, or None for a 404."""
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-readme"})
    if token := os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def update():
    """Asks GitHub for the stars and latest release of every repo shown."""
    listed = api(f"users/{USER}/repos?per_page=100&type=owner")
    shown = {repo[0] for _, _, repos_ in SECTIONS for repo in repos_}
    stars = {repo["name"]: repo["stargazers_count"] for repo in listed if repo["name"] in shown}
    missing = shown - stars.keys()
    if missing:
        raise SystemExit(f"GitHub didn't list {', '.join(sorted(missing))}; repos.json left as it was")
    found = {}
    for name in sorted(shown):
        entry = {"stars": stars[name]}
        # A repo without releases answers 404.
        if latest := api(f"repos/{USER}/{name}/releases/latest"):
            entry["release"] = {"tag": latest["tag_name"], "date": latest["published_at"][:10]}
        found[name] = entry
    REPOS.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--update", action="store_true", help="ask GitHub for the stars and releases first")
    args = parser.parse_args()
    if args.update:
        update()
    known = json.loads(REPOS.read_text())
    out = HERE
    readme = [
        '<div align="center">',
        '  <a href="https://github.com/HolyJoey/Debian-Hyprland" title="Get this setup: Debian-Hyprland">',
        '    <img src="assets/terminal.svg" alt="fastfetch on joey@thinkpad: Debian 13, Hyprland, kitty, zsh. '
        'Into modding and reverse engineering. Discord &quot;holyjoey.&quot;" width="746">',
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
            if repo[4].get("wide"):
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
            laid = [card(*repo, columns, known.get(repo[0], {}).get("release")) for repo in row]
            most = max(len(text) for _, _, text, _, _ in laid)
            chip_rows = max(rows for *_, rows in laid)
            h = 62 + (most - 1) * LINE + 18 + CHIP_H + (chip_rows - 1) * CHIP_ROW + PAD
            links = []
            for repo, (w, title, text, placed, rows) in zip(row, laid):
                name, _, about, tags, extra = repo
                stars = known.get(name, {}).get("stars", 0)
                release = known.get(name, {}).get("release")
                label = f"{title}: {about}" + (f" Latest release {release['tag']}." if release else "")
                write(out / "cards" / f"{name}.svg",
                      draw_card(w, h, title, text, placed, rows, stars, extra.get("retired"), label))
                share = README_WIDTHS[1 if extra.get("wide") else columns]
                links.append(f'<a href="{GH}{name}"><img src="assets/cards/{name}.svg" '
                             f'alt="{esc(label)}" width="{share}"></a>')
            lines.append("".join(links) + "<br>")
        lines[-1] = lines[-1].removesuffix("<br>")
        lines.append("</p>")
        readme += lines
    write(out / "sections" / "contact.svg", heading("~/contact", "", command="cat discord.txt"))
    write(out / "footer.svg", footer())
    readme += ["", "<p>", '<img src="assets/sections/contact.svg" alt="~/contact" width="100%"><br>',
               '<img src="assets/footer.svg" alt="Contact: Discord &quot;holyjoey.&quot; Issues welcome on any repo." width="100%">',
               "</p>", ""]
    (ROOT / "README.md").write_text("\n".join(readme))


if __name__ == "__main__":
    main()
