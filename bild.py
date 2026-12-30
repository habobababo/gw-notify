"""Zeichnet Routen, Statistik und Herstellung als Bilder mit den GW-Icons.

Die Icons liegen als icons/<Model-ID>.png im Projektordner. Pillow kommt mit
matplotlib. Fehlt es, liefern die Funktionen None und script.py zeigt die
Formeln stattdessen als Text.
"""

import io
import os

try:
  import matplotlib
  from PIL import Image, ImageDraw, ImageFont
except ImportError:
  Image = None

ICON_ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
BREITE = 1080  # Discord zeigt es etwa halb so groß, daher die große Schrift
ICON = (45, 56)

HINTERGRUND, ZEILE = "#2b2d31", "#313338"
TEXT, GRAU = "#f2f3f5", "#a5a9b1"
GRUEN, ROT, GELB = "#3fc877", "#f0565a", "#f0b232"

# Kurze Namen unter den Icons; was hier fehlt, steht mit vollem Namen da
KURZ = {
    "Bone": "Knochen",
    "Bolt of Linen": "Leinen",
    "Bolt of Damask": "Damast",
    "Pile of Glittering Dust": "Staub",
    "Feather": "Federn",
    "Plant Fiber": "Fasern",
    "Tanned Hide Square": "Gerbfell",
    "Wood Plank": "Holz",
    "Iron Ingot": "Eisen",
    "Granite Slab": "Granit",
    "Lump of Charcoal": "Kohle",
    "Glob of Ectoplasm": "Ekto",
    "Tempered Glass Vial": "Glas",
    "Leather Square": "Leder",
    "Elonian Leather Square": "Elona-Leder",
    "Vial of Ink": "Tinte",
    "Steel Ingot": "Stahl",
    "Deldrimor Steel Ingot": "Deldrimor",
}

_cache = {}


def kurz(name):
  return KURZ.get(name, name)


def quelle_kurz(quelle):
  """"Salvage aus Steel Ingot" -> "aus Stahl", Händler -> ""."""
  if quelle == "Händler":
    return ""
  if quelle.startswith("Salvage aus "):
    return "aus " + kurz(quelle[len("Salvage aus "):])
  return "selbst"


def _schrift(groesse, fett=False):
  key = (groesse, fett)
  if key not in _cache:
    datei = "DejaVuSans-Bold.ttf" if fett else "DejaVuSans.ttf"
    _cache[key] = ImageFont.truetype(
        os.path.join(matplotlib.get_data_path(), "fonts", "ttf", datei),
        groesse)
  return _cache[key]


def _icon(model_id):
  if model_id not in _cache:
    try:
      with Image.open(os.path.join(ICON_ORDNER, f"{model_id}.png")) as bild:
        _cache[model_id] = bild.convert("RGBA").resize(ICON, Image.LANCZOS)
    except OSError:
      _cache[model_id] = None
  return _cache[model_id]


def _formel(bild, d, x, y, posten, gebuehr, ziel=None):
  """Zeichnet "5 [Icon] + 5 [Icon] + 50g → 1 [Icon]" ab (x, y).

  posten/ziel: (menge als Text, name, model_id, quelle).
  """
  def material(x, menge, name, model_id, quelle):
    b_menge = d.textlength(menge, _schrift(28, True))
    b_name = d.textlength(kurz(name), _schrift(20))
    b_quelle = d.textlength(quelle, _schrift(18))
    oben = b_menge + 6 + ICON[0]
    breite = max(oben, b_name, b_quelle)
    mitte = x + breite / 2
    d.text((mitte - oben / 2, y + 28), menge, TEXT, _schrift(28, True), "lm")
    icon = _icon(model_id)
    if icon:
      bild.paste(icon, (round(mitte - oben / 2 + b_menge + 6), y), icon)
    d.text((mitte, y + 70), kurz(name), GRAU, _schrift(20), "mm")
    if quelle:
      d.text((mitte, y + 92), quelle, GELB, _schrift(18), "mm")
    return x + breite

  def zeichen(x, text, farbe=GRAU, groesse=28):
    d.text((x + 10, y + 28), text, farbe, _schrift(groesse), "lm")
    return x + 20 + d.textlength(text, _schrift(groesse))

  for i, p in enumerate(posten):
    if i:
      x = zeichen(x, "+")
    x = material(x, *p)
  if gebuehr:
    x = zeichen(x, "+")
    x = zeichen(x - 10, gebuehr, GELB, 26) - 10
  if ziel:
    x = zeichen(x, "→", TEXT, 32)
    x = material(x, *ziel)
  return x


