#!/usr/bin/env python3
import io
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

from PIL import Image, ImageOps

# ----------------------------- CONFIG --------------------------------------
CONFIG = {
    "user": "sauce-do",
    "title": "sauce-do@github",
    "info": [
        ("OS", "Fedora Linux"),
        ("WM", "Niri"),
        ("Role", "Computer Engineering student"),
        ("Focus", "Networking, Linux, Cybersecurity"),
        ("Languages", "Python, C++, Java, JavaScript, HTML, CSS"),
    ],
    "contact": [
        ("LinkedIn", "Juan Manuel Saucedo Muñiz"),
    ],
    "circle": True,   # pone la foto en circulo
    "invert": None,   # None = automatico, True/False para forzarlo
}
OUT = sys.argv[1] if len(sys.argv) > 1 else "card.svg"
# ---------------------------------------------------------------------------

RAMP = " .:-=+*#%@"  # de oscuro a claro
FONT = "'DejaVu Sans Mono','Courier New',ui-monospace,Menlo,Consolas,monospace"
C = CONFIG
USER = C["user"]


def http(url, accept=None, data=None):
    req = urllib.request.Request(url, data=data)
    tok = os.environ.get("GITHUB_TOKEN")
    if tok and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {tok}")
    if accept:
        req.add_header("Accept", accept)
    req.add_header("User-Agent", "profile-card")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def api(url, data=None):
    return json.loads(http(url, "application/vnd.github+json", data))


