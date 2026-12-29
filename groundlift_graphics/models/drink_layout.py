"""One raster renderer for exported graphics and the public Sudhaus display.

Coordinates are derived from the supplied 1922 x 1080 reference PNG.
The original red background, vertical DRINKS lettering and rule stay intact.
"""
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (1922, 1080)
SPLIT = 737
BACKGROUND = (218, 65, 34, 255)
ROOT = Path(__file__).resolve().parents[1] / "static" / "src"
ORIGINAL = ROOT / "img/templates/sudhaus_main/Sudhaus Main_Getränkekarte.png"
FONT = ROOT / "sudhaus/fonts/Roboto-Regular.ttf"
VERSION = "1"


def _product(name, details="", *aliases, gap=False):
    return {"kind": "product", "product_id": False, "label": name, "details": details,
            "aliases": list(aliases), "gap": gap}


def _section(name, details=""):
    return {"kind": "section", "label": name, "details": details, "gap": False}


def concert_config():
    """Reference names and serving information only. No legacy prices."""
    p, s = _product, _section
    return {
        "version": 1,
        "footer": "1 KOFFEINHALTIG      2 MIT FARBSTOFFEN",
        "columns": [
            [
                {"name": "BIER", "rows": [
                    p("FLÖTZINGER HELL", "0,5 l (5,3%)", "Flötzinger Helles"),
                    p("TEGERNSEER HELL", "0,33 l (4,8%)", "Tegernseer Helles"),
                    p("TEGERNSEER PILS", "0,33 l (4,9%)"),
                    p("DESPERADOS", "0,33 l (5,9%)"),
                    p("CORONA", "0,355 l (4,5%)"),
                    p("FLÖTZINGER WEISSBIER", "0,5 l (4,9%)", "Flötzinger Weißbier"),
                    p("LAMMSBRÄU alkoholfrei", "0,33 l"),
                    p("WEISSBIER alkoholfrei", "0,5 l", "Weißbier alkoholfrei"),
                    p("HACKER-PSCHORR RADLER", "0,5 l (2,6%)"),
                ]},
                {"name": "ALKOHOLFREI", "rows": [
                    p("MINERALWASSER", "still/spritzig 0,33 l"),
                    p("APFELSCHORLE", "0,33 l"),
                    p("PROVIANT LIMONADE", "(vers. Sorten) 0,33 l"),
                    p("FRITZ COLA", "0,33 l ¹,²", "fritz-kola", "Fritz Kola"),
                    p("FRITZ COLA ZERO", "0,33 l ¹,²", "fritz-kola zero", "Fritz Kola Zero"),
                    p("PALI COLA MIX / SPEZI", "0,33 l ¹,²", "Pali Cola Mix", "Pali Spezi"),
                    p("RED BULL", "0,25 l ¹,²"),
                ]},
                {"name": "WEIN", "rows": [
                    s("ROTWEIN", "0,2 l"),
                    p("ZOLLA", "PRIMITIVO (14,0%)", "Zolla Primitivo"),
                    p("MONTES", "CABERNET CARMENÈRE (14,5%)", "Montes Cabernet Carmenère"),
                    s("WEISSWEIN", "0,2 l"),
                    p("PFANDTURM", "GRAUBURGUNDER (13%)", "Pfandturm Grauburgunder"),
                    p("PUNKTLANDUNG", "CHARDONNAY (13%)", "Punktlandung Chardonnay"),
                    p("ROSÉWEIN", "0,2 l", "Rosé", gap=True),
                ]},
            ],
            [
                {"name": "WEINSCHORLE & SCHAUMWEIN", "rows": [
                    p("WEISSWEINSCHORLE", "", "Weißweinschorle"),
                    p("PROSECCO", "GLAS (10,5%)", "Prosecco Glas"),
                    p("CREMANT", "GLAS (11,0%)", "Crémant Glas", "Cremant Glas", "Crémant"),
                ]},
                {"name": "SPRITZ, CAMPARI & CO", "rows": [
                    p("APERITIVO ARANCIA SPRITZ", "² alkoholfrei", "Aperitivo Arancia Spritz alkoholfrei"),
                    p("APEROL SPRITZ", "²"), p("ITALICUS SPRITZ", "²"), p("SARTI SPRITZ", "²"),
                    p("CAMPARI SPRITZ", "²"), p("CAMPARI ORANGE", "²"), p("CAMPARI SODA", "²"),
                    p("WILDBERRY LILLET", "²", "Lillet Wild Berry", "Lillet Wildberry"),
                    p("LILLET SPRITZ", "²"), p("HUGO", "²"),
                ]},
                {"name": "LONGDRINKS & COCKTAILS", "rows": [
                    p("GIN TONIC"), p("WODKA TONIC", "", "Vodka Tonic"),
                    p("JACKY COLA", "", "Jack Daniels Cola"), p("CUBA LIBRE"),
                    p("VODKA O", "", "Wodka O"), p("MUNICH MULE"), p("MOSCOW MULE"),
                    p("ITALICUS LEMON"), p("NEGRONI BIANCO"), p("WODKA BULL", "", "Vodka Bull"),
                    p("CAIPIRINHA"), p("MOJITO"),
                ]},
            ],
        ],
    }


