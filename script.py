import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime, timezone

import requests

import angebote
import bild
import herstellung
import statistik

try:
  import daily  # Dailies (daily.py im selben Ordner)
except ImportError as e:
  daily = None
  print(f"Warnung: daily.py nicht gefunden, Dailies werden ausgelassen ({e})")

# --- KONFIGURATION ---
DISCORD_WEBHOOK_URL = os.environ.get(
    "DISCORD_WEBHOOK_URL", "DEINE_DISCORD_WEBHOOK_URL_HIER"
)
API_URL = "https://kamadan.gwtoolbox.com/trader_quotes"

STACK = 250  # Stück pro Stack

PRUEF_INTERVALL = int(os.environ.get("PRUEF_INTERVALL", "60"))  # Sekunden

# Ordner für Nachrichten-ID, Preis-Historie, Marktpreise und Grafik.
# Im Container /app/data, sonst der Ordner data neben dem Script.
DATEN_ORDNER = os.environ.get("DATEN_ORDNER") or (
    "/app/data" if os.path.isdir("/app/data")
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
)
# Hier merkt sich das Script, welche Discord-Nachricht es bearbeitet
NACHRICHT_ID_DATEI = os.environ.get(
    "NACHRICHT_ID_DATEI", os.path.join(DATEN_ORDNER, "discord_message_id")
)

# Langzeit-Statistik: alle X Sekunden Historie nachladen und Grafik neu bauen
STAT_INTERVALL = int(os.environ.get("STAT_INTERVALL", "3600"))
# Spielerpreise aus dem Kamadan-Chat: alle X Sekunden neu einlesen
MARKT_INTERVALL = int(os.environ.get("MARKT_INTERVALL", "21600"))
# Zweite Discord-Nachricht: Chat-Angebote über 10 Ektos (siehe angebote.py)
ANGEBOT_INTERVALL = int(os.environ.get("ANGEBOT_INTERVALL", "120"))
ANGEBOT_ID_DATEI = os.path.join(DATEN_ORDNER, "discord_angebote_id")
# Unveränderte Nachrichten nur so oft neu senden (Sekunden)
AUFFRISCHEN = 600
# ---------------------

# Alle Materialien beim Händler in Kamadan: Name -> (Model-ID, Preiseinheit).
# Gewöhnliche Materialien kosten pro 10 Stück, seltene pro Stück.
MATERIALIEN = {
    # gewöhnlich (Preis pro 10 Stück)
    "Bone": (921, 10),
    "Bolt of Cloth": (925, 10),
    "Pile of Glittering Dust": (929, 10),
    "Feather": (933, 10),
    "Plant Fiber": (934, 10),
    "Tanned Hide Square": (940, 10),
    "Wood Plank": (946, 10),
    "Iron Ingot": (948, 10),
    "Scale": (953, 10),
    "Chitin Fragment": (954, 10),
    "Granite Slab": (955, 10),
    # selten (Preis pro Stück)
    "Lump of Charcoal": (922, 1),
    "Monstrous Claw": (923, 1),
    "Bolt of Linen": (926, 1),
    "Bolt of Damask": (927, 1),
    "Bolt of Silk": (928, 1),
    "Glob of Ectoplasm": (930, 1),
    "Monstrous Eye": (931, 1),
    "Monstrous Fang": (932, 1),
    "Diamond": (935, 1),
    "Onyx Gemstone": (936, 1),
    "Ruby": (937, 1),
    "Sapphire": (938, 1),
    "Tempered Glass Vial": (939, 1),
    "Fur Square": (941, 1),
    "Leather Square": (942, 1),
    "Elonian Leather Square": (943, 1),
    "Vial of Ink": (944, 1),
    "Obsidian Shard": (945, 1),
    "Steel Ingot": (949, 1),
    "Deldrimor Steel Ingot": (950, 1),
    "Roll of Parchment": (951, 1),
    "Roll of Vellum": (952, 1),
    "Spiritwood Plank": (956, 1),
    "Amber Chunk": (6532, 1),
    "Jadeite Shard": (6533, 1),
}

# Routen, die überwacht werden. "ein" und "aus" sind Stück pro Vorgang,
# "gold" die Gebühr beim Handwerker. Namen siehe MATERIALIEN oben.
# Salvage-Mengen: Mittelwert laut Guild Wars Wiki (Stahl 4-5, Leinen 3-4).
# Routen mit "gold" sind Herstellung: Ihre Materialien kommen aus der
# günstigsten Quelle, also Händler oder eine andere Route dieser Liste.
# "statistik": Langzeit-Statistik und Grafik zeigen.
ROUTEN = [
    {"titel": "Leinen → Fasern", "statistik": True,
     "ein": {"Bolt of Linen": 1}, "aus": {"Plant Fiber": 3.5}},
    {"titel": "Stahl → Eisen", "statistik": True,
     "ein": {"Steel Ingot": 1}, "aus": {"Iron Ingot": 4.5}},
    {"titel": "Gerbfellquadrat → Lederquadrat", "gold": 50,
     "ein": {"Tanned Hide Square": 5}, "aus": {"Leather Square": 1}},
    {"titel": "Gerbfell + Glitzerstaub → Elona-Lederquadrat", "gold": 50,
     "ein": {"Tanned Hide Square": 5, "Pile of Glittering Dust": 5},
     "aus": {"Elonian Leather Square": 1}},
    {"titel": "Glitzerstaub → Glasfläschchen", "gold": 20,
     "ein": {"Pile of Glittering Dust": 5},
     "aus": {"Tempered Glass Vial": 1}},
    {"titel": "Fasern + Glasfläschchen → Tinte", "gold": 20,
     "ein": {"Plant Fiber": 4, "Tempered Glass Vial": 1},
     "aus": {"Vial of Ink": 1}},
    {"titel": "Fasern + Glitzerstaub → Damastballen", "gold": 200,
     "ein": {"Plant Fiber": 5, "Pile of Glittering Dust": 5},
     "aus": {"Bolt of Damask": 1}},
    {"titel": "Eisen + Holzkohle + Glitzerstaub → Deldrimor-Stahl",
     "gold": 200,
     "ein": {"Iron Ingot": 10, "Lump of Charcoal": 1,
             "Pile of Glittering Dust": 5},
     "aus": {"Deldrimor Steel Ingot": 1}},
]