def _png(bild):
  puffer = io.BytesIO()
  bild.save(puffer, "PNG", optimize=True)
  return puffer.getvalue()


def _leinwand(hoehe):
  bild = Image.new("RGB", (BREITE, hoehe), HINTERGRUND)
  return bild, ImageDraw.Draw(bild)


def _zeilen(bild, d, zeilen, y, x_formel):
  """zeilen: Dicts mit links, links2, rechts, rechts2, gut, formel."""
  for z in zeilen:
    farbe = GRUEN if z["gut"] else ROT
    d.rounded_rectangle((8, y, BREITE - 8, y + 116), 10, ZEILE)
    d.rounded_rectangle((8, y, 15, y + 116), 3, farbe)
    d.text((30, y + 42), z["links"], z.get("links_farbe") or farbe,
           _schrift(z["links_groesse"], True), "lm")
    d.text((30, y + 82), z["links2"], GRAU, _schrift(22), "lm")
    _formel(bild, d, x_formel, y + 8, *z["formel"])
    d.text((BREITE - 24, y + 42), z["rechts"], z.get("rechts_farbe") or TEXT,
           _schrift(28, True), "rm")
    d.text((BREITE - 24, y + 82), z["rechts2"], GRAU, _schrift(22), "rm")
    y += 124
  return y


