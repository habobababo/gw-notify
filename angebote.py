"""Teure Angebote aus dem Kamadan-Handelschat.

Liest alle WTS-Nachrichten der letzten ANGEBOT_STUNDEN Stunden mit, zieht
Item und Preis aus dem Freitext und behält alles, was pro Stück mehr als
MIN_EKTOS Ektos kostet. Stapelware (Corn, Cupcakes ...) und Dienste (Runs,
Missionen) fallen heraus.
"""

import json
import os
import re
import statistics as st
import time

import bild
import herstellung
import statistik
import waffen

# --- KONFIGURATION ---
MIN_EKTOS = float(os.environ.get("ANGEBOT_MIN_EKTOS", "10"))
ANGEBOT_STUNDEN = float(os.environ.get("ANGEBOT_STUNDEN", "6"))
ARMBRACE_EKTOS = 25  # Ersatzwert, falls im Chat kein Kurs steht
MAX_SEITEN = 80  # Obergrenze pro Abruf (à 25 Nachrichten)
MAX_ZEILEN = int(os.environ.get("ANGEBOT_ZEILEN", "15"))  # je Gruppe
MAX_ZEICHEN = 2700  # je Gruppe; Discord erlaubt 6000 pro Nachricht

# Wird nur im Stapel gehandelt oder ist kein Item: nie pro Stück teuer
AUSSCHLUSS = re.compile(
    r"\b(?:corns?|apples?|cupcakes?|war\s*supp\w*|pies?|p?cookies|clovers?"
    r"|eggs|honeycombs?|lunars?|fortunes?|eggnogs?|ciders?|cakes?|d-cakes"
    r"|candy\s?canes?\w*|(?:cc|cane)\s?shards?|ccshards?|shards|cons|consets?"
    r"|lockpicks?|z\s?keys?|zcoins?|zaishen\s+coins?|gott|gifts?|rez|res"
    r"|scrolls?|kabobs?|soups?|salads?|strongboxe?s?|stronboxes|heroboxe?s?"
    r"|ghastly\S*|gaki|carvings?|tengus?|seals|birds?\S*\s+eyes?|rations?"
    r"|points?|party|sweet|alcohol|drunk|unids?|dust|frosty|yuletide"
    r"|summoners?|spooky|ghosts|beacons?|bus|bu\S?s|rezz"
    r"|missions?|quests?|vanquish\w*|dungeons?|runs?|tours?|furnace|duncan"
    r"|mallyx|deep|title|fow\s+armor|fow\s+urgoz)\b", re.I)
# Armbraces und Ektos sind Währung, kein Angebot
WAEHRUNG = re.compile(
    r"^(?:\W|\d|x\b|christmas|special)*(?:arms?|armbraces?|ambraces?|ectos?"
    r"|plat)\b(?:\W|special|christmas|x?\d)*$", re.I)
WAFFE = re.compile(
    r"\b(?:r|q|req)\.?\s?\d{1,2}\b|15\^50|\b(?:swords?|blades?|axes?|hammers?"
    r"|bows?|\w+bows?|daggers?|scythes?|spears?|staffs?|wands?|shields?"
    r"|bucklers?|defender|aegis|foci|focus|scepters?|weapons?|korambits|fangs"
    r"|edge|froggy|frog|dsr|vs|bds|cc|fds|eblade|es|compass|felblade"
    r"|silverwing|chrysocola)\b", re.I)
AUFSATZ = re.compile(
    r"\b(?:grips?|haft|wrap\w*|wrapp|spearhead|bowstring|tangs?|pommel"
    r"|hilt|inscriptions?|mods?|snathe|head|upgrades?|sr\s?5|\+5\s?sr)\b",
    re.I)

PREIS = re.compile(
    r"(?<![\w.,^+:/-])(\d+(?:[.,]\d+)?)\s*"
    r"(armbraces?|arms?|a|ectos?|e|plat|k)(?=ea\b|(?![a-z]))", re.I)
