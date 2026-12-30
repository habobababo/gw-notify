"""Herstellungskosten und Spielermarkt-Preise für Crafter-Waren.

Kosten: Materialien zum Händlerpreis in Kamadan. Wenn ein Material über eine
Route (ROUTEN in script.py) billiger ist, z. B. Eisen aus Stahl (Salvage) oder
ein Glasfläschchen vom Handwerker, wird diese Quelle genommen.

Marktpreis: aus den Handelschat-Nachrichten in Kamadan
(kamadan.gwtoolbox.com/s/<suche>). Die Preise stehen dort als Freitext
("WTS 40 Essences of Celerity 15e", "Grail of Might x2 for 2k"). Das Script
liest Menge und Preis heraus und nimmt den Median. Findet es zu wenige
Angebote, nimmt es den Festpreis aus FESTPREISE.
"""

import json
import os
import re
import statistics as st
import time
import urllib.parse

import statistik

# --- KONFIGURATION ---
SUCH_URL = "https://kamadan.gwtoolbox.com/s/{begriff}"
MARKT_TAGE = 60  # nur Chat-Nachrichten der letzten X Tage
MARKT_SEITEN = 4  # max. Seiten à 25 Nachrichten pro Item
MIN_ANGEBOTE = 3  # weniger Preise gefunden -> Festpreis
KIT_PRO_SALVAGE = 4  # Gold pro Salvage-Vorgang (Salvage Kit: 100g / 25)
SKILLPUNKT_WERT = 0  # Gold, die ein Skillpunkt "kostet" (0 = nicht anrechnen)

# Rezepte der Consumable-Crafter (guildwiki: Consumable crafter goods).
# Jedes Rezept kostet zusätzlich 1 Skillpunkt.
REZEPTE = {
    "Armor of Salvation": (250, {"Iron Ingot": 50, "Bone": 50}),
    "Grail of Might": (250, {"Iron Ingot": 50, "Pile of Glittering Dust": 50}),
    "Essence of Celerity": (250, {"Feather": 50, "Pile of Glittering Dust": 50}),
    "Powerstone of Courage": (
        1000, {"Granite Slab": 100, "Pile of Glittering Dust": 100}),
    "Scroll of Resurrection": (250, {"Plant Fiber": 25, "Bone": 25}),
    "Star of Transference": (250, {"Wood Plank": 25, "Plant Fiber": 25}),
    "Perfect Salvage Kit": (250, {"Wood Plank": 25, "Iron Ingot": 25}),
}
# Pakete aus mehreren Rezepten
PAKETE = {
    "Conset": ["Armor of Salvation", "Grail of Might", "Essence of Celerity"],
}

# Suchbegriff für die Chat-Suche und Muster, das das Item im Text erkennt
MARKT_SUCHE = {
    "Armor of Salvation": ("armor of salvation",
                           r"armou?rs?\s+of\s+salvation"),
    "Grail of Might": ("grail of might", r"grails?(?:\s+of\s+might)?"),
    "Essence of Celerity": ("essence of celerity",
                            r"essen[cz]es?(?:\s+of\s+celerity)?"),
    "Powerstone of Courage": ("powerstone of courage",
                              r"power\s?stones?(?:\s+of\s+courage)?"),
    "Scroll of Resurrection": (
        "scroll of resurrection",
        r"scrolls?\s+of\s+res(?:urrection)?|re[sz]{1,2}\s?scrolls?"),
    "Star of Transference": ("star of transference",
                             r"stars?\s+of\s+transference"),
    "Perfect Salvage Kit": ("perfect salvage kit",
                            r"perfect\s+salvage\s+kits?|\bpsks?\b"),
    "Conset": ("conset", r"(?:full\s+)?con(?:s|set|sets)\b"),
}

# Ersatzpreise in Gold, falls im Chat zu wenig gefunden wird
# (Stand Dezember 2026, grob aus dem Kamadan-Chat)
FESTPREISE = {
    "Armor of Salvation": 7000,
    "Grail of Might": 6000,
    "Essence of Celerity": 7000,
    "Powerstone of Courage": 18000,
    "Scroll of Resurrection": 6000,
    "Star of Transference": 17000,
    "Perfect Salvage Kit": 5000,
    "Conset": 36000,
}
STACK = 250
# ---------------------