def routen(zeilen, preise):
  """Routen-Tabelle, darunter die Händlerpreise.

  preise: [(name, model_id, einheit, ek, vk)], EK und VK als Text.
  """
  if Image is None:
    return None
  spalten, hoch = 3, 74
  reihen = -(-len(preise) // spalten)
  bild, d = _leinwand(8 + 124 * len(zeilen) + 50 + hoch * reihen + 6)
  y = _zeilen(bild, d, zeilen, 8, 205)

  d.text((16, y + 24), "Händlerpreise", TEXT, _schrift(24, True), "lm")
  x = 16 + d.textlength("Händlerpreise  ", _schrift(24, True))
  d.text((x, y + 24), "EK", GELB, _schrift(22), "lm")
  d.text((x + 38, y + 24), "/ VK", GRUEN, _schrift(22), "lm")
  y += 50
  breite = (BREITE - 16) // spalten
  for i, (name, model_id, einheit, ek, vk) in enumerate(preise):
    x0, y0 = 16 + i % spalten * breite, y + i // spalten * hoch
    icon = _icon(model_id)
    if icon:
      bild.paste(icon, (x0, y0 + 4), icon)
    pro = f" ×{einheit}" if einheit > 1 else ""
    d.text((x0 + 58, y0 + 18), kurz(name) + pro, GRAU, _schrift(20), "lm")
    d.text((x0 + 58, y0 + 46), ek, GELB, _schrift(24, True), "lm")
    x1 = x0 + 58 + d.textlength(ek + " ", _schrift(24, True))
    d.text((x1, y0 + 46), "/ " + vk, GRUEN, _schrift(24, True), "lm")
  return _png(bild)


def herstellung(zeilen):
  if Image is None:
    return None
  bild, d = _leinwand(8 + 124 * len(zeilen))
  _zeilen(bild, d, zeilen, 8, 228)
  return _png(bild)


def _kurve(d, werte, x, y, breite, hoehe):
  """Verlauf als Linie mit Fläche, dazu Hoch und Tief."""
  tief, hoch = min(werte), max(werte)
  spanne = (hoch - tief) or 1
  punkte = [(x + i * breite / max(len(werte) - 1, 1),
             y + hoehe - (w - tief) / spanne * hoehe)
            for i, w in enumerate(werte)]
  if len(punkte) < 2:
    return
  d.polygon([(x, y + hoehe), *punkte, (x + breite, y + hoehe)], "#3a3f4b")
  d.line(punkte, "#8ea1f5", 3, "curve")
  px, py = punkte[-1]
  d.ellipse((px - 6, py - 6, px + 6, py + 6), TEXT)


def _saeulen(d, werte, x, y, breite, hoehe):
  """Säulen um eine Nulllinie: Gewinn grün, Verlust rot."""
  tief, hoch = min(0, *werte), max(0, *werte)
  spanne = (hoch - tief) or 1
  null = y + hoch / spanne * hoehe
  schritt = breite / len(werte)
  for i, w in enumerate(werte):
    oben, unten = sorted((null, null - w / spanne * hoehe))
    links = x + i * schritt
    d.rectangle((links, oben, max(links, links + schritt - 2), unten),
                GRUEN if w > 0 else ROT)
  d.line((x, null, x + breite, null), GRAU, 1)


def statistik(materialien, routen):
  """Eine Karte je Material (Preis, Verlauf, beste Zeit) und je Route."""
  if Image is None:
    return None
  hoch, kopf = 116, 44
  bild, d = _leinwand(2 * kopf + (hoch + 8) * (len(materialien) + len(routen))
                      + 8)
  x_kurve, b_kurve, rechts = 440, 330, BREITE - 24

  def ueberschrift(y, links, mitte, rechts_text):
    d.text((16, y + 24), links, TEXT, _schrift(24, True), "lm")
    d.text((x_kurve, y + 24), mitte, GRAU, _schrift(22), "lm")
    d.text((rechts, y + 24), rechts_text, GRAU, _schrift(22), "rm")

  def karte(y, farbe):
    d.rounded_rectangle((8, y, BREITE - 8, y + hoch), 10, ZEILE)
    d.rounded_rectangle((8, y, 15, y + hoch), 3, farbe)

  ueberschrift(0, "Preise", "letzte 90 Tage", "beste Zeit")
  y = kopf
  for m in materialien:
    farbe = {1: GRUEN, -1: ROT}.get(m["lage"], GRAU)
    karte(y, farbe)
    icon = _icon(m["model_id"])
    if icon:
      bild.paste(icon, (30, y + 14), icon)
    d.text((52, y + 92), m["art"], GELB if m["art"] == "EK" else GRUEN,
           _schrift(20, True), "mm")
    d.text((92, y + 24), m["name"], GRAU, _schrift(22), "lm")
    d.text((92, y + 58), m["preis"], TEXT, _schrift(32, True), "lm")
    d.text((92, y + 94), m["vergleich"], farbe, _schrift(20), "lm")
    _kurve(d, m["werte"], x_kurve, y + 14, b_kurve, hoch - 28)
    d.text((x_kurve + b_kurve + 14, y + 22), m["hoch"], GRAU, _schrift(18),
           "lm")
    d.text((x_kurve + b_kurve + 14, y + hoch - 22), m["tief"], GRAU,
           _schrift(18), "lm")
    d.text((rechts, y + 42), m["zeit"], TEXT, _schrift(24, True), "rm")
    d.text((rechts, y + 78), m["zeit2"], GRAU, _schrift(20), "rm")
    y += hoch + 8

  ueberschrift(y, "Gewinn pro Stack", "letzte 90 Tage", "letzte 30 Tage")
  y += kopf
  for z in routen:
    karte(y, GRUEN if z["gut"] else ROT)
    _formel(bild, d, 30, y + 12, [z["ein"]], "", z["aus"])
    _saeulen(d, z["werte"], x_kurve, y + 12, b_kurve, hoch - 24)
    d.text((rechts, y + 42), z["schnitt"], GRUEN if z["gut"] else ROT,
           _schrift(24, True), "rm")
    d.text((rechts, y + 78), z["anteil"], GRAU, _schrift(20), "rm")
    y += hoch + 8
  return _png(bild)
