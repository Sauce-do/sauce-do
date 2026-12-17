#!/usr/bin/env python3
"""Genera card.svg: tarjeta estilo terminal con tu foto de GitHub en ASCII.

Uso:  python scripts/make_card.py card.svg
La foto se descarga de tu perfil en cada ejecucion, asi que si la cambias,
la tarjeta se actualiza sola en la siguiente corrida de la Action.
"""
import io
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

# ----------------------------- CONFIG --------------------------------------
CONFIG = {
    "user": "sauce-do",
    "title": "sauce-do@github",
    "info": [
        ("OS", "Fedora Linux"),
        ("DE", "GNOME"),
        ("Role", "Computer Engineering student"),
        ("Focus", "Networking, Linux, Cybersecurity"),
    ],
    "sections": [
        ("About", [
            ("Building", "Networking, automation and security projects, Full-stack web design, Machine Learning"),
            ("Languages", "Spanish, English"),
        ]),
        ("Tech Stack", [
            ("Programming Languages", "Python, C++, Java, JavaScript, HTML, CSS"),
            ("Tools", "Docker, Git"),
            ("Systems", "Linux, Fedora"),
        ]),
        ("Contact", [
            ("LinkedIn", "SAUCEDO MUÑIZ JUAN MANUEL"),
        ]),
    ],
    "circle": False,   # recorta la foto en circulo
    "invert": None,    # None = automatico; True/False para forzarlo
    "contrast": 1.15,   # sube (1.3) si la foto se ve muy lavada, baja (0.8) si muy dura
    "brightness": 1.0, # sube (1.2) si se ve muy oscura, baja (0.8) si muy clara
    "equalize": 0.35,  # 0 = tonos originales, 1 = reparte todos los tonos (mas dramatico)
    "sharpen": 140,    # realce de bordes (0 = nada, 250 = muy fuerte)
}
OUT = sys.argv[1] if len(sys.argv) > 1 else "card.svg"
# ---------------------------------------------------------------------------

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
COLS, ROWS = 78, 44
AF = 8
ACW, ALH = AF * 0.6, AF * 1.1  # ancho/alto de celda del caracter

STATIC_RAMP = " .'`,:;-~+=!*?#%&@"
SYMBOLS = " .'`^\",:;-_~+=!|/\\<>()[]{}?*#%&$@"  # solo simbolos: se ve mas limpio que con letras
LEVELS = int(os.environ.get("ASCII_LEVELS", "16"))


def build_ramp(levels=LEVELS):
    """Ordena los caracteres por cuanta tinta tienen realmente y escoge `levels`."""
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
        "DejaVuSansMono.ttf",
    ):
        try:
            font = ImageFont.truetype(path, 28)
            break
        except OSError:
            font = None
    if font is None:
        return STATIC_RAMP
    ink = {}
    for ch in SYMBOLS:
        im = Image.new("L", (24, 40), 0)
        ImageDraw.Draw(im).text((2, 2), ch, font=font, fill=255)
        ink[ch] = sum(im.tobytes()) / (24 * 40 * 255)
    lo, hi = min(ink.values()), max(ink.values())
    chosen, used = [], set()
    for i in range(levels):
        target = lo + (hi - lo) * i / (levels - 1)
        best = min((c for c in ink if c not in used), key=lambda c: abs(ink[c] - target))
        used.add(best)
        chosen.append(best)
    return "".join(chosen)


RAMP = build_ramp()


def load_avatar():
    path = os.environ.get("AVATAR_FILE")  # solo para pruebas locales
    if path:
        return Image.open(path)
    url = (info or {}).get("avatar_url") or f"https://github.com/{USER}.png"
    url += ("&" if "?" in url else "?") + "s=400"
    return Image.open(io.BytesIO(http(url)))


def circle_mask(w, h):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).ellipse((0, 0, w - 1, h - 1), fill=255)
    return m