# ------------------------------ datos en vivo -------------------------------
info = None
stats = {"Repos": "-", "Stars": "-", "Contributions": "-", "Followers": "-"}
try:
    info = api(f"https://api.github.com/users/{USER}")
    repos = api(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner")
    repos = [r for r in repos if not r["fork"] and r["name"].lower() != USER.lower()]
    stats["Repos"] = len(repos)
    stats["Stars"] = sum(r["stargazers_count"] for r in repos)
    stats["Followers"] = info["followers"]
except Exception as e:
    print("aviso: no se pudieron leer los datos del perfil:", e)

if os.environ.get("GITHUB_TOKEN"):
    try:
        q = {
            "query": "query($u:String!){user(login:$u){contributionsCollection"
                     "{contributionCalendar{totalContributions}}}}",
            "variables": {"u": USER},
        }
        res = api("https://api.github.com/graphql", json.dumps(q).encode())
        stats["Contributions"] = res["data"]["user"]["contributionsCollection"][
            "contributionCalendar"]["totalContributions"]
    except Exception as e:
        print("aviso: no se pudieron leer las contribuciones:", e)

# ------------------------------ avatar -> ASCII -----------------------------
COLS, ROWS = 44, 24


def load_avatar():
    path = os.environ.get("AVATAR_FILE")  # local
    if path:
        return Image.open(path)
    url = (info or {}).get("avatar_url") or f"https://github.com/{USER}.png"
    url += ("&" if "?" in url else "?") + "s=256"
    return Image.open(io.BytesIO(http(url)))


def to_ascii(img):
    img = img.convert("RGBA")
    bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
    bg.alpha_composite(img)
    side = min(bg.size)  # cuadrado centrado
    left, top = (bg.width - side) // 2, (bg.height - side) // 2
    g = bg.crop((left, top, left + side, top + side)).convert("L")
    g = ImageOps.autocontrast(g, cutoff=2).resize((COLS, ROWS), Image.LANCZOS)
    px = g.load()

    def inside(x, y):
        dx, dy = (x + .5) / COLS - .5, (y + .5) / ROWS - .5
        return (dx * dx + dy * dy) <= .25 if C["circle"] else True

    invert = C["invert"]
    if invert is None:  # si el borde es claro, invierte para que el fondo quede vacio
        ring = [px[x, y] for y in range(ROWS) for x in range(COLS)
                if inside(x, y) and (x in (0, COLS - 1) or y in (0, ROWS - 1)
                                     or not inside(x - 2 if x > COLS // 2 else x + 2, y))]
        invert = bool(ring) and sum(ring) / len(ring) > 150

    rows = []
    for y in range(ROWS):
        line = ""
        for x in range(COLS):
            if not inside(x, y):
                line += " "
                continue
            v = px[x, y]
            if invert:
                v = 255 - v
            line += RAMP[min(len(RAMP) - 1, v * len(RAMP) // 256)]
        rows.append(line)
    return rows


art = to_ascii(load_avatar())

# --------------------------------- SVG --------------------------------------
W, PAD = 900, 34
AF = 10
ACW, ALH = AF * 0.6, 11
ART_W, ART_H = COLS * ACW, ROWS * ALH
H = int(ART_H + 2 * PAD)
TX, RX = PAD + ART_W + 38, W - PAD
TF = 13
TCW, LH = TF * 0.6, 17

lines = [("title", C["title"]), ("blank",)]
lines += [("kv", k, v) for k, v in C["info"]]
lines += [("blank",), ("sec", "Contact")]
lines += [("kv", k, v) for k, v in C["contact"]]
lines += [("blank",), ("sec", "GitHub Stats")]
lines += [("kv", k, str(v)) for k, v in stats.items()]

top = PAD + (ART_H - len(lines) * LH) / 2 + TF
o = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
    f'viewBox="0 0 {W} {H}" font-family="{FONT}">',
    f'<title>{escape(C["title"])}</title>',
    f'<rect width="{W}" height="{H}" rx="14" fill="#0d1117"/>',
    f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="14" fill="none" stroke="#30363d"/>',
    f'<g font-size="{AF}" fill="#c9d1d9" xml:space="preserve" style="white-space:pre">',
]
for i, row in enumerate(art):
    o.append(f'<text x="{PAD}" y="{PAD + (i + 1) * ALH - 2}" textLength="{ART_W:.1f}" '
             f'lengthAdjust="spacing">{escape(row.replace(" ", chr(160)))}</text>')
o.append("</g>")

o.append(f'<g font-size="{TF}">')
for i, ln in enumerate(lines):
    y = top + i * LH
    kind = ln[0]
    if kind == "title":
        o.append(f'<text x="{TX}" y="{y:.1f}" fill="#e6edf3" font-weight="bold">{escape(ln[1])}</text>')
        x1 = TX + len(ln[1]) * TCW + 10
        o.append(f'<line x1="{x1:.1f}" y1="{y-4:.1f}" x2="{RX}" y2="{y-4:.1f}" stroke="#6e7681"/>')
    elif kind == "sec":
        label = f"- {ln[1]} -"
        o.append(f'<text x="{TX}" y="{y:.1f}" fill="#e6edf3">{escape(label)}</text>')
        x1 = TX + len(label) * TCW + 6
        o.append(f'<line x1="{x1:.1f}" y1="{y-4:.1f}" x2="{RX}" y2="{y-4:.1f}" stroke="#6e7681"/>')
    elif kind == "kv":
        key, val = f"{ln[1]}:", ln[2]
        kx = TX + 2 * TCW
        o.append(f'<text x="{TX}" y="{y:.1f}" fill="#ffa657">.</text>')
        o.append(f'<text x="{kx:.1f}" y="{y:.1f}" fill="#ffa657">{escape(key)}</text>')
        o.append(f'<text x="{RX}" y="{y:.1f}" fill="#a5d6ff" text-anchor="end">{escape(val)}</text>')
        a, b = kx + len(key) * TCW + 8, RX - len(val) * TCW - 8
        if b > a:
            o.append(f'<line x1="{a:.1f}" y1="{y-3:.1f}" x2="{b:.1f}" y2="{y-3:.1f}" '
                     f'stroke="#6e7681" stroke-width="1.4" stroke-linecap="round" '
                     f'stroke-dasharray="0.1 5"/>')
o.append("</g></svg>")

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(o))
print("OK", OUT)
