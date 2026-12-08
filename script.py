import os
import time
from datetime import datetime, timezone

import requests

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
HOCHRECHNUNG_STACKS = [1, 5, 10]  # Gewinn für so viele Stacks hochrechnen

PRUEF_INTERVALL = int(os.environ.get("PRUEF_INTERVALL", "60"))  # Sekunden

# Hier merkt sich das Script, welche Discord-Nachricht es bearbeitet
NACHRICHT_ID_DATEI = os.environ.get(
    "NACHRICHT_ID_DATEI", "/app/data/discord_message_id"
)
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

# Routen, die überwacht werden. Faktor = so viele "ein" braucht man für
# 10 Stück "aus". Neue Route = neue Zeile; Namen siehe MATERIALIEN oben.
ROUTEN = [
    # (Titel,             ein,             aus,           Faktor)
    ("Leinen → Fasern", "Bolt of Linen", "Plant Fiber", 2.8571),
    ("Stahl → Eisen", "Steel Ingot", "Iron Ingot", 2.22),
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
  """Rechnet eine Salvage-Route pro Stück und pro Stack durch."""
  _, ein, aus, faktor = route
  ek = preise[ein]["buy"] / einheit(ein)  # Gold pro Stück Einkauf
  vk = preise[aus]["sell"] / einheit(aus)  # Gold pro Stück Verkauf
  ertrag_pro_stueck = 10 / faktor  # Verkaufs-Material pro Einkaufs-Material

  kosten_stack = ek * STACK
  ertrag_menge = STACK * ertrag_pro_stueck
  erloes_stack = ertrag_menge * vk
  gewinn_stack = erloes_stack - kosten_stack

  return {
      "ek_roh": preise[ein]["buy"],
      "vk_roh": preise[aus]["sell"],
      "kosten_stack": kosten_stack,
      "ertrag_menge": ertrag_menge,
      "ertrag_stacks": ertrag_menge / STACK,
      "erloes_stack": erloes_stack,
      "gewinn_stack": gewinn_stack,
      "marge": gewinn_stack / kosten_stack * 100 if kosten_stack else 0,
      "break_even_ek": vk * 10 / faktor,  # max. EK pro Stück ohne Verlust
      "lohnt": gewinn_stack > 0,
  }


def baue_embed(route, r, stand):
  titel, ein, aus, faktor = route
  einheit_ein = "Stück" if einheit(ein) == 1 else "10 Stück"
  einheit_aus = "Stück" if einheit(aus) == 1 else "10 Stück"

  hochrechnung = "\n".join(
      f"{n} Stack{'s' if n > 1 else ''} ({zahl(n * STACK)} {ein}):"
      f" **+{gold(r['gewinn_stack'] * n)}**"
      for n in HOCHRECHNUNG_STACKS
  )

  return {
      "title": f"💰 {titel} lohnt sich!",
      "color": 0x2ECC71,
      "fields": [
          {
              "name": "📥 Einkauf",
              "value": (
                  f"{ein}: **{gold(r['ek_roh'])}** / {einheit_ein}\n"
                  f"1 Stack ({STACK}): **{gold(r['kosten_stack'])}**"
              ),
              "inline": True,
          },
          {
              "name": "📤 Verkauf",
              "value": (
                  f"{aus}: **{gold(r['vk_roh'])}** / {einheit_aus}\n"
                  f"Ertrag: {zahl(r['ertrag_menge'])} Stück"
                  f" ({zahl(r['ertrag_stacks'], 2)} Stacks)\n"
                  f"Erlös: **{gold(r['erloes_stack'])}**"
              ),
              "inline": True,
          },
          {
              "name": "📈 Gewinn pro Stack",
              "value": (
                  f"**+{gold(r['gewinn_stack'])}**"
                  f" ({zahl(r['marge'], 1)} % Marge)"
              ),
              "inline": False,
          },
          {
              "name": "🧮 Hochgerechnet",
              "value": hochrechnung,
              "inline": False,
          },
          {
              "name": "⚖️ Break-even",
              "value": (
                  f"Lohnt sich bis zu einem EK von **{gold(r['break_even_ek'])}**"
                  f" pro {ein} (aktuell {gold(r['ek_roh'])}).\n"
                  f"Faktor {zahl(faktor, 4)} {ein} = 10 {aus}"
              ),
              "inline": False,
          },
      ],
      "footer": {
          "text": (
              "Händlerpreise Kamadan · Schätzung ohne Salvage-Kits, "
              "Händlerpreise steigen beim Großeinkauf"
          )
      },
  }


def baue_uebersicht(ergebnisse, stand):
  """Erstes Embed der Live-Nachricht: alle Routen auf einen Blick."""
  zeilen = []
  for (titel, ein, _, _), r in ergebnisse:
    symbol = "✅" if r["lohnt"] else "❌"
    zeilen.append(
        f"{symbol} **{titel}**: {'+' if r['lohnt'] else ''}"
        f"{gold(r['gewinn_stack'])} / Stack ({zahl(r['marge'], 1)} %)"
        f" · lohnt bis {gold(r['break_even_ek'])} EK"
        f" (aktuell {gold(r['ek_roh'])})"
    )
  lohnend = sum(1 for _, r in ergebnisse if r["lohnt"])
  return {
      "title": "📊 GW Salvage-Übersicht",
      "description": (
          f"**{lohnend} von {len(ergebnisse)} Routen lohnen sich gerade.**\n\n"
          + "\n".join(zeilen)
          + f"\n\nHändlerpreise von <t:{int(stand.timestamp())}:R>"
      ),
      "color": 0x2ECC71 if lohnend else 0x95A5A6,
      "footer": {"text": "Zuletzt geprüft"},
      "timestamp": datetime.now(timezone.utc).isoformat(),
  }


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


def lade_nachricht_id():
  try:
    with open(NACHRICHT_ID_DATEI) as f:
      return f.read().strip() or None
  except OSError:
    return None


def speichere_nachricht_id(nachricht_id):
  try:
    os.makedirs(os.path.dirname(NACHRICHT_ID_DATEI), exist_ok=True)
    with open(NACHRICHT_ID_DATEI, "w") as f:
      f.write(nachricht_id)
  except OSError as e:
    print(f"Warnung: Nachrichten-ID nicht gespeichert ({e})")


def aktualisiere_discord(embeds, nachricht_id):
  """Bearbeitet die Live-Nachricht; legt sie neu an, falls es keine gibt.

  Gibt die ID der Nachricht zurück.
  """
  # Discord: max. 10 Embeds und 6000 Zeichen Embed-Text pro Nachricht.
  # Notfalls fallen hinten Detail-Embeds weg (die Übersicht bleibt).
  embeds = embeds[:10]
  while len(embeds) > 2 and embed_laenge(embeds) > 5800:
    embeds = embeds[:-1]
  daten = {"content": "", "embeds": embeds}
  if nachricht_id:
    antwort = requests.patch(
        f"{webhook_basis()}/messages/{nachricht_id}", json=daten, timeout=10
    )
    if antwort.status_code != 404:  # 404 = Nachricht wurde gelöscht
      antwort.raise_for_status()
      return nachricht_id
    print("Alte Discord-Nachricht nicht mehr da, lege eine neue an.")

  antwort = requests.post(
      f"{webhook_basis()}?wait=true", json=daten, timeout=10
  )
  antwort.raise_for_status()
  nachricht_id = antwort.json()["id"]
  speichere_nachricht_id(nachricht_id)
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
  """Alle Routen nach Gewinn pro Stack sortiert (Aufruf: script.py --routen)."""
  preise, stand = hole_kamadan_preise()
  print(f"Händlerpreise Kamadan, Stand {stand:%d.%m.%Y %H:%M} UTC")
  print(f"{'Route':<24}{'Kosten/Stack':>14}{'Erlös/Stack':>14}"
        f"{'Gewinn/Stack':>15}{'Marge':>9}{'Break-even EK':>15}")
  ergebnisse = sorted(
      ((route, berechne(route, preise)) for route in ROUTEN),
      key=lambda x: x[1]["gewinn_stack"],
      reverse=True,
  )
  for route, r in ergebnisse:
    print(f"{route[0]:<24}{gold(r['kosten_stack']):>14}"
          f"{gold(r['erloes_stack']):>14}{gold(r['gewinn_stack']):>15}"
          f"{zahl(r['marge'], 1) + ' %':>9}{gold(r['break_even_ek']):>15}")


def starten():
  print("GW-Salvage-Tracker gestartet...")
  for _, ein, aus, _ in ROUTEN:
    for name in (ein, aus):
      if name not in MATERIALIEN:
        raise SystemExit(f"Unbekanntes Material in ROUTEN: {name}")
  nachricht_id = lade_nachricht_id()

  while True:
    try:
      preise, stand = hole_kamadan_preise()
      ergebnisse = sorted(
          ((route, berechne(route, preise)) for route in ROUTEN),
          key=lambda x: x[1]["gewinn_stack"],
          reverse=True,
      )
      print(" | ".join(
          f"{route[0]}: {gold(r['gewinn_stack'])}/Stack"
          f" ({zahl(r['marge'], 1)} %)"
          for route, r in ergebnisse
      ))

      # Eine Live-Nachricht: Dailies, Übersicht, Details zu lohnenden Routen
      embeds = [daily.baue_embed()] if daily else []
      embeds.append(baue_uebersicht(ergebnisse, stand))
      embeds += [baue_embed(route, r, stand) for route, r in ergebnisse
                 if r["lohnt"]]
      nachricht_id = aktualisiere_discord(embeds, nachricht_id)

    except Exception as e:
      print(f"Fehler: {e}")

    time.sleep(PRUEF_INTERVALL)


if __name__ == "__main__":
  import sys

  if "--preise" in sys.argv:
    zeige_preise()
  elif "--routen" in sys.argv:
    zeige_routen()
  else:
    starten()