def to_ascii(img):
    img = img.convert("RGBA")
    bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
    bg.alpha_composite(img)
    side = min(bg.size)
    left, top = (bg.width - side) // 2, (bg.height - side) // 2
    g = bg.crop((left, top, left + side, top + side)).convert("L")

    S = 4  # supermuestreo: trabajamos a 4x la rejilla y luego promediamos
    g = g.resize((COLS * S, ROWS * S), Image.LANCZOS)
    mask = circle_mask(COLS * S, ROWS * S) if C["circle"] else Image.new("L", g.size, 255)

    base = ImageOps.autocontrast(g, cutoff=1)
    eq = ImageOps.equalize(base, mask=mask)          # reparte los tonos
    g = Image.blend(base, eq, C["equalize"])
    g = g.filter(ImageFilter.UnsharpMask(radius=S * 1.2, percent=C["sharpen"], threshold=0))  # bordes
    g = g.resize((COLS, ROWS), Image.BOX)            # promedio por celda
    m = mask.resize((COLS, ROWS), Image.BOX)
    px, mp = g.load(), m.load()

    inside = lambda x, y: mp[x, y] > 127
    invert = C["invert"]
    if invert is None:  # fondo claro -> invierte para que el fondo quede vacio
        ring = [px[x, y] for y in range(ROWS) for x in range(COLS) if inside(x, y) and (
            x in (0, COLS - 1) or y in (0, ROWS - 1) or not inside(max(x - 2, 0), y) or not inside(min(x + 2, COLS - 1), y)
            or not inside(x, max(y - 2, 0)) or not inside(x, min(y + 2, ROWS - 1)))]
        invert = bool(ring) and sum(ring) / len(ring) > 150

    n = len(RAMP)
    rows = []
    for y in range(ROWS):
        line = ""
        for x in range(COLS):
            if not inside(x, y):
                line += " "
                continue
            v = px[x, y] / 255
            v = max(0.0, min(1.0, (v - .5) * C["contrast"] + .5)) ** (1 / C["brightness"])
            if invert:
                v = 1 - v
            line += RAMP[min(n - 1, int(v * n))]
        rows.append(line)
    return rows


art = to_ascii(load_avatar())

# --------------------------------- SVG --------------------------------------
W, PAD = 960, 34
ART_W, ART_H = COLS * ACW, ROWS * ALH
TX, RX = PAD + ART_W + 34, W - PAD
TF = 12
TCW, LH = TF * 0.6, 16

KX = TX + 2 * TCW  # donde empieza el nombre de cada dato

def kv_lines(key, val):
    """Si el valor es muy largo para la linea, lo parte en varias (alineadas a la derecha)."""
    val = str(val)
    first = int((RX - KX - 4) / TCW) - (len(key) + 1)  # caracteres que caben junto a la clave
    full = int((RX - KX) / TCW)                        # caracteres en lineas de continuacion
    if len(val) <= first:
        return [("kv", key, val)]
    comma = "," in val
    items = [t.strip() for t in val.split(",")] if comma else val.split(" ")
    sep = ", " if comma else " "
    chunks, cur, limit = [], [], first
    for i, it in enumerate(items):
        extra = 1 if comma and i < len(items) - 1 else 0  # coma al final de la linea
        if cur and len(sep.join(cur + [it])) + extra > limit:
            chunks.append(sep.join(cur) + ("," if comma else ""))
            cur, limit = [it], full
        else:
            cur.append(it)
    chunks.append(sep.join(cur))
    return [("kv", key, chunks[0])] + [("cont", c) for c in chunks[1:]]


lines = [("title", C["title"]), ("blank",)]
for k, v in C["info"]:
    lines += kv_lines(k, v)
for name, items in C["sections"] + [("GitHub Stats", [(k, str(v)) for k, v in stats.items()])]:
    lines += [("blank",), ("sec", name)]
    for k, v in items:
        lines += kv_lines(k, v)
    
TEXT_H = len(lines) * LH
H = int(max(ART_H, TEXT_H) + 2 * PAD)
art_top = (H - ART_H) / 2
text_top = (H - TEXT_H) / 2 + TF

o = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
    f'viewBox="0 0 {W} {H}" font-family="{FONT}">',
    f'<title>{escape(C["title"])}</title>',
    f'<rect width="{W}" height="{H}" rx="14" fill="#0d1117"/>',
    f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="14" fill="none" stroke="#30363d"/>',
    f'<g font-size="{AF}" fill="#c9d1d9" xml:space="preserve" style="white-space:pre">',
]
for i, row in enumerate(art):
    o.append(f'<text x="{PAD}" y="{art_top + (i + 1) * ALH - 2:.1f}" textLength="{ART_W:.1f}" '
             f'lengthAdjust="spacing">{escape(row.replace(" ", chr(160)))}</text>')
o.append("</g>")

o.append(f'<g font-size="{TF}">')
for i, ln in enumerate(lines):
    y = text_top + i * LH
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
    elif kind == "cont":
        o.append(f'<text x="{RX}" y="{y:.1f}" fill="#a5d6ff" text-anchor="end">{escape(ln[1])}</text>')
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