def api_schluessel(name):
  """Schlüssel in der Trader-API: "0b" (Typ Material) + Model-ID als Hex."""
  return f"0b{MATERIALIEN[name][0]:04x}"


def einheit(name):
  return MATERIALIEN[name][1]


def gold(betrag):
  """Formatiert Gold, ab 1000 als Platin: 12345 -> '12p 345g'."""
  betrag = round(betrag)
  vorzeichen = "-" if betrag < 0 else ""
  betrag = abs(betrag)
  platin, rest = divmod(betrag, 1000)
  if platin and rest:
    return f"{vorzeichen}{platin}p {rest}g"
  if platin:
    return f"{vorzeichen}{platin}p"
  return f"{vorzeichen}{rest}g"


def zahl(wert, stellen=0):
  """Deutsche Zahl: 1234.5 -> '1.234,5'."""
  s = f"{wert:,.{stellen}f}"
  return s.replace(",", "X").replace(".", ",").replace("X", ".")


def hole_kamadan_preise():
  """Liefert ({name: {"buy": EK, "sell": VK}}, Stand als datetime)."""
  headers = {"User-Agent": "gw-notify"}
  antwort = requests.get(API_URL, headers=headers, timeout=10)
  antwort.raise_for_status()
  daten = antwort.json()

  preise = {}
  for name in MATERIALIEN:
    item_id = api_schluessel(name)
    try:
      preise[name] = {
          "buy": daten["buy"][item_id]["p"],
          "sell": daten["sell"][item_id]["p"],
      }
    except KeyError:
      raise ValueError(f"Kein Händlerpreis für {name} ({item_id}) gefunden")

  stand = datetime.fromtimestamp(
      daten.get("updated_at", time.time()), tz=timezone.utc
  )
  return preise, stand


def berechne(route, preise):
  """Rechnet eine Route für einen Stack durch (STACK Vorgänge).

  Beim Salvagen ist das ein Stack Einkauf, beim Herstellen ein Stack Ware.
  Beim Herstellen zählt je Material die günstigste Quelle (siehe
  herstellung.material_quelle), z. B. Eisen aus Stahl statt vom Händler.
  """
  ein, aus = route["ein"], route["aus"]
  gebuehr = route.get("gold", 0)
  if gebuehr:
    quellen = {n: herstellung.material_quelle(n, preise, MATERIALIEN, ROUTEN,
                                              tuple(aus)) for n in ein}
  else:
    quellen = {n: (preise[n]["buy"] / einheit(n), "Händler") for n in ein}
  material = sum(m * quellen[n][0] for n, m in ein.items())
  erloes = sum(m * preise[n]["sell"] / einheit(n) for n, m in aus.items())
  kosten = material + gebuehr
  gewinn_stack = (erloes - kosten) * STACK

  if len(ein) == 1 and quellen[next(iter(ein))][1] == "Händler":
    # höchster EK ohne Verlust
    (name, menge), = ein.items()
    seite = "EK"
    grenze = (erloes - gebuehr) / menge * einheit(name)
    aktuell = preise[name]["buy"]
  else:  # niedrigster VK ohne Verlust
    (name, menge), = aus.items()
    seite = "VK"
    grenze = kosten / menge * einheit(name)
    aktuell = preise[name]["sell"]

  return {
      "quellen": quellen,
      "kosten_stack": kosten * STACK,
      "gebuehr_stack": gebuehr * STACK,
      "erloes_stack": erloes * STACK,
      "gewinn_stack": gewinn_stack,
      "marge": gewinn_stack / (kosten * STACK) * 100 if kosten else 0,
      "grenze": grenze,
      "grenze_aktuell": aktuell,
      "grenze_name": name,
      "grenze_kurz": f"{'≤' if seite == 'EK' else '≥'} {gold(grenze)}"
                     f" {seite}",
      "grenze_text": f"lohnt {'bis' if seite == 'EK' else 'ab'}"
                     f" {gold(grenze)} {seite} (aktuell {gold(aktuell)})",
      "lohnt": gewinn_stack > 0,
  }


def quellen_text(r):
  """Materialien, die nicht vom Händler kommen: "Iron Ingot: Salvage ..."."""
  return ", ".join(f"{n}: {quelle}" for n, (_, quelle) in r["quellen"].items()
                   if quelle != "Händler")


