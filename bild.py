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
# Discord zeigt Bilder in Embeds höchstens 400 x 300 Punkte groß. Gezeichnet
# wird doppelt so fein. Höhere Bilder würden als Ganzes verkleinert, deshalb
# kommen höchstens ZEILEN_JE_BILD Zeilen in ein Bild.
BREITE, MAX_HOEHE = 800, 600
ZEILEN_JE_BILD = 4
HOCH, ABSTAND = 142, 6  # eine Zeile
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
  fett, klein = _schrift(28, True), _schrift(21)

  def material(x, menge, name, model_id, quelle):
    text = f"{kurz(name)} {quelle}".strip()
    b_menge = d.textlength(menge, fett)
    oben = b_menge + 6 + ICON[0]
    breite = max(oben, d.textlength(text, klein))
    links = x + (breite - oben) / 2
    d.text((links, y + 28), menge, TEXT, fett, "lm")
    icon = _icon(model_id)
    if icon:
      bild.paste(icon, (round(links + b_menge + 6), y), icon)
    d.text((x + breite / 2, y + 70), text, GELB if quelle else GRAU, klein,
           "mm")
    return x + breite

  def zeichen(x, text, farbe=GRAU, groesse=28):
    d.text((x + 9, y + 28), text, farbe, _schrift(groesse), "lm")
    return x + 18 + d.textlength(text, _schrift(groesse))

  for i, p in enumerate(posten):
    if i:
      x = zeichen(x, "+")
    x = material(x, *p)
  if gebuehr:
    x = zeichen(x, "+")
    x = zeichen(x - 9, gebuehr, GELB, 26) - 9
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


def _karte(d, y, farbe):
  d.rounded_rectangle((0, y, BREITE - 1, y + HOCH), 10, ZEILE)
  d.rounded_rectangle((0, y, 7, y + HOCH), 3, farbe)


def _seiten(zeilen, zeichne):
  """Verteilt Zeilen auf Bilder; zeichne(bild, d, y, zeile) malt eine."""
  bilder = []
  for i in range(0, len(zeilen), ZEILEN_JE_BILD):
    teil = zeilen[i:i + ZEILEN_JE_BILD]
    bild, d = _leinwand((HOCH + ABSTAND) * len(teil))
    for n, zeile in enumerate(teil):
      zeichne(bild, d, n * (HOCH + ABSTAND), zeile)
    bilder.append(_png(bild))
  return bilder


def formeln(zeilen):
  """Karten für Routen und Herstellung: Kopfzeile, darunter die Formel.

  zeilen: Dicts mit gut, links, links2, rechts, rechts2, formel und
  optional links_farbe, rechts_farbe. Liefert eine Liste von PNGs.
  """
  if Image is None:
    return []

  def zeichne(bild, d, y, z):
    farbe = GRUEN if z["gut"] else ROT
    gross, klein = _schrift(32, True), _schrift(23)
    _karte(d, y, farbe)
    d.text((24, y + 28), z["links"], z.get("links_farbe", farbe), gross, "lm")
    x = 24 + d.textlength(z["links"], gross) + 16
    d.text((x, y + 29), z["links2"], GRAU, klein, "lm")
    rechts = _schrift(28, True)
    d.text((BREITE - 18, y + 28), z["rechts"], z.get("rechts_farbe", TEXT),
           rechts, "rm")
    x = BREITE - 18 - d.textlength(z["rechts"], rechts) - 16
    d.text((x, y + 29), z["rechts2"], GRAU, klein, "rm")
    _formel(bild, d, 24, y + 54, *z["formel"])

  return _seiten(zeilen, zeichne)