JE = re.compile(r"^\s*[/|]?\s*(?:ea|each|e|per\s+piece)\b", re.I)
JE_STAPEL = re.compile(
    r"^\s*(?:/|\||a\b|per\b|each\b)*\s*(?:stacks?|stx|stk|st|s)\b", re.I)
JE_MENGE = re.compile(r"^\s*/\s*(\d+)")
STAPEL = re.compile(r"\b(?:stacks?|stx|stk)\b", re.I)
MENGE_NACH = re.compile(
    r"(?<![\w+^.%-])(\d+)\s*(?:x|=|:|/|for|-|\s)*\s*$", re.I)
MENGE_VOR = re.compile(r"^\W*(?:(\d+)\s*x?|x\s*(\d+))\s+(?=\D)", re.I)
TRENNER = re.compile(
    r"\|+|//+|~+|;(?!\w)|•|\.{3,}|\*(?!\d)"
    r"|(?<!\d)\^|\^(?!\d)"
    r"|\s/\s(?=\s*[a-z])|,(?=\s*[a-z])|\s-+\s(?=\s*[a-z])"
    r"|(?<=\d[ae])/(?=[a-z]{3})(?!st|each|per)|(?=\bwt[sbt]\b)", re.I)
DIENST = re.compile(r"\bwts\W*(?:missions?|quests?|runs?|tours?)\b", re.I)
FUELL = re.compile(
    r"^(?:\W|\b(?:wts|for|or|and|to|only|now|at|each|ea|the|x\d*|\d+x|pm"
    r"|open|trade|selling)\b)+", re.I)
# ---------------------


def _seite(teil, bisher):
  m = re.match(r"\W*wt([sbt])\b", teil, re.I)
  return m.group(1).lower() if m else bisher


def lies_angebote(nachricht):
  """Findet [(item, betrag, waehrung, stueck)] in einer WTS-Nachricht.

  waehrung ist "a" (Armbrace), "e" (Ekto) oder "k" (Platin); betrag gilt
  für stueck Stück.
  """
  text = nachricht.replace("_", " ")
  funde, seite = [], None
  if DIENST.search(text):  # "WTS Missions: A ^ B ^ C 3a/ea"
    return []
  for teil in TRENNER.split(text):
    seite = _seite(teil, seite)
    if seite != "s":
      continue
    anfang = 0
    for p in PREIS.finditer(teil):
      name, rest = teil[anfang:p.start()], teil[p.end():]
      anfang = p.end()
      name = re.sub(r"^\W*wts\b\W*", "", name, flags=re.I)
      # Reste des vorigen Preises ("/ea", "each", "or")
      if funde:
        name = re.sub(r"^\s*/?\s*(?:ea|each|e|stk|stack)\b", "", name,
                      flags=re.I)

      menge, stapel = 1, bool(STAPEL.search(name))
      m = MENGE_NACH.search(name)
      if m and int(m.group(1)) > 0:
        menge, name = int(m.group(1)), name[:m.start()]
      else:
        m = MENGE_VOR.match(name)
        if m:
          menge = int(m.group(1) or m.group(2)) or 1
          name = name[m.end():]
      if stapel:
        menge *= herstellung.STACK
      if JE_STAPEL.match(rest):
        menge = herstellung.STACK
      elif JE_MENGE.match(rest):
        menge = int(JE_MENGE.match(rest).group(1)) or 1
      elif JE.match(rest):
        menge = herstellung.STACK if stapel else 1

      name = re.sub(r"\s+", " ", FUELL.sub("", name))
      name = re.sub(r"(?:\s*(?:=>|[=:\-(\[@,.]|\b(?:for|at|or|x\d+)\b))+\s*$", "",
                    name, flags=re.I).strip()
      if not re.search(r"[^\W\d]{2}", name):
        continue
      einheit = p.group(2).lower()
      einheit = "k" if einheit in ("k", "plat") else einheit[0]
      funde.append((name, float(p.group(1).replace(",", ".")), einheit,
                    menge))
  return funde


