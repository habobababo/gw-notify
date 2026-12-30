"""Findet zu einem Waffennamen aus dem Handelschat das passende Icon.

Die Namen stehen in waffen.json. Die Bilder (64x64) liegen im GitHub-Projekt
Eta92/GW-Market; geladen wird nur, was gerade angeboten wird, und dann in
data/waffen/ behalten.
"""

import difflib
import json
import os
import re
import urllib.parse

import requests

# Fester Stand, damit sich dort nichts unter uns ändert
BILD_URL = ("https://raw.githubusercontent.com/Eta92/GW-Market/"
            "9f84070e1e074e07bebf02f221a14f71cdb163df/assets/items/{pfad}.png")

# Abkürzungen aus dem Chat, als ganzes Wort
ABKUERZUNG = {
    "bds": "bone dragon staff",
    "cc": "celestial compass",
    "dsr": "dhuum soul reaper",
    "eblade": "eternal blade",
    "fds": "fiery dragon sword",
    "froggy": "frog scepter",
    "frog": "frog scepter",
    "frogy": "frog scepter",
    "ids": "icy dragon sword",
    "obby": "obsidian",
    "opp": "oppressor",
    "torm": "tormented",
    "vds": "vampiric dragon sword",
    "volti": "voltaic spear",
    "volty": "voltaic spear",
    "vs": "voltaic spear",
    "wg": "wintergreen",
}
# Waffenart -> Bild, wenn der Skin nicht erkannt wird
ARTEN = {
    "axe": "Axe", "bow": "Bow", "flatbow": "Bow", "hornbow": "Bow",
    "longbow": "Bow", "shortbow": "Bow", "recurve": "Bow",
    "dagger": "Dagger", "focus": "Focus", "foci": "Focus",
    "hammer": "Hammer", "maul": "Hammer", "scythe": "Scythe",
    "shield": "Shield", "aegis": "Shield", "defender": "Shield",
    "buckler": "Shield", "spear": "Spear", "staff": "Staff",
    "stave": "Staff", "sword": "Sword", "blade": "Sword",
    "wand": "Wand", "scepter": "Wand", "rod": "Wand",
}
EGAL = {"of", "the", "and", "a", "to", "any", "rare"}


def _woerter(text):
  """"Oppressor's Daggers" -> ["oppressor", "dagger"]."""
  text = re.sub(r"['’`]s\b", "", text.lower()).replace("'", "")
  woerter = []
  for w in re.findall(r"[a-z]+", text):
    for teil in ABKUERZUNG.get(w, w).split():
      woerter.append(teil[:-1] if len(teil) > 3 and teil.endswith("s")
                     and not teil.endswith("us") and teil != "aegis"
                     else teil)
  return woerter


def _lade_liste():
  datei = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "waffen.json")
  with open(datei) as f:
    ordner = json.load(f)
  liste = []
  for name, dateien in ordner.items():
    for d in dateien:
      woerter = set(_woerter(re.sub(r"\(.*?\)", "", d.replace("_", " "))))
      woerter -= EGAL
      liste.append((f"{name}/{d}", woerter - ARTEN.keys(),
                    woerter & ARTEN.keys()))
  return liste


LISTE = _lade_liste()
_gemerkt = {}


def _enthalten(wort, text):
  """Kommt das Wort im Text vor? Lange Wörter dürfen Tippfehler haben."""
  return wort in text or (len(wort) >= 6 and any(
      len(t) >= 6 and difflib.SequenceMatcher(None, wort, t).ratio() >= 0.85
      for t in text))


def finde(item):
  """Pfad des Icons zu einem Item-Text aus dem Chat, sonst None."""
  if item in _gemerkt:
    return _gemerkt[item]
  text = set(_woerter(item))
  arten = {ARTEN[w] for w in text & ARTEN.keys()}
  klein = item.lower()
  bester, punkte = None, 0
  for pfad, skin, art in LISTE:
    if not skin or not all(_enthalten(w, text) for w in skin):
      continue
    p = 10 * sum(map(len, skin)) + 8 * len(art & text) - len(art - text)
    if arten and art and not arten & {ARTEN[w] for w in art}:
      p -= 40  # "Eternal Shield" ist nicht "Eternal Blade"
    name = pfad.split("/")[1].replace("_", " ").lower()
    if name in klein:  # wörtlich: "Glacial Blades" vor "Glacial Blade"
      p += 1 + len(name) / 100
    if p > punkte:
      bester, punkte = pfad, p
  if not bester and arten:
    bester = f"weapon/Any_Rare_{sorted(arten)[0]}"
  if len(_gemerkt) > 2000:
    _gemerkt.clear()
  _gemerkt[item] = bester
  return bester


_fehlt = set()


def bild_datei(item, daten_ordner):
  """Lokaler Dateipfad des Icons; lädt es beim ersten Mal. Sonst None."""
  pfad = finde(item)
  if not pfad or pfad in _fehlt:
    return None
  ziel = os.path.join(daten_ordner, "waffen", pfad.split("/")[1] + ".png")
  if os.path.exists(ziel):
    return ziel
  try:
    antwort = requests.get(BILD_URL.format(pfad=urllib.parse.quote(pfad)),
                           headers={"User-Agent": "gw-notify"}, timeout=10)
    if antwort.status_code == 404:
      _fehlt.add(pfad)
    antwort.raise_for_status()
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    with open(ziel + ".tmp", "wb") as f:
      f.write(antwort.content)
    os.replace(ziel + ".tmp", ziel)
    return ziel
  except (requests.RequestException, OSError) as e:
    print(f"Warnung: Icon {pfad} nicht geladen ({e})")
    return None