def rows(config):
    for column in config["columns"]:
        for category in column:
            yield from category["rows"]


def normalize_config(value):
    """JSON schema at the trust boundary; do not retain price or arbitrary fields."""
    if not isinstance(value, dict) or not isinstance(value.get("columns"), list) or len(value["columns"]) != 2:
        raise ValueError("Die Getränkekarte benötigt zwei Spalten.")
    def string(value, limit):
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError("Ein Text der Getränkekarte ist ungültig oder zu lang.")
        return " ".join(value.split())
    footer = value.get("footer", "")
    string(footer, 180)  # validate type and length, preserve reference spacing
    footer = footer.replace("\r", " ").replace("\n", " ").replace("\t", " ").strip()
    result = {"version": 1, "footer": footer, "columns": []}
    for column in value["columns"]:
        if not isinstance(column, list) or len(column) > 10:
            raise ValueError("Maximal zehn Kategorien pro Spalte.")
        clean = []
        count = 0
        for group in column:
            if not isinstance(group, dict) or not isinstance(group.get("rows"), list):
                raise ValueError("Ungültige Kategorie.")
            name = string(group.get("name", ""), 90)
            if not name:
                raise ValueError("Bitte jeder Kategorie einen Namen geben.")
            r = []
            for row in group["rows"]:
                if not isinstance(row, dict):
                    raise ValueError("Ungültiger Getränkeeintrag.")
                kind = row.get("kind")
                if kind not in ("product", "section"):
                    raise ValueError("Ungültiger Zeilentyp.")
                product_id = row.get("product_id", False)
                if product_id is not False and (type(product_id) is not int or product_id <= 0):
                    raise ValueError("Ungültiges Produkt.")
                label = string(row.get("label", ""), 140)
                if kind == "section" and not label:
                    raise ValueError("Bitte die Zwischenüberschrift benennen.")
                r.append({"kind": kind, "product_id": product_id if kind == "product" else False,
                          "label": label, "details": string(row.get("details", ""), 120),
                          "gap": bool(row.get("gap", False))})
                count += 1
            clean.append({"name": name, "rows": r})
        if count > 40:
            raise ValueError("Maximal 40 Zeilen pro Spalte, bitte auf beide Spalten verteilen.")
        result["columns"].append(clean)
    return result


@lru_cache(maxsize=256)
def _font(size):
    return ImageFont.truetype(str(FONT), max(1, round(size)))