# ---------------------------------------------------------------- Kosten


def material_quelle(name, preise, materialien, routen, gesperrt=()):
  """Günstigster Preis pro Stück für ein Material: (gold, quelle).

  Vergleicht den Händler mit allen Routen, die genau dieses Material liefern,
  auch über mehrere Stufen (Tinte aus Glasfläschchen aus Glitzerstaub).
  "gesperrt" verhindert Kreise zwischen Routen.
  """
  buy, einheit = preise[name]["buy"], materialien[name][1]
  bester = (buy / einheit, "Händler")
  for route in routen:
    if (list(route["aus"]) != [name]
        or any(ein in gesperrt or ein == name for ein in route["ein"])):
      continue
    summe = sum(
        menge * material_quelle(ein, preise, materialien, routen,
                                (*gesperrt, name))[0]
        for ein, menge in route["ein"].items())
    if route.get("gold"):
      summe += route["gold"]
      quelle = "Handwerker"
    else:
      summe += KIT_PRO_SALVAGE * sum(route["ein"].values())
      quelle = f"Salvage aus {', '.join(route['ein'])}"
    pro_stueck = summe / route["aus"][name]
    if pro_stueck < bester[0]:
      bester = (pro_stueck, quelle)
  return bester


def kosten(produkt, preise, materialien, routen):
  """Kosten für 1x produkt: (gesamt, [(material, menge, preis, quelle)])."""
  teile = PAKETE.get(produkt, [produkt])
  gesamt, posten = 0.0, {}
  for teil in teile:
    gold, mats = REZEPTE[teil]
    gesamt += gold + SKILLPUNKT_WERT
    for name, menge in mats.items():
      preis, quelle = material_quelle(name, preise, materialien, routen)
      gesamt += menge * preis
      alt = posten.get(name, (0, preis, quelle))
      posten[name] = (alt[0] + menge, preis, quelle)
  liste = [(n, m, p, q) for n, (m, p, q) in posten.items()]
  return gesamt, liste


def skillpunkte(produkt):
  return len(PAKETE.get(produkt, [produkt]))


# ---------------------------------------------------------------- Chat

def _hole_seite(begriff, vor=None):
  url = SUCH_URL.format(begriff=urllib.parse.quote(begriff))
  if vor:
    url += f"/0/{vor}"
  return statistik.hole(url, timeout=30).get("results", [])


def hole_nachrichten(begriff):
  """Chat-Nachrichten der letzten MARKT_TAGE Tage zu einem Suchbegriff."""
  grenze = (time.time() - MARKT_TAGE * 86400) * 1000
  nachrichten, vor = [], None
  for _ in range(MARKT_SEITEN):
    seite = _hole_seite(begriff, vor)
    nachrichten += [n for n in seite if int(n["t"]) >= grenze]
    if len(seite) < 25:
      break
    vor = min(int(n["t"]) for n in seite)
    if vor < grenze:
      break
  return nachrichten


TRENNER = re.compile(r"\s*(?:\|+|//+|\s/\s|;|,(?=\s*[a-zA-Z(])|\s-\s(?=[a-zA-Z]))\s*")
PREIS = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(k|e|ecto|ectos|p|plat)(?![a-z])", re.I)
PREIS_SUMME = re.compile(
    PREIS.pattern + r"(?:\s*\+\s*" + PREIS.pattern + r")?", re.I)
JE_STUECK = re.compile(r"^\s*(?:/|\s)?\s*(?:ea|each|per|pro)\b", re.I)
MENGE_VOR = re.compile(
    r"(\d+)\s*(?:x\s*)?(stacks?|stx|stk)?\s*(?:of\s+)?$", re.I)
SEITE = re.compile(r"\bwt([sbt])\b", re.I)


def _gold(zahl, einheit, ecto):
  zahl = float(zahl.replace(",", "."))
  einheit = einheit.lower()
  if einheit == "k" or einheit.startswith("p"):
    return zahl * 1000
  return zahl * ecto  # e, ecto, ectos