def armbrace_kurs(nachrichten):
  """Ektos pro Armbrace: Median der WTS-Angebote im Chat."""
  werte = {}
  for n in nachrichten:
    for name, betrag, einheit, menge in lies_angebote(n["m"]):
      if (einheit == "e" and re.search(r"\b(?:arms?|a[r]?mbraces?)\b", name,
                                       re.I) and WAEHRUNG.match(name)):
        wert = betrag / menge
        if 10 <= wert <= 60:
          werte[n["s"]] = wert
  return st.median(werte.values()) if len(werte) >= 2 else ARMBRACE_EKTOS


def teure_angebote(nachrichten, ecto_gold):
  """Angebote über MIN_EKTOS pro Stück, teuerstes zuerst.

  Bietet ein Spieler dasselbe Item mehrfach an, zählt die neueste Nachricht.
  Gleiches Item zum gleichen Preis von mehreren Spielern wird eine Zeile.
  Liefert (liste, armbrace_kurs).
  """
  kurs = armbrace_kurs(nachrichten)
  faktor = {"a": kurs, "e": 1, "k": 1000 / ecto_gold}
  neueste = {}
  for n in sorted(nachrichten, key=lambda n: -int(n["t"])):
    for name, betrag, einheit, menge in lies_angebote(n["m"]):
      if AUSSCHLUSS.search(name) or WAEHRUNG.match(name):
        continue
      schluessel = (n["s"], re.sub(r"\W", "", name.lower()))
      if schluessel in neueste:
        continue
      neueste[schluessel] = {
          "item": name, "ektos": betrag * faktor[einheit] / menge,
          "betrag": betrag / menge, "einheit": einheit,
          "spieler": n["s"], "zeit": int(n["t"]) // 1000,
          "waffe": bool(WAFFE.search(name)) and not AUFSATZ.search(name),
      }
  gleich = {}
  for (_, item), x in neueste.items():
    if x["ektos"] <= MIN_EKTOS:
      continue
    erster = gleich.setdefault((item, round(x["ektos"], 1)), x)
    if erster is not x:
      erster["weitere"] = erster.get("weitere", 0) + 1
  liste = list(gleich.values())
  liste.sort(key=lambda x: (-x["ektos"], -x["zeit"]))
  return liste, kurs


# ---------------------------------------------------------------- Abruf

def _pfad(ordner):
  return os.path.join(ordner, "angebote.json")


def lade(ordner):
  try:
    with open(_pfad(ordner)) as f:
      return json.load(f)
  except (OSError, ValueError):
    return None


def aktualisiere(ordner, alt):
  """Holt neue WTS-Nachrichten und gibt {"stand", "nachrichten"} zurück."""
  jetzt = time.time()
  grenze = (jetzt - ANGEBOT_STUNDEN * 3600) * 1000
  alle = {(n["t"], n["s"]): n for n in (alt or {}).get("nachrichten", [])
          if int(n["t"]) >= grenze}
  bekannt = max((int(t) for t, _ in alle), default=0)
  vor = None
  for _ in range(MAX_SEITEN):
    seite = herstellung._hole_seite("wts", vor)
    for n in seite:
      if int(n["t"]) >= grenze:
        alle[(n["t"], n["s"])] = {k: n[k] for k in ("t", "s", "m")}
    if len(seite) < 25:
      break
    aeltester = min(int(n["t"]) for n in seite)
    if aeltester < grenze or aeltester <= bekannt or aeltester == vor:
      break
    vor = aeltester
  daten = {"stand": jetzt, "nachrichten": list(alle.values())}
  try:
    os.makedirs(ordner, exist_ok=True)
    with open(_pfad(ordner), "w") as f:
      json.dump(daten, f)
  except OSError as e:
    print(f"Warnung: Angebote nicht gespeichert ({e})")
  return daten


# ---------------------------------------------------------------- Beitrag

def _zahl(wert):
  s = f"{wert:.1f}" if wert < 10 else f"{wert:.0f}"
  return s.removesuffix(".0").replace(".", ",")


