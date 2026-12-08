import os
import time
import requests

# --- KONFIGURATION ---
DISCORD_WEBHOOK_URL = os.environ.get(
    "DISCORD_WEBHOOK_URL", "DEINE_DISCORD_WEBHOOK_URL_HIER"
)
API_URL = "https://gwtoolbox.com"

# Deine Umrechnungsfaktoren
FAKTOR_LEINEN = 2.8571
FAKTOR_STAHL = 2.22

PRUEF_INTERVALL = int(os.environ.get("PRUEF_INTERVALL", "60"))  # Sekunden
# ---------------------


def sende_discord_alert(nachricht):
  daten = {"content": f"💰 **GW Salvage-Gewinn-Alert!** 💰\n{nachricht}"}
  requests.post(DISCORD_WEBHOOK_URL, json=daten, timeout=10)


def hole_kamadan_preise():
  headers = {"User-Agent": "Mozilla/5.0"}
  antwort = requests.get(API_URL, headers=headers, timeout=10)
  antwort.raise_for_status()
  daten = antwort.json()

  preise = {
      "Steel Ingot": {},
      "Bolt of Linen": {},
      "Iron Ingot": {},
      "Plant Fiber": {},
  }

  if isinstance(daten, dict) and "buy" in daten:
    for item in daten.get("buy", []):
      if item.get("name") in preise:
        preise[item["name"]]["buy"] = item.get("price")
    for item in daten.get("sell", []):
      if item.get("name") in preise:
        preise[item["name"]]["sell"] = item.get("price")
  else:
    eintraege = daten.values() if isinstance(daten, dict) else daten
    for item in eintraege:
      name = item.get("name", "")
      if name in preise:
        preise[name] = item

  return preise


def starten():
  print("Dynamischer Gewinn-Tracker gestartet...")
  alert_leinen_aktiv = False
  alert_stahl_aktiv = False

  while True:
    try:
      preise = hole_kamadan_preise()

      ek_leinen = preise["Bolt of Linen"]["buy"]
      vk_fibre = preise["Plant Fiber"]["sell"]  # Preis pro 10er-Stack
      ek_stahl = preise["Steel Ingot"]["buy"]
      vk_iron = preise["Iron Ingot"]["sell"]  # Preis pro 10er-Stack

      # Deine Berechnungen durchführen
      kosten_leinen_umgerechnet = round(ek_leinen * FAKTOR_LEINEN, 2)
      kosten_stahl_umgerechnet = round(ek_stahl * FAKTOR_STAHL, 2)

      print(
          f"Leinen-Check: {kosten_leinen_umgerechnet}g vs. Fibre VK"
          f" {vk_fibre}g | Stahl-Check: {kosten_stahl_umgerechnet}g vs. Iron VK"
          f" {vk_iron}g"
      )

      nachrichten = []

      # Bedingung 1: EK Leinen * 2,8571 < VK Fasern (10er-Stack)
      if kosten_leinen_umgerechnet < vk_fibre:
        if not alert_leinen_aktiv:
          gewinn_leinen = round(vk_fibre - kosten_leinen_umgerechnet, 2)
          nachrichten.append(
              f"• **Leinen -> Fasern lohnt sich!**\n  EK Leinen ({ek_leinen}g) ×"
              f" {FAKTOR_LEINEN} = **{kosten_leinen_umgerechnet}g** < VK Fasern"
              f" (**{vk_fibre}g**)\n  Rechnerischer Vorteil:"
              f" **+{gewinn_leinen}g**"
          )
          alert_leinen_aktiv = True
      else:
        alert_leinen_aktiv = False

      # Bedingung 2: EK Stahl * 2,22 < VK Eisen (10er-Stack)
      if kosten_stahl_umgerechnet < vk_iron:
        if not alert_stahl_aktiv:
          gewinn_stahl = round(vk_iron - kosten_stahl_umgerechnet, 2)
          nachrichten.append(
              f"• **Stahl -> Eisen lohnt sich!**\n  EK Stahl ({ek_stahl}g) ×"
              f" {FAKTOR_STAHL} = **{kosten_stahl_umgerechnet}g** < VK Eisen"
              f" (**{vk_iron}g**)\n  Rechnerischer Vorteil:"
              f" **+{gewinn_stahl}g**"
          )
          alert_stahl_aktiv = True
      else:
        alert_stahl_aktiv = False

      if nachrichten:
        sende_discord_alert("\n\n".join(nachrichten))
        print("-> Gewinn-Alert an Discord gesendet!")

    except Exception as e:
      print(f"Fehler beim Abrufen: {e}")

    time.sleep(PRUEF_INTERVALL)


if __name__ == "__main__":
  starten()