def lies_preise(nachricht, muster, ecto):
  """Findet (seite, gold_pro_stueck) für ein Item in einer Chat-Nachricht."""
  funde = []
  seite = None
  for teil in TRENNER.split(nachricht):
    marker = SEITE.findall(teil)
    treffer = re.search(muster, teil, re.I)
    if not treffer:
      if marker:
        seite = marker[-1].lower()
      continue
    vorher = SEITE.findall(teil[:treffer.start()])
    if vorher:
      seite = vorher[-1].lower()
    if seite not in ("s", "b"):
      continue

    menge = 1
    m = MENGE_VOR.search(teil[:treffer.start()])
    if m:
      menge = int(m.group(1)) * (STACK if m.group(2) else 1)
    elif re.search(r"\b(stacks?|stx|stk)\s*(of\s+)?$",
                   teil[:treffer.start()], re.I):
      menge = STACK

    rest = teil[treffer.end():]
    m = re.match(r"\s*(?:x\s*(\d+)|\((\d+)x?\))", rest, re.I)
    if m:
      menge = int(m.group(1) or m.group(2))
      rest = rest[m.end():]
    # "20=7e", "3:2e", "250 150e", "40 = 15e"
    m = re.match(r"\s*(\d+)\s*(?:=|:|for|-)?\s*(?=\d+(?:[.,]\d+)?\s*[a-z])",
                 rest, re.I)
    if m and not PREIS.match(rest.lstrip()):
      menge = int(m.group(1))
      rest = rest[m.end():]
    m = re.match(r"\s*(stacks?|stx|stk)\b", rest, re.I)
    if m:
      menge = STACK
      rest = rest[m.end():]

    p = re.match(r"\s*(?:for|@|=|:|-|at)?\s*" + PREIS_SUMME.pattern, rest,
                 re.I)
    if not p:
      continue
    gold = _gold(p.group(1), p.group(2), ecto)
    if p.group(3):
      gold += _gold(p.group(3), p.group(4), ecto)
    danach = rest[p.end():]
    if re.match(r"\s*(?:for\s+)?(?:all|total)\b", danach, re.I):
      continue  # Bündelpreis für mehrere Items
    if JE_STUECK.match(danach):
      menge = 1
    elif re.match(r"\s*/\s*(?:stacks?|stx|stk)\b", danach, re.I):
      menge = STACK
    if menge <= 0 or gold <= 0:
      continue
    funde.append(("wts" if seite == "s" else "wtb", gold / menge))
  return funde


def marktpreis(nachrichten, muster, ecto):
  """Median der Angebote (WTS) und Gesuche (WTB) pro Stück."""
  gesehen = {"wts": {}, "wtb": {}}
  for n in nachrichten:
    for seite, gold in lies_preise(n["m"], muster, ecto):
      # Wiederholte Nachrichten eines Spielers nur einmal zählen
      gesehen[seite][(n.get("s"), round(gold, -1))] = gold
  ergebnis = {}
  for seite, werte in gesehen.items():
    werte = list(werte.values())
    if werte:
      mitte = st.median(werte)
      werte = [w for w in werte if mitte / 3 <= w <= mitte * 3]
    ergebnis[seite] = (st.median(werte) if werte else None, len(werte))
  return ergebnis


# ---------------------------------------------------------------- Ekto

# Ekto-Preise im Chat stehen in Gold/Platin: "WTS ecto 18k ea",
# "WTB Ectos 6e/100k", "6.5 Ectos = 100k", "6 ectos 100k"
ECTO_SUCHE = "ecto"
ECTO_GRENZEN = (3000, 40000)  # plausibler Preis pro Ekto in Gold
_ZAHL = r"(\d+(?:[.,]\d+)?)"
_GOLD = _ZAHL + r"\s*(k|p|plat)\b"
ECTO_MENGE = re.compile(
    _ZAHL + r"\s*(?:e|ectos?|globs?(?:\s+of\s+ectoplasm)?)\s*"
    r"(?:=|/|for|:|-|@)?\s*" + _GOLD, re.I)
ECTO_STUECK = re.compile(
    r"\b(?:ectos?|ectoplasm|globs?(?:\s+of\s+ectoplasm)?)\b\s*"
    r"(?:for|@|=|:|-|at)?\s*" + _GOLD, re.I)
ECTO_SEITE = re.compile(r"\b(wts|selling|sell|wtb|buying|buy)\b", re.I)