def berechne_routen(preise):
  """Alle Routen durchgerechnet, höchste Marge (%) zuerst."""
  return sorted(((route, berechne(route, preise)) for route in ROUTEN),
                key=lambda x: x[1]["marge"], reverse=True)


def menge_text(menge):
  return zahl(menge, 0 if menge == int(menge) else 1)


def formel_text(posten, gebuehr=0, ziel=None):
  """Formel als Text: "5 Gerbfell + 50g → 1 Leder".

  posten: [(menge, name, quelle)], ziel: (menge, name).
  """
  teile = []
  for menge, name, quelle in posten:
    aus = bild.quelle_kurz(quelle)
    teile.append(f"{menge_text(menge)} {bild.kurz(name)}"
                 + (f" ({aus})" if aus else ""))
  if gebuehr:
    teile.append(gold(gebuehr))
  text = " + ".join(teile)
  return f"{text} → {menge_text(ziel[0])} {bild.kurz(ziel[1])}" if ziel \
      else text


def bild_formel(posten, gebuehr=0, ziel=None):
  """Dieselbe Formel für bild.py, mit den Model-IDs der Icons."""
  def eintrag(menge, name, quelle="Händler"):
    return (menge_text(menge), name, MATERIALIEN[name][0],
            bild.quelle_kurz(quelle))
  return ([eintrag(*p) for p in posten], gold(gebuehr) if gebuehr else "",
          eintrag(*ziel) if ziel else None)


def routen_formel(route, r):
  posten = [(m, n, r["quellen"][n][1]) for n, m in route["ein"].items()]
  (name, menge), = route["aus"].items()
  return posten, route.get("gold", 0), (menge, name)


def vorzeichen(betrag):
  return ("+" if betrag > 0 else "") + gold(betrag)


def platin(betrag):
  """Kurzform für Bilder: 6700 -> '6,7p', 18000 -> '18p'."""
  wert = round(betrag / 1000, 1)
  return zahl(wert, 0 if wert == int(wert) else 1) + "p"


def prozent_text(marge):
  marge = round(marge) or 0  # kein "-0 %"
  return ("+" if marge > 0 else "") + zahl(marge) + " %"


def zeichne_routen(ergebnisse, preise):
  """(Bilder der Routen, Bild der Händlerpreise), leer ohne Pillow."""
  zeilen = [{
      "gut": r["lohnt"],
      "links": prozent_text(r["marge"]),
      "links2": vorzeichen(r["gewinn_stack"]),
      "formel": bild_formel(*routen_formel(route, r)),
      "rechts": r["grenze_kurz"],
      "rechts2": f"jetzt {gold(r['grenze_aktuell'])}",
  } for route, r in ergebnisse]
  return bild.formeln(zeilen), bild.preise([
      (n, MATERIALIEN[n][0], einheit(n), gold(preise[n]["buy"]),
       gold(preise[n]["sell"])) for n in routen_materialien(ROUTEN)])


def bild_embeds(embed, name, pngs, bilder):
  """Hängt Bilder an: das erste ans Embed, jedes weitere in ein eigenes.

  Trägt die Dateien in bilder ein und liefert die Liste der Embeds.
  """
  if not pngs:
    return [embed]
  embeds = [embed] + [{"color": embed["color"]} for _ in pngs[1:]]
  if "footer" in embed:
    embeds[-1]["footer"] = embed.pop("footer")
  for i, (e, png) in enumerate(zip(embeds, pngs), 1):
    datei = f"{name}{i}.png"
    bilder[datei] = png
    e["image"] = {"url": f"attachment://{datei}"}
  return embeds


def statistik_routen():
  """Routen mit Langzeit-Statistik (nur 1 Material rein, 1 raus)."""
  return [r for r in ROUTEN if r.get("statistik")]


def routen_materialien(routen):
  """Alle Materialien der Routen in Reihenfolge, ohne Doppelte."""
  namen = []
  for route in routen:
    for name in [*route["aus"], *route["ein"]]:
      if name not in namen:
        namen.append(name)
  return namen


def preis_zeilen(preise):
  """EK und VK jedes Routen-Materials (nur ohne Bild)."""
  zeilen = []
  for name in routen_materialien(ROUTEN):
    pro = "" if einheit(name) == 1 else f" ×{einheit(name)}"
    zeilen.append(f"{bild.kurz(name)}{pro}: {gold(preise[name]['buy'])}"
                  f" / {gold(preise[name]['sell'])}")
  return zeilen


def baue_uebersicht(ergebnisse, stand, preise, mit_bild):
  """Embed mit allen Routen, als Bild oder ersatzweise als Text-Formeln."""
  lohnend = sum(1 for _, r in ergebnisse if r["lohnt"])
  embed = {
      "title": "📊 Material-Routen",
      "description": f"**{lohnend} von {len(ergebnisse)}** lohnen sich"
                     f" · Preise <t:{int(stand.timestamp())}:R>",
      "color": 0x2ECC71 if lohnend else 0x95A5A6,
      "footer": {"text": "Gewinn pro Stack (250) · EK steigt beim Großeinkauf"
                         " · Salvage ohne Kit"},
  }
  if not mit_bild:
    embed["description"] += "\n\n" + "\n".join(
        f"{'🟢' if r['lohnt'] else '🔴'} **{prozent_text(r['marge'])}**"
        f" {formel_text(*routen_formel(route, r))}"
        f" · **{vorzeichen(r['gewinn_stack'])}** · {r['grenze_kurz']}"
        for route, r in ergebnisse
    ) + "\n\n**EK / VK**\n" + "\n".join(preis_zeilen(preise))
  return embed


