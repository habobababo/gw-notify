import os
import time
from datetime import datetime, timezone

import requests

# --- KONFIGURATION ---
DISCORD_WEBHOOK_URL = os.environ.get(
    "DISCORD_WEBHOOK_URL", "DEINE_DISCORD_WEBHOOK_URL_HIER"
)
API_URL = "https://kamadan.gwtoolbox.com/trader_quotes"

# Deine Umrechnungsfaktoren: so viele Einkaufs-Materialien braucht man für
# 10 Stück des Verkaufs-Materials (Leinen -> Fasern, Stahl -> Eisen)
FAKTOR_LEINEN = 2.8571
FAKTOR_STAHL = 2.22

STACK = 250  # Stück pro Stack
HOCHRECHNUNG_STACKS = [1, 5, 10]  # Gewinn für so viele Stacks hochrechnen

PRUEF_INTERVALL = int(os.environ.get("PRUEF_INTERVALL", "60"))  # Sekunden
# ---------------------

# Schlüssel in der Trader-API: "0b" (Typ Material) + Model-ID als Hex
ITEM_IDS = {
    "Bolt of Linen": "0b039e",  # 926, Preis pro Stück
    "Plant Fiber": "0b03a6",  # 934, Preis pro 10 Stück
    "Iron Ingot": "0b03b4",  # 948, Preis pro 10 Stück
    "Steel Ingot": "0b03b5",  # 949, Preis pro Stück
}

# Seltene Materialien kosten beim Händler pro Stück, gewöhnliche pro 10 Stück
PREIS_EINHEIT = {
    "Bolt of Linen": 1,
    "Steel Ingot": 1,
    "Plant Fiber": 10,
    "Iron Ingot": 10,
}

ROUTEN = [
    {
        "key": "leinen",
        "titel": "Leinen → Fasern",
        "ein": "Bolt of Linen",
        "aus": "Plant Fiber",
        "faktor": FAKTOR_LEINEN,
    },
    {
        "key": "stahl",
        "titel": "Stahl → Eisen",
        "ein": "Steel Ingot",
        "aus": "Iron Ingot",
        "faktor": FAKTOR_STAHL,
    },
]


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
  for name, item_id in ITEM_IDS.items():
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
  ein, aus, faktor = route["ein"], route["aus"], route["faktor"]
  ek = preise[ein]["buy"] / PREIS_EINHEIT[ein]  # Gold pro Stück Einkauf
  vk = preise[aus]["sell"] / PREIS_EINHEIT[aus]  # Gold pro Stück Verkauf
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
  ein, aus = route["ein"], route["aus"]
  einheit_ein = "Stück" if PREIS_EINHEIT[ein] == 1 else "10 Stück"
  einheit_aus = "Stück" if PREIS_EINHEIT[aus] == 1 else "10 Stück"

  hochrechnung = "\n".join(
      f"{n} Stack{'s' if n > 1 else ''} ({zahl(n * STACK)} {ein}):"
      f" **+{gold(r['gewinn_stack'] * n)}**"
      for n in HOCHRECHNUNG_STACKS
  )

  return {
      "title": f"💰 {route['titel']} lohnt sich!",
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
                  f"Faktor {zahl(route['faktor'], 4)} {ein} = 10 {aus}"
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
      "timestamp": stand.isoformat(),
  }


def sende_discord(embeds):
  daten = {"content": "**GW Salvage-Gewinn-Alert!**", "embeds": embeds}
  antwort = requests.post(DISCORD_WEBHOOK_URL, json=daten, timeout=10)
  antwort.raise_for_status()


def starten():
  print("Dynamischer Gewinn-Tracker gestartet...")
  alert_aktiv = {route["key"]: False for route in ROUTEN}

  while True:
    try:
      preise, stand = hole_kamadan_preise()
      embeds = []
      log = []

      for route in ROUTEN:
        r = berechne(route, preise)
        log.append(
            f"{route['titel']}: {gold(r['gewinn_stack'])}/Stack"
            f" ({zahl(r['marge'], 1)} %)"
        )

        if r["lohnt"]:
          if not alert_aktiv[route["key"]]:
            embeds.append(baue_embed(route, r, stand))
            alert_aktiv[route["key"]] = True
        else:
          alert_aktiv[route["key"]] = False

      print(" | ".join(log))

      if embeds:
        sende_discord(embeds)
        print("-> Gewinn-Alert an Discord gesendet!")

    except Exception as e:
      print(f"Fehler: {e}")

    time.sleep(PRUEF_INTERVALL)


if __name__ == "__main__":
  starten()