def _commands(groups, col):
    # All y coordinates use baseline anchors. The original columns have slightly
    # different starting baselines and section gaps.
    y = (86, 92)[col]
    step = 31.7
    group_gap = (65.5, 60.5)[col]
    commands = []
    for group in groups:
        if not group["rows"]:
            continue
        commands.append(("heading", y, group["name"], "", ""))
        y += (46, 44)[col]
        for i, row in enumerate(group["rows"]):
            if row.get("gap") or (row["kind"] == "section" and i):
                y += 12
            commands.append(("row", y, row["label"], row.get("details", ""), row.get("price", "")))
            y += step
        y += group_gap - step
    return commands


def _fit_text(draw, text, size, width):
    font = _font(size)
    while draw.textlength(text, font=font) > width and font.size > 9:
        font = _font(font.size - 1)
    if draw.textlength(text, font=font) > width:
        while text and draw.textlength(text + "…", font=font) > width:
            text = text[:-1]
        text += "…"
    return text, font


@lru_cache(maxsize=32)
def _render(serialized):
    card = json.loads(serialized)
    with Image.open(ORIGINAL) as original:
        image = original.convert("RGBA")
    draw = ImageDraw.Draw(image)
    # From x=850 onwards there are only text elements in the reference.
    draw.rectangle((850, 0, SIZE[0]-1, SIZE[1]-1), fill=BACKGROUND)
    for col, groups in enumerate(card["columns"]):
        commands = _commands(groups, col)
        if not commands:
            continue
        header_x, row_x, price_x, header_right = ((866, 887, 1330, 1355), (1390, 1411, 1854, 1878))[col]
        start_y, end_y = commands[0][1], commands[-1][1]
        max_y = 1014 if col == 0 else 1044
        scale = min(1., (max_y - start_y) / max(1., end_y - start_y))
        for kind, y, label, details, price in commands:
            y = start_y + (y - start_y) * scale
            if kind == "heading":
                label, font = _fit_text(draw, label, 36 * scale, header_right - header_x)
                draw.text((header_x, y), label, font=font, anchor="ls", fill="white")
                continue
            price, pf = _fit_text(draw, price, 19 * scale, 94)
            price_width = draw.textlength(price, font=pf)
            width = (price_x - price_width - 10 if price else header_right) - row_x
            # Keep name, serving information and the right-aligned price on a
            # single baseline, even if a product has an unusually long name.
            f, df = _font(22 * scale), _font(18 * scale)
            while (draw.textlength(label, font=f) + (draw.textlength(details, font=df) + 7 if details else 0) > width
                   and f.size > 12):
                f = _font(f.size - 1)
                df = _font(max(10, f.size * 18 / 22))
            # Avoid reducing the smaller serving-information text when the
            # original name and detail sizes fit together.
            detail_width = draw.textlength(details, font=df) if details else 0
            name_width = draw.textlength(label, font=f)
            if details and name_width + detail_width + 6 > width:
                details, df = _fit_text(draw, details, df.size, max(30, width * .62))
            remaining = width - (draw.textlength(details, font=df) + 6 if details else 0)
            label, f = _fit_text(draw, label, f.size, max(15, remaining))
            draw.text((row_x, y), label, font=f, anchor="ls", fill="white")
            if details:
                draw.text((row_x + draw.textlength(label, font=f) + 6, y), details, font=df, anchor="ls", fill="white")
            if price:
                draw.text((price_x, y), price, font=pf, anchor="rs", fill="white")
    if card.get("footer"):
        footer, font = _fit_text(draw, card["footer"], 12, 447)
        draw.text((887, 1045), footer, font=font, anchor="ls", fill="white")
    if not any(group["rows"] for column in card["columns"] for group in column):
        draw.text((866, 86), "GETRÄNKEKARTE", font=_font(35), anchor="ls", fill="white")
        draw.text((887, 132), "Getränke an der Bar", font=_font(22), anchor="ls", fill="white")
    buf = BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_card(card):
    return _render(json.dumps(card, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