# ---------------------------------------------------------------- Ekto

def ecto_zeilen(preise):
  """Ekto-Preis beim Händler und bei Spielern (Chat-Median)."""
  h = preise["Glob of Ectoplasm"]
  zeilen = [f"Händler: EK **{gold(h['buy'])}** · VK **{gold(h['sell'])}**"]
  spieler = (HINTERGRUND["markt"] or {}).get("ecto_spieler")
  if spieler:
    teile = []
    for seite, wort in (("wts", "WTS"), ("wtb", "WTB")):
      wert, n = spieler.get(seite) or (None, 0)
      if wert:
        teile.append(f"{wort} **~{gold(wert)}** ({n}×)")
    if teile:
      zeilen.append("Spieler: " + " · ".join(teile))
  return zeilen


def ecto_diagramm(bloecke, breite=12):
  """Textdiagramm, je Zeile der Schnitt von 2 Tagen. bloecke: [(datum, p)]."""
  werte = [p for _, p in bloecke]
  tief, hoch = min(werte), max(werte)
  zeilen, vorher = [], None
  for tag, p in bloecke:
    anteil = (p - tief) / (hoch - tief) if hoch > tief else 0.5
    balken = "█" * (1 + round(anteil * (breite - 1)))
    diff = round(p / 1000, 1) - round(vorher / 1000, 1) if vorher else 0
    pfeil = ("" if vorher is None else " =" if abs(diff) < 0.05 else
             f" {'▲' if diff > 0 else '▼'} {zahl(abs(diff), 1)}")
    zeilen.append(f"{tag:%d.%m.} {balken:<{breite}}"
                  f" {zahl(p / 1000, 1) + 'p':>5}{pfeil}")
    vorher = p
  return "```\n" + "\n".join(zeilen) + "\n```"


def baue_ecto_embed(preise):
  text = "\n".join(ecto_zeilen(preise))
  bloecke = (HINTERGRUND["statistik"] or {}).get("ekto")
  if bloecke:
    text += "\n" + ecto_diagramm(bloecke)
  return {
      "title": "🟣 Ektoplasma",
      "description": text,
      "color": 0x9B59B6,
      "footer": {"text": "Händler-EK, Schnitt je 2 Tage ab Datum"
                         " · Balken: Tief bis Hoch"},
  }


# ---------------------------------------------------------------- Statistik

# Ergebnisse des Hintergrund-Threads; die Hauptschleife liest nur daraus
HINTERGRUND = {"statistik": None, "grafik": None, "markt": None}


def datum(ts):
  return datetime.fromtimestamp(ts, timezone.utc).strftime("%d.%m.%Y")


def berechne_statistik():
  """Lädt die Historie aller Routen-Materialien und rechnet alles durch."""
  jetzt = time.time()
  routen_stat = statistik_routen()
  hist = {name: statistik.lade_historie(api_schluessel(name), DATEN_ORDNER)
          for name in routen_materialien(routen_stat)}
  ausgaenge = {aus for route in routen_stat for aus in route["aus"]}

  materialien = []
  for name in routen_materialien(routen_stat):
    verkaufen = name in ausgaenge  # Ertrag einer Route -> Verkauf zählt
    seite = "sell" if verkaufen else "buy"
    materialien.append({
        "name": name,
        "verkaufen": verkaufen,
        "kennzahlen": statistik.kennzahlen(hist[name][seite], jetzt),
        "werte": statistik.tageswerte(hist[name][seite])[-90:],
        "prognose": statistik.prognose(hist[name][seite], jetzt,
                                       maximum=verkaufen),
    })

  routen = []
  for route in routen_stat:
    titel = route["titel"]
    (ein, menge_ein), = route["ein"].items()
    (aus, menge_aus), = route["aus"].items()
    verlauf = statistik.routen_verlauf(
        hist[ein], hist[aus], einheit(ein), einheit(aus),
        menge_aus / menge_ein, STACK)
    routen.append((titel, statistik.routen_kennzahlen(verlauf, jetzt),
                   (ein, menge_ein, aus, menge_aus),
                   statistik.tageswerte(verlauf)[-90:]))

  seit = min((h["sell"] or h["buy"])[0][0] for h in hist.values()
             if h["sell"] or h["buy"])
  grafik = zeichne_statistik(materialien, routen)
  try:
    ekto = statistik.bloecke(statistik.lade_historie(
        api_schluessel("Glob of Ectoplasm"), DATEN_ORDNER)["buy"], jetzt)
  except Exception as e:
    print(f"Ekto-Historie: Fehler ({e})")
    ekto = None
  return {"materialien": materialien, "routen": routen, "seit": seit,
          "ekto": ekto,
          "stand": jetzt}, grafik


def lage(m):
  """1 = guter Moment, -1 = eher warten, 0 = normal (letzte 90 Tage)."""
  pz = m["kennzahlen"]["perzentil90"]
  if pz is None or 25 < pz < 75:
    return 0
  return 1 if (pz >= 75) == m["verkaufen"] else -1