def preise(liste):
  """Raster der Händlerpreise: [(name, model_id, einheit, ek, vk)]."""
  if Image is None:
    return []
  spalten = 3
  reihen = -(-len(liste) // spalten)
  hoch = min(92, MAX_HOEHE // reihen)
  bild, d = _leinwand(hoch * reihen)
  breite = BREITE // spalten
  for i, (name, model_id, einheit, ek, vk) in enumerate(liste):
    x, y = i % spalten * breite, i // spalten * hoch
    d.rounded_rectangle((x, y, x + breite - 7, y + hoch - 7), 8, ZEILE)
    icon = _icon(model_id)
    if icon:
      bild.paste(icon, (x + 6, y + (hoch - 7 - ICON[1]) // 2), icon)
    pro = f" ×{einheit}" if einheit > 1 else ""
    d.text((x + 58, y + 24), kurz(name) + pro, GRAU, _schrift(22), "lm")
    schrift = _schrift(24, True)
    d.text((x + 58, y + 58), ek, GELB, schrift, "lm")
    d.text((x + 58 + d.textlength(ek + " ", schrift), y + 58), vk, GRUEN,
           schrift, "lm")
  return [_png(bild)]


def _kurve(d, werte, x, y, breite, hoehe):
  """Verlauf als Linie mit Fläche."""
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


def verlauf(materialien):
  """Eine Karte je Material: Preis, Kurve und beste Zeit."""
  if Image is None:
    return []

  def zeichne(bild, d, y, m):
    farbe = {1: GRUEN, -1: ROT}.get(m["lage"], GRAU)
    _karte(d, y, farbe)
    icon = _icon(m["model_id"])
    if icon:
      bild.paste(icon, (20, y + 14), icon)
    d.text((42, y + 92), m["art"], GELB if m["art"] == "EK" else GRUEN,
           _schrift(23, True), "mm")
    d.text((84, y + 26), m["name"], GRAU, _schrift(24), "lm")
    d.text((84, y + 66), m["preis"], TEXT, _schrift(38, True), "lm")
    d.text((84, y + 114), m["vergleich"], farbe, _schrift(23), "lm")
    x, b = 360, 320
    _kurve(d, m["werte"], x, y + 14, b, 72)
    d.text((x + b + 14, y + 24), m["hoch"], GRAU, _schrift(21), "lm")
    d.text((x + b + 14, y + 78), m["tief"], GRAU, _schrift(21), "lm")
    d.text((BREITE - 18, y + 114), m["zeit"], TEXT, _schrift(23, True), "rm")

  return _seiten(materialien, zeichne)


def gewinn(routen):
  """Eine Karte je Salvage-Route: Formel und Gewinn der letzten Tage."""
  if Image is None:
    return []

  def zeichne(bild, d, y, z):
    farbe = GRUEN if z["gut"] else ROT
    _karte(d, y, farbe)
    _formel(bild, d, 24, y + 26, [z["ein"]], "", z["aus"])
    _saeulen(d, z["werte"], 290, y + 14, 270, HOCH - 28)
    d.text((BREITE - 18, y + 50), z["schnitt"], farbe, _schrift(26, True),
           "rm")
    d.text((BREITE - 18, y + 92), z["anteil"], GRAU, _schrift(23), "rm")

  return _seiten(routen, zeichne)


ANGEBOTE_JE_BILD = 8


def angebote(zeilen):
  """Waffen-Angebote: Nummer, Icon, Preis, Item, Spieler, Uhrzeit.

  zeilen: Dicts mit nr, datei (Icon oder None), preis, item, spieler, zeit.
  """
  if Image is None:
    return []
  hoch, bilder = 74, []
  for i in range(0, len(zeilen), ANGEBOTE_JE_BILD):
    teil = zeilen[i:i + ANGEBOTE_JE_BILD]
    bild, d = _leinwand(hoch * len(teil))
    for n, z in enumerate(teil):
      y = n * hoch
      d.rounded_rectangle((0, y, BREITE - 1, y + hoch - 5), 8, ZEILE)
      d.text((26, y + 35), str(z["nr"]), GRAU, _schrift(22), "mm")
      if z["datei"]:
        try:
          with Image.open(z["datei"]) as icon:
            icon = icon.convert("RGBA").resize((64, 64), Image.LANCZOS)
          bild.paste(icon, (52, y + 3), icon)
        except OSError:
          pass
      d.text((226, y + 35), z["preis"], GELB, _schrift(30, True), "rm")
      item, schrift = z["item"], _schrift(26, True)
      while d.textlength(item, schrift) > BREITE - 246 - 14:
        item = item.rstrip("…")[:-1].rstrip() + "…"
      d.text((246, y + 21), item, TEXT, schrift, "lm")
      d.text((246, y + 51), z["spieler"], GRAU, _schrift(22), "lm")
      d.text((BREITE - 14, y + 51), z["zeit"], GRAU, _schrift(22), "rm")
    bilder.append(_png(bild))
  return bilder