def _sauber(text):
  return re.sub(r"([\\*_~`|<>\[\]])", r"\\\1", text)


def zeile(x):
  """`  60e` Item · Spieler 15:46 – der Preis steht in fester Breite."""
  item = x["item"] if len(x["item"]) <= 45 else x["item"][:44].rstrip() + "…"
  weitere = f" +{x['weitere']}" if x.get("weitere") else ""
  return (f"`{_preis(x):>5}` **{_sauber(item)}** · {_sauber(x['spieler'])}{weitere}"
          f" <t:{x['zeit']}:t>")


def _preis(x):
  return f"{_zahl(x['betrag'])}{x['einheit']}"


def _textliste(xs):
  zeilen, laenge = [], 0
  for x in xs[:MAX_ZEILEN]:
    z = zeile(x)
    if laenge + len(z) + 1 > MAX_ZEICHEN:
      break
    zeilen.append(z)
    laenge += len(z) + 1
  if len(zeilen) < len(xs):
    zeilen.append(f"-# … und {len(xs) - len(zeilen)} günstigere")
  return "\n".join(zeilen)


def _waffen_embeds(xs, ordner, bilder):
  """Waffen als Bild mit Icons; die Spielernamen zusätzlich als Text, damit
  man sie kopieren kann."""
  farbe, titel = 0x9B59B6, f"⚔️ Waffen & Schilde ({len(xs)})"
  gezeigt = xs[:min(MAX_ZEILEN, 5 * bild.ANGEBOTE_JE_BILD)]
  pngs = bild.angebote([{
      "nr": i, "datei": waffen.bild_datei(x["item"], ordner),
      "preis": _preis(x), "item": x["item"],
      "spieler": x["spieler"]
                 + (f"  +{x['weitere']}" if x.get("weitere") else ""),
      "zeit": statistik.uhrzeit(x["zeit"]),
  } for i, x in enumerate(gezeigt, 1)])
  if not pngs:
    return [{"title": titel, "description": _textliste(xs), "color": farbe}]
  embeds = []
  for i, png in enumerate(pngs):
    start = i * bild.ANGEBOTE_JE_BILD
    teil = gezeigt[start:start + bild.ANGEBOTE_JE_BILD]
    datei = f"waffen{i + 1}.png"
    bilder[datei] = png
    embeds.append({
        "color": farbe, "image": {"url": f"attachment://{datei}"},
        "description": "-# " + " · ".join(
            f"{n} {_sauber(x['spieler'])}"
            for n, x in enumerate(teil, start + 1)),
    })
  embeds[0]["title"] = titel
  if len(gezeigt) < len(xs):
    embeds[-1]["footer"] = {
        "text": f"… und {len(xs) - len(gezeigt)} günstigere"}
  return embeds


def baue_embeds(daten, ecto_gold, ordner):
  """(Embeds, {dateiname: png}) für den eigenen Angebots-Beitrag."""
  liste, kurs = teure_angebote(daten["nachrichten"], ecto_gold)
  kopf = (f"Kamadan-Chat, letzte {_zahl(ANGEBOT_STUNDEN)} h"
          f" · 1 Armbrace ≈ {_zahl(kurs)}e"
          f" · <t:{int(daten['stand'])}:R>")
  embeds = [{"title": f"💎 Angebote über {_zahl(MIN_EKTOS)} Ektos",
             "description": kopf, "color": 0x9B59B6}]
  bilder = {}
  waffenliste = [x for x in liste if x["waffe"]]
  andere = [x for x in liste if not x["waffe"]]
  if waffenliste:
    embeds += _waffen_embeds(waffenliste, ordner, bilder)
  if andere:
    embeds.append({"title": f"📦 Andere Items ({len(andere)})",
                   "description": _textliste(andere), "color": 0x9B59B6})
  if not liste:
    embeds[0]["description"] += "\n\nGerade keine passenden Angebote."
  return embeds, bilder