def zeichne_statistik(materialien, routen):
  """(Bilder Preisverlauf, Bild Salvage-Gewinn), leer ohne Pillow."""
  karten = []
  for m in materialien:
    k, p, name = m["kennzahlen"], m["prognose"], m["name"]
    if not k:
      continue
    diff = (k["aktuell"] / k["schnitt30"] - 1) * 100 if k["schnitt30"] else 0
    deutlich = p and p["deutlich"]
    karten.append({
        "model_id": MATERIALIEN[name][0],
        "name": bild.kurz(name)
                + (f" ×{einheit(name)}" if einheit(name) > 1 else ""),
        "art": "VK" if m["verkaufen"] else "EK",
        "preis": gold(k["aktuell"]), "lage": lage(m), "werte": m["werte"],
        "vergleich": f"{prozent_text(diff)} zum 30-Tage-Ø",
        "hoch": gold(max(m["werte"])), "tief": gold(min(m["werte"])),
        "zeit": (f"{p['tag']} {statistik.zeitfenster(*p['fenster'])}"
                 f" ≈ {gold(p['naechster_preis'])}" if deutlich
                 else "Uhrzeit egal"),
    })
  zeilen = [{
      "gut": r["schnitt30"] > 0, "werte": werte,
      "ein": (menge_text(m_ein), ein, MATERIALIEN[ein][0], ""),
      "aus": (menge_text(m_aus), aus, MATERIALIEN[aus][0], ""),
      "schnitt": f"Ø {vorzeichen(r['schnitt30'])}",
      "anteil": f"{zahl(r['anteil30'])} % im Plus",
  } for _, r, (ein, m_ein, aus, m_aus), werte in routen if r]
  return bild.verlauf(karten), bild.gewinn(zeilen)


def statistik_feld(m):
  k, p = m["kennzahlen"], m["prognose"]
  if not k:
    return None
  art = "VK" if m["verkaufen"] else "EK"
  pro = "" if einheit(m["name"]) == 1 else f" ×{einheit(m['name'])}"
  schnitte = " · ".join(f"{tage}T {gold(k[f'schnitt{tage}'])}"
                        for tage in (7, 30, 90) if k[f"schnitt{tage}"])
  zeilen = [
      f"**{gold(k['aktuell'])}** · Ø {schnitte}",
      f"↕ {gold(k['min'][0])} – {gold(k['max'][0])}"
      + (f" · 30T {statistik.prozent(k['trend30'])}"
         if k["trend30"] is not None else ""),
  ]
  symbol = {1: " 👍", -1: " 👎"}.get(lage(m), "")
  if p and p["deutlich"]:
    von, bis = p["fenster"]
    zeilen.append(
        f"⏰ **{p['tag']} {statistik.zeitfenster(von, bis)}**:"
        f" <t:{int(p['naechster'].timestamp())}:R>"
        f" ≈ {gold(p['naechster_preis'])}")
  return {"name": f"{bild.kurz(m['name'])}{pro} · {art}{symbol}",
          "value": "\n".join(zeilen), "inline": True}


def baue_gewinn_embed():
  return {"title": "⚒️ Salvage-Gewinn pro Stack, 90 Tage", "color": 0x5865F2,
          "footer": {"text": "Ø und % im Plus: letzte 30 Tage"}}


def baue_statistik_embed(daten, mit_grafik):
  embed = {
      "title": "📈 Preisverlauf 90 Tage & beste Zeit",
      "color": 0x5865F2,
      "footer": {"text": "Grüner Rand = guter Moment, roter = eher warten"},
  }
  if mit_grafik:
    return embed
  embed["fields"] = [f for f in map(statistik_feld, daten["materialien"]) if f]
  routen = [
      f"**{titel}**: Ø {vorzeichen(r['schnitt30'])}"
      f" · {zahl(r['anteil30'])} % der Zeit im Plus"
      for titel, r, *_ in daten["routen"] if r
  ]
  if routen:
    embed["fields"].append({"name": "Gewinn pro Stack, letzte 30 Tage",
                            "value": "\n".join(routen), "inline": False})
  return embed


# ---------------------------------------------------------------- Herstellung

def ecto_preis(preise):
  """Gold pro Ekto für Chat-Preise: Mittel aus Händler-EK und -VK."""
  ecto = preise["Glob of Ectoplasm"]
  return (ecto["buy"] + ecto["sell"]) / 2


def herstellung_auswertung(preise):
  return herstellung.auswertung(preise, MATERIALIEN, ROUTEN,
                                HINTERGRUND["markt"])


def herstellung_formel(x):
  gebuehr = sum(herstellung.REZEPTE[t][0]
                for t in herstellung.PAKETE.get(x["produkt"], [x["produkt"]]))
  return [(m, n, quelle) for n, m, _, quelle in x["posten"]], gebuehr


def preisquelle(x):
  return f"{x['quelle']} {x['anzahl']}×" if x["anzahl"] else x["quelle"]


def zeichne_herstellung(liste):
  """Bilder der Herstellung, leer ohne Pillow."""
  return bild.formeln([{
      "gut": x["gewinn"] > 0,
      "links": KURZ_PRODUKT.get(x["produkt"], x["produkt"]),
      "links_farbe": bild.TEXT,
      "links2": preisquelle(x).replace("Chat ", ""),
      "formel": bild_formel(*herstellung_formel(x)),
      "rechts": vorzeichen(x["gewinn"]),
      "rechts_farbe": bild.GRUEN if x["gewinn"] > 0 else bild.ROT,
      "rechts2": f"{platin(x['kosten'])} → {platin(x['preis'])}",
  } for x in liste])