def lies_ecto_preise(nachricht):
  """Findet (seite, gold_pro_ekto) in einer Chat-Nachricht."""
  funde, seite = [], None
  for teil in TRENNER.split(nachricht):
    teil = teil.replace("\\", " ")
    marker = ECTO_SEITE.findall(teil)
    if marker:
      seite = "wts" if marker[0].lower().startswith(("wts", "sell")) \
          else "wtb"
    if seite is None:
      continue
    belegt = []
    for m in ECTO_MENGE.finditer(teil):
      menge = float(m.group(1).replace(",", "."))
      gold = _gold(m.group(2), m.group(3), 0)
      if re.match(r"\s*/?\s*(?:ea|each|per|pro)\b", teil[m.end():], re.I):
        menge = 1  # "2 ecto for 18k each"
      if menge > 0:
        funde.append((seite, gold / menge))
        belegt.append(m.span())
    for m in ECTO_STUECK.finditer(teil):
      if not any(a <= m.start() < b for a, b in belegt):
        funde.append((seite, _gold(m.group(1), m.group(2), 0)))
  von, bis = ECTO_GRENZEN
  return [(s, g) for s, g in funde if von <= g <= bis]


def ecto_marktpreis(nachrichten):
  """Median WTS/WTB pro Ekto, wiederholte Nachrichten nur einmal."""
  gesehen = {"wts": {}, "wtb": {}}
  for n in nachrichten:
    for seite, gold in lies_ecto_preise(n["m"]):
      gesehen[seite][(n.get("s"), round(gold, -2))] = gold
  return {seite: (st.median(w.values()) if w else None, len(w))
          for seite, w in gesehen.items()}


def aktualisiere_markt(ordner, ecto):
  """Holt Chat-Preise für alle Produkte und speichert sie in markt.json."""
  markt = {}
  for produkt, (begriff, muster) in MARKT_SUCHE.items():
    try:
      nachrichten = hole_nachrichten(begriff)
    except Exception as e:
      print(f"Marktpreis {produkt}: Fehler ({e})")
      continue
    markt[produkt] = marktpreis(nachrichten, muster, ecto)
  markt = {"stand": time.time(), "ecto": ecto, "preise": markt}
  try:
    markt["ecto_spieler"] = ecto_marktpreis(hole_nachrichten(ECTO_SUCHE))
  except Exception as e:
    print(f"Marktpreis Ekto: Fehler ({e})")
  try:
    with open(os.path.join(ordner, "markt.json"), "w") as f:
      json.dump(markt, f)
  except OSError as e:
    print(f"Warnung: Marktpreise nicht gespeichert ({e})")
  return markt


def lade_markt(ordner):
  try:
    with open(os.path.join(ordner, "markt.json")) as f:
      return json.load(f)
  except (OSError, ValueError):
    return None


def verkaufspreis(produkt, markt):
  """(gold, quelle, anzahl) – Chat-Median der Angebote, sonst Festpreis."""
  daten = (markt or {}).get("preise", {}).get(produkt) or {}
  wts, n_wts = daten.get("wts") or (None, 0)
  wtb, n_wtb = daten.get("wtb") or (None, 0)
  if wts and n_wts >= MIN_ANGEBOTE:
    return wts, "Chat WTS", n_wts
  if wtb and n_wtb >= MIN_ANGEBOTE:
    return wtb, "Chat WTB", n_wtb
  if wts and wtb:
    return (wts + wtb) / 2, "Chat", n_wts + n_wtb
  return FESTPREISE[produkt], "Festpreis", 0


def auswertung(preise, materialien, routen, markt):
  """Alle Produkte mit Kosten, Preis und Gewinn, bestes zuerst
  (sortiert nach Gewinn pro Skillpunkt)."""
  ergebnis = []
  for produkt in list(PAKETE) + list(REZEPTE):
    k, posten = kosten(produkt, preise, materialien, routen)
    preis, quelle, n = verkaufspreis(produkt, markt)
    sp = skillpunkte(produkt)
    ergebnis.append({
        "produkt": produkt,
        "kosten": k,
        "posten": posten,
        "preis": preis,
        "quelle": quelle,
        "anzahl": n,
        "gewinn": preis - k,
        "skillpunkte": sp,
        "gewinn_sp": (preis - k) / sp,
    })
  ergebnis.sort(key=lambda x: x["gewinn_sp"], reverse=True)
  return ergebnis