# Kurze Namen für das Herstellungs-Bild
KURZ_PRODUKT = {
    "Armor of Salvation": "Armor",
    "Grail of Might": "Grail",
    "Essence of Celerity": "Essence",
    "Powerstone of Courage": "Powerstone",
    "Scroll of Resurrection": "Res Scroll",
    "Star of Transference": "Star",
    "Perfect Salvage Kit": "Perfect Kit",
}


def baue_herstellung_embed(preise, liste, mit_bild):
  markt = HINTERGRUND["markt"]
  text = (f"Chatpreise <t:{int(markt['stand'])}:R>" if markt
          else "Festpreise, Chat noch nicht geladen")
  text += f" · 1 Ekto = {gold(ecto_preis(preise))}"
  embed = {
      "title": "🛠️ Herstellung",
      "color": 0xE67E22,
      "footer": {"text": "Sortiert nach Gewinn pro Skillpunkt"
                         " · Conset = 3 Skillpunkte"},
  }
  if not mit_bild:
    text += "\n\n" + "\n".join(
        f"{'🟢' if x['gewinn'] > 0 else '🔴'} **{x['produkt']}"
        f" {vorzeichen(x['gewinn'])}**"
        f" = {gold(x['preis'])} − {gold(x['kosten'])}"
        f"\n-# {formel_text(*herstellung_formel(x))} · {preisquelle(x)}"
        for x in liste)
  embed["description"] = text
  return embed


def hintergrund_schleife():
  """Lädt Historie (stündlich) und Chatpreise (alle 6 h) im Hintergrund."""
  markt = herstellung.lade_markt(DATEN_ORDNER)
  if markt:
    HINTERGRUND["markt"] = markt
  while True:
    try:
      daten, grafik = berechne_statistik()
      HINTERGRUND["statistik"], HINTERGRUND["grafik"] = daten, grafik
      print("Statistik aktualisiert.")
    except Exception as e:
      print(f"Statistik-Fehler: {e}")

    markt = HINTERGRUND["markt"]
    if (not markt or "ecto_spieler" not in markt
        or time.time() - markt["stand"] >= MARKT_INTERVALL):
      try:
        preise, _ = hole_kamadan_preise()
        HINTERGRUND["markt"] = herstellung.aktualisiere_markt(
            DATEN_ORDNER, ecto_preis(preise))
        print("Marktpreise aus dem Chat aktualisiert.")
      except Exception as e:
        print(f"Marktpreis-Fehler: {e}")

    time.sleep(STAT_INTERVALL)


def angebote_schleife():
  """Liest den Handelschat laufend mit und pflegt den Angebots-Beitrag."""
  daten = angebote.lade(DATEN_ORDNER)
  nachricht_id = lade_nachricht_id(ANGEBOT_ID_DATEI)
  while True:
    try:
      daten = angebote.aktualisiere(DATEN_ORDNER, daten)
      preise, _ = hole_kamadan_preise()
      embeds, bilder = angebote.baue_embeds(daten, ecto_preis(preise),
                                            DATEN_ORDNER)
      nachricht_id = aktualisiere_discord(embeds, nachricht_id, bilder,
                                          datei=ANGEBOT_ID_DATEI)
    except Exception as e:
      print(f"Angebote-Fehler: {e}")
    time.sleep(ANGEBOT_INTERVALL)


def zeige_angebote():
  """Chat-Angebote über 10 Ektos (Aufruf: script.py --angebote)."""
  print("Lese den Kamadan-Chat (beim ersten Mal ein paar Minuten) ...")
  daten = angebote.aktualisiere(DATEN_ORDNER, angebote.lade(DATEN_ORDNER))
  preise, _ = hole_kamadan_preise()
  liste, kurs = angebote.teure_angebote(daten["nachrichten"],
                                        ecto_preis(preise))
  print(f"{len(liste)} Angebote, 1 Armbrace = {zahl(kurs, 1)}e")
  for x in liste:
    print(f"{zahl(x['ektos'], 1):>10}e  {x['item'][:50]:<50}  {x['spieler']}")


def embed_laenge(embeds):
  """Zeichen, die Discord für das 6000er-Limit zählt."""
  n = 0
  for e in embeds:
    n += len(e.get("title", "")) + len(e.get("description", ""))
    n += len(e.get("footer", {}).get("text", ""))
    n += sum(len(f["name"]) + len(f["value"]) for f in e.get("fields", []))
  return n


def webhook_basis():
  return DISCORD_WEBHOOK_URL.split("?")[0].rstrip("/")


def lade_nachricht_id(datei=NACHRICHT_ID_DATEI):
  try:
    with open(datei) as f:
      return f.read().strip() or None
  except OSError:
    return None


def speichere_nachricht_id(nachricht_id, datei=NACHRICHT_ID_DATEI):
  try:
    os.makedirs(os.path.dirname(datei), exist_ok=True)
    with open(datei, "w") as f:
      f.write(nachricht_id)
  except OSError as e:
    print(f"Warnung: Nachrichten-ID nicht gespeichert ({e})")


def _sende(methode, url, daten, bilder):
  """JSON oder, mit Bildern, multipart mit Anhängen an Discord schicken."""
  if not bilder:
    return requests.request(methode, url, json=daten, timeout=10)
  daten = dict(daten, attachments=[
      {"id": i, "filename": name} for i, name in enumerate(bilder)])
  return requests.request(
      methode, url, timeout=30,
      data={"payload_json": json.dumps(daten)},
      files={f"files[{i}]": (name, png, "image/png")
             for i, (name, png) in enumerate(bilder.items())},
  )


# Zuletzt gesendeter Inhalt je Nachricht: {datei: (prüfsumme, zeit)}
GESENDET = {}


def pruefsumme(embeds, bilder):
  h = hashlib.sha256(json.dumps(embeds, sort_keys=True).encode())
  for name, png in bilder.items():
    h.update(name.encode() + png)
  return h.hexdigest()


def aktualisiere_discord(embeds, nachricht_id, bilder=None,
                         datei=NACHRICHT_ID_DATEI):
  """Bearbeitet die Live-Nachricht; legt sie neu an, falls es keine gibt.

  Hat sich nichts geändert, wird nur alle AUFFRISCHEN Sekunden gesendet,
  sonst würden die Bilder in Discord ständig neu laden.
  bilder: {dateiname: png}. Gibt die ID der Nachricht zurück.
  """
  # Discord: max. 10 Embeds und 6000 Zeichen Embed-Text pro Nachricht.
  # Notfalls fallen hinten Embeds weg (die Übersicht bleibt).
  embeds = embeds[:10]
  while len(embeds) > 2 and embed_laenge(embeds) > 5800:
    embeds = embeds[:-1]
  benutzt = {e["image"]["url"] for e in embeds if e.get("image")}
  bilder = {name: png for name, png in (bilder or {}).items()
            if f"attachment://{name}" in benutzt}
  summe = pruefsumme(embeds, bilder)
  alt, zeit = GESENDET.get(datei, (None, 0))
  if nachricht_id and summe == alt and time.time() - zeit < AUFFRISCHEN:
    return nachricht_id
  daten = {"content": "", "embeds": embeds}
  if not bilder:
    daten["attachments"] = []  # alte Grafik entfernen
  if nachricht_id:
    antwort = _sende(
        "PATCH", f"{webhook_basis()}/messages/{nachricht_id}", daten, bilder)
    if antwort.status_code != 404:  # 404 = Nachricht wurde gelöscht
      antwort.raise_for_status()
      GESENDET[datei] = (summe, time.time())
      return nachricht_id
    print("Alte Discord-Nachricht nicht mehr da, lege eine neue an.")

  antwort = _sende("POST", f"{webhook_basis()}?wait=true", daten, bilder)
  antwort.raise_for_status()
  GESENDET[datei] = (summe, time.time())
  nachricht_id = antwort.json()["id"]
  speichere_nachricht_id(nachricht_id, datei)
  print(f"Neue Discord-Nachricht angelegt (ID {nachricht_id}).")
  return nachricht_id


def zeige_preise():
  """Preisübersicht aller Materialien (Aufruf: script.py --preise)."""
  preise, stand = hole_kamadan_preise()
  print(f"Händlerpreise Kamadan, Stand {stand:%d.%m.%Y %H:%M} UTC")
  print(f"{'Material':<26}{'Einheit':>9}{'Kaufen':>10}{'Verkaufen':>11}"
        f"{'Stack kaufen':>15}{'Stack verkaufen':>17}")
  for name in sorted(MATERIALIEN, key=lambda n: (einheit(n) == 1, n)):
    e = einheit(name)
    buy, sell = preise[name]["buy"], preise[name]["sell"]
    print(f"{name:<26}{e:>9}{gold(buy):>10}{gold(sell):>11}"
          f"{gold(buy / e * STACK):>15}{gold(sell / e * STACK):>17}")


def zeige_routen():
  """Alle Routen nach Marge sortiert (Aufruf: script.py --routen)."""
  preise, stand = hole_kamadan_preise()
  print(f"Händlerpreise Kamadan, Stand {stand:%d.%m.%Y %H:%M} UTC")
  print(f"{'Route':<52}{'Kosten/Stack':>14}{'Erlös/Stack':>14}"
        f"{'Gewinn/Stack':>15}{'Marge':>9}  Grenze")
  ergebnisse = berechne_routen(preise)
  for route, r in ergebnisse:
    print(f"{route['titel']:<52}{gold(r['kosten_stack']):>14}"
          f"{gold(r['erloes_stack']):>14}{gold(r['gewinn_stack']):>15}"
          f"{zahl(r['marge'], 1) + ' %':>9}  {r['grenze_text']}"
          + (f"  ({quellen_text(r)})" if quellen_text(r) else ""))


def lokalzeit(ts):
  z = datetime.fromtimestamp(ts, statistik._zone())
  return f"{statistik.WOCHENTAGE[z.weekday()]} {z:%d.%m. %H:%M}"


def zeige_statistik():
  """Langzeit-Statistik im Terminal (Aufruf: script.py --statistik)."""
  print("Lade Preis-Historie (dauert beim ersten Mal etwas) ...")
  daten, grafik = berechne_statistik()
  embed = baue_statistik_embed(daten, False)
  print(f"\n{embed['title']}\nDaten seit {datum(daten['seit'])}")
  for feld in embed["fields"]:
    wert = feld["value"].replace("**", "")
    # Discord-Zeitstempel <t:123:f> lesbar machen
    wert = re.sub(r"<t:(\d+):\w>", lambda m: lokalzeit(int(m.group(1))), wert)
    print(f"\n{feld['name']}\n  " + wert.replace("\n", "\n  "))
  for name, pngs in zip(("statistik", "gewinn"), grafik):
    for i, png in enumerate(pngs, 1):
      pfad = os.path.join(DATEN_ORDNER, f"{name}{i}.png")
      with open(pfad, "wb") as f:
        f.write(png)
      print(f"\nGrafik gespeichert: {pfad}")


def zeige_herstellung():
  """Herstellungskosten und Gewinn (Aufruf: script.py --herstellung)."""
  preise, stand = hole_kamadan_preise()
  markt = herstellung.lade_markt(DATEN_ORDNER)
  if (not markt or "ecto_spieler" not in markt
      or time.time() - markt["stand"] >= MARKT_INTERVALL):
    print("Lese Spielerpreise aus dem Kamadan-Chat (ca. 2-4 Minuten) ...")
    markt = herstellung.aktualisiere_markt(DATEN_ORDNER, ecto_preis(preise))
  HINTERGRUND["markt"] = markt
  print(f"Händlerpreise Kamadan, Stand {stand:%d.%m.%Y %H:%M} UTC,"
        f" 1 Ekto = {gold(ecto_preis(preise))}")
  print(f"{'Produkt':<24}{'SP':>3}{'Kosten':>12}{'Markt':>12}"
        f"{'Quelle':>16}{'Gewinn':>12}{'Gewinn/SP':>12}")
  for x in herstellung_auswertung(preise):
    quelle = x["quelle"] + (f" ({x['anzahl']})" if x["anzahl"] else "")
    print(f"{x['produkt']:<24}{x['skillpunkte']:>3}{gold(x['kosten']):>12}"
          f"{gold(x['preis']):>12}{quelle:>16}{gold(x['gewinn']):>12}"
          f"{gold(x['gewinn_sp']):>12}")
  print("\nEktoplasma: " + " | ".join(
      z.replace("**", "") for z in ecto_zeilen(preise)))
  print()
  for x in herstellung_auswertung(preise):
    if x["produkt"] == "Conset":
      print(f"1x Conset: {gold(x['kosten'])}")
      for name, menge, preis, quelle in x["posten"]:
        print(f"  {name:<24}{menge:>4} x {zahl(preis, 1):>7}g"
              f" = {gold(menge * preis):>9}  ({quelle})")


def baue_nachricht(ergebnisse, stand, preise):
  """Die Live-Nachricht: Dailies, Routen, Ekto, Statistik, Herstellung.

  Liefert (embeds, {dateiname: png}). Discord erlaubt 10 Embeds.
  """
  bilder = {}
  embeds = [daily.baue_embed()] if daily else []
  routen, haendler = zeichne_routen(ergebnisse, preise)
  embeds += bild_embeds(
      baue_uebersicht(ergebnisse, stand, preise, bool(routen)),
      "routen", routen, bilder)
  if haendler:
    embeds += bild_embeds(
        {"title": "🪙 Händlerpreise", "color": 0xF0B232,
         "footer": {"text": "Gelb = EK (kaufen) · Grün = VK (verkaufen)"}},
        "preise", haendler, bilder)
  embeds.append(baue_ecto_embed(preise))
  if HINTERGRUND["statistik"]:
    kurven, gewinne = HINTERGRUND["grafik"] or ([], [])
    embeds += bild_embeds(
        baue_statistik_embed(HINTERGRUND["statistik"], bool(kurven)),
        "statistik", kurven, bilder)
    if gewinne:
      embeds += bild_embeds(baue_gewinn_embed(), "gewinn", gewinne, bilder)
  liste = herstellung_auswertung(preise)
  pngs = zeichne_herstellung(liste)
  embeds += bild_embeds(baue_herstellung_embed(preise, liste, bool(pngs)),
                        "herstellung", pngs, bilder)
  return embeds, bilder


def starten():
  print("GW-Salvage-Tracker gestartet...")
  for name in routen_materialien(ROUTEN):
    if name not in MATERIALIEN:
      raise SystemExit(f"Unbekanntes Material in ROUTEN: {name}")
  nachricht_id = lade_nachricht_id()
  threading.Thread(target=hintergrund_schleife, daemon=True).start()
  threading.Thread(target=angebote_schleife, daemon=True).start()

  while True:
    try:
      preise, stand = hole_kamadan_preise()
      ergebnisse = berechne_routen(preise)
      print(" | ".join(
          f"{route['titel']}: {gold(r['gewinn_stack'])}/Stack"
          f" ({zahl(r['marge'], 1)} %)"
          for route, r in ergebnisse
      ))

      embeds, bilder = baue_nachricht(ergebnisse, stand, preise)
      nachricht_id = aktualisiere_discord(embeds, nachricht_id, bilder)

    except Exception as e:
      print(f"Fehler: {e}")

    time.sleep(PRUEF_INTERVALL)


if __name__ == "__main__":
  import sys

  if "--preise" in sys.argv:
    zeige_preise()
  elif "--routen" in sys.argv:
    zeige_routen()
  elif "--statistik" in sys.argv:
    zeige_statistik()
  elif "--herstellung" in sys.argv:
    zeige_herstellung()
  elif "--angebote" in sys.argv:
    zeige_angebote()
  else:
    starten()
