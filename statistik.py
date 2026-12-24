"""Langzeit-Statistik und Verkaufs-Prognose für Händlerpreise in Kamadan.

Die Preis-Historie kommt von kamadan.gwtoolbox.com/pricing_history und wird
in data/historie/ zwischengespeichert. Bei jeder Aktualisierung werden nur die
neuen Einträge nachgeladen.

Prognose: Aus den letzten PROFIL_TAGE Tagen wird berechnet, um wie viel Prozent
der Preis je nach Uhrzeit und Wochentag typischerweise vom Wochenschnitt
abweicht. Daraus ergibt sich der beste Zeitpunkt zum Verkaufen (bzw. Einkaufen).
Das ist ein statistisches Muster, keine Garantie.
"""

import bisect
import io
import json
import math
import os
import statistics as st
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

try:
  from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
  ZoneInfo = None

# --- KONFIGURATION ---
HISTORIE_URL = "https://kamadan.gwtoolbox.com/pricing_history/{key}/{von}/{bis}"
ZEITZONE = os.environ.get("ZEITZONE", "Europe/Berlin")
PROFIL_TAGE = 60  # so viele Tage fließen in das Uhrzeit-/Wochentag-Muster ein
ANFRAGE_PAUSE = 7  # Sekunden zwischen Anfragen (API-Limit: 5 pro 30 s)
MUSTER_SCHWELLE = 0.03  # unter 3 % Unterschied gilt als "kein deutliches Muster"
# ---------------------

WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
_letzte_anfrage = 0.0
_sperre = threading.Lock()  # mehrere Threads teilen sich das API-Limit


def _zone():
  if ZoneInfo:
    try:
      return ZoneInfo(ZEITZONE)
    except Exception:
      pass
  return timezone.utc


def hole(url, timeout=60):
  """GET an die Kamadan-API mit Pause; wartet bei 429 und versucht es neu.

  Auch herstellung.py und angebote.py fragen hierüber ab.
  """
  global _letzte_anfrage
  for versuch in range(4):
    with _sperre:
      pause = _letzte_anfrage + ANFRAGE_PAUSE - time.time()
      if pause > 0:
        time.sleep(pause)
      _letzte_anfrage = time.time()
    antwort = requests.get(url, headers={"User-Agent": "gw-notify"},
                           timeout=timeout)
    if antwort.status_code != 429 or versuch == 3:
      break
    time.sleep(30)
  antwort.raise_for_status()
  return antwort.json()


# ---------------------------------------------------------------- Historie

def lade_historie(key, ordner):
  """Liefert {"buy": [(t, p), ...], "sell": [...]} sortiert nach Zeit.

  Lädt fehlende Einträge von der API nach und speichert alles in
  ordner/historie/<key>.json.
  """
  pfad = os.path.join(ordner, "historie", f"{key}.json")
  punkte = {}
  try:
    with open(pfad) as f:
      for t, p, s in json.load(f):
        punkte[(t, s)] = p
  except (OSError, ValueError):
    pass

  von = max((t for t, _ in punkte), default=1262304000) - 3600
  bis = int(time.time())
  daten = hole(HISTORIE_URL.format(key=key, von=von, bis=bis))
  if isinstance(daten, dict):  # z. B. {"error": "Rate limit exceeded"}
    raise ValueError(daten.get("message") or daten.get("error") or daten)
  for x in daten:
    punkte[(int(x["t"]), 1 if x.get("s") else 0)] = int(x["p"])

  try:
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w") as f:
      json.dump(sorted([t, p, s] for (t, s), p in punkte.items()), f)
  except OSError as e:
    print(f"Warnung: Historie nicht gespeichert ({e})")

  ergebnis = {"buy": [], "sell": []}
  for (t, s), p in sorted(punkte.items()):
    ergebnis["sell" if s else "buy"].append((t, p))
  return ergebnis


# ---------------------------------------------------------------- Kennzahlen

def _seit(reihe, tage, jetzt):
  grenze = jetzt - tage * 86400
  return [p for t, p in reihe if t >= grenze]


def muster(reihe, jetzt):
  """Uhrzeit- und Wochentag-Effekt (log-Abweichung vom Wochenschnitt).

  Liefert (stunde[24], tag[7]) oder None, wenn zu wenig Daten da sind.
  """
  zone = _zone()
  grenze = jetzt - PROFIL_TAGE * 86400
  start = next((i for i, (t, _) in enumerate(reihe) if t >= grenze), None)
  if start is None or len(reihe) - start < 24 * 7:
    return None

  # Abweichung jedes Preises vom Median der umliegenden Woche
  zeiten = [t for t, _ in reihe]
  werte = []
  for i in range(start, len(reihe)):
    t, p = reihe[i]
    lo = bisect.bisect_left(zeiten, t - 3.5 * 86400)
    hi = bisect.bisect_right(zeiten, t + 3.5 * 86400)
    m = st.median(q for _, q in reihe[lo:hi])
    if p > 0 and m > 0:
      lokal = datetime.fromtimestamp(t, zone)
      werte.append((lokal.hour, lokal.weekday(), math.log(p / m)))
  if not werte:
    return None
  mittel = sum(r for _, _, r in werte) / len(werte)
  werte = [(h, d, r - mittel) for h, d, r in werte]

  stunde, tag = [0.0] * 24, [0.0] * 7
  for _ in range(6):  # Backfitting: Stunde und Wochentag abwechselnd schätzen
    summe, anzahl = [0.0] * 24, [0] * 24
    for h, d, r in werte:
      summe[h] += r - tag[d]
      anzahl[h] += 1
    stunde = [summe[h] / anzahl[h] if anzahl[h] else 0.0 for h in range(24)]
    m = sum(stunde) / 24
    stunde = [x - m for x in stunde]
    summe, anzahl = [0.0] * 7, [0] * 7
    for h, d, r in werte:
      summe[d] += r - stunde[h]
      anzahl[d] += 1
    tag = [summe[d] / anzahl[d] if anzahl[d] else 0.0 for d in range(7)]
    m = sum(tag) / 7
    tag = [x - m for x in tag]
  return stunde, tag


def _bestes_fenster(stunde, breite=3, maximum=True):
  """Bestes zusammenhängendes Uhrzeit-Fenster (über Mitternacht hinweg)."""
  def wert(s):
    return sum(stunde[(s + i) % 24] for i in range(breite)) / breite
  start = (max if maximum else min)(range(24), key=wert)
  return start, (start + breite) % 24, wert(start)


def prognose(reihe, jetzt, maximum=True):
  """Bester Zeitpunkt zum Verkaufen (maximum=True) bzw. Einkaufen.

  Liefert ein dict mit Fenster, bestem Wochentag, nächstem Top-Zeitpunkt und
  erwartetem Preis, oder None ohne genug Daten.
  """
  m = muster(reihe, jetzt)
  if not m:
    return None
  stunde, tag = m
  zone = _zone()
  auswahl = max if maximum else min

  von, bis, fenster_eff = _bestes_fenster(stunde, maximum=maximum)
  bester_tag = auswahl(range(7), key=lambda d: tag[d])

  basis = st.median(_seit(reihe, 7, jetzt) or [reihe[-1][1]])
  start = datetime.fromtimestamp(jetzt, zone).replace(
      minute=0, second=0, microsecond=0) + timedelta(hours=1)
  kandidaten = [start + timedelta(hours=i) for i in range(7 * 24)]

  def eff(z):
    return stunde[z.hour] + tag[z.weekday()]

  naechster = auswahl(kandidaten, key=eff)
  heute = auswahl(kandidaten[:24], key=eff)
  alle = [stunde[h] + tag[d] for h in range(24) for d in range(7)]
  spanne = math.exp(max(alle)) - math.exp(min(alle))

  return {
      "fenster": (von, bis),
      "fenster_prozent": (math.exp(fenster_eff) - 1) * 100,
      "tag": WOCHENTAGE[bester_tag],
      "tag_prozent": (math.exp(tag[bester_tag]) - 1) * 100,
      "naechster": naechster,
      "naechster_prozent": (math.exp(eff(naechster)) - 1) * 100,
      "naechster_preis": basis * math.exp(eff(naechster)),
      "heute": heute,
      "heute_preis": basis * math.exp(eff(heute)),
      "spanne_prozent": spanne * 100,
      "deutlich": spanne >= MUSTER_SCHWELLE,
      "stunde": stunde,
      "wochentag": tag,
  }


def kennzahlen(reihe, jetzt):
  """Langzeit-Kennzahlen einer Preisreihe."""
  if not reihe:
    return None
  aktuell = reihe[-1][1]
  t_min, p_min = min(reihe, key=lambda x: (x[1], -x[0]))
  t_max, p_max = max(reihe, key=lambda x: (x[1], x[0]))
  letzte90 = _seit(reihe, 90, jetzt)
  jetzt7 = _seit(reihe, 7, jetzt)
  vor30 = [p for t, p in reihe if jetzt - 37 * 86400 <= t < jetzt - 30 * 86400]
  trend = None
  if jetzt7 and vor30:
    trend = (st.median(jetzt7) / st.median(vor30) - 1) * 100

  def schnitt(tage):
    werte = _seit(reihe, tage, jetzt)
    return sum(werte) / len(werte) if werte else None

  return {
      "aktuell": aktuell,
      "seit": reihe[0][0],
      "schnitt7": schnitt(7),
      "schnitt30": schnitt(30),
      "schnitt90": schnitt(90),
      "schnitt_gesamt": sum(p for _, p in reihe) / len(reihe),
      "min": (p_min, t_min),
      "max": (p_max, t_max),
      "perzentil90": (
          sum(1 for p in letzte90 if p <= aktuell) / len(letzte90) * 100
          if letzte90 else None
      ),
      "trend30": trend,
  }


# ---------------------------------------------------------------- Routen

def _stundenwerte(reihe):
  """Letzter Preis je volle Stunde: {stunde_ts: preis}."""
  return {t // 3600 * 3600: p for t, p in reihe}


def routen_verlauf(hist_ein, hist_aus, einheit_ein, einheit_aus, ertrag,
                   stack):
  """Gewinn pro Stack für jede Stunde: [(t, gewinn), ...].

  ertrag = Stück Verkaufsmaterial pro Stück Einkaufsmaterial."""
  ek = _stundenwerte(hist_ein["buy"])
  vk = _stundenwerte(hist_aus["sell"])
  if not ek or not vk:
    return []
  stunden = range(max(min(ek), min(vk)), max(max(ek), max(vk)) + 1, 3600)
  verlauf, e, v = [], None, None
  for t in stunden:
    e, v = ek.get(t, e), vk.get(t, v)
    if e is None or v is None:
      continue
    kosten = e / einheit_ein * stack
    erloes = stack * ertrag * v / einheit_aus
    verlauf.append((t, erloes - kosten))
  return verlauf


def routen_kennzahlen(verlauf, jetzt):
  letzte30 = [g for t, g in verlauf if t >= jetzt - 30 * 86400]
  if not letzte30:
    return None
  return {
      "schnitt30": sum(letzte30) / len(letzte30),
      "anteil30": sum(1 for g in letzte30 if g > 0) / len(letzte30) * 100,
      "bester30": max(letzte30),
  }


# ---------------------------------------------------------------- Grafik

def _tageswerte(reihe):
  tage = {}
  for t, p in reihe:
    tage.setdefault(t // 86400, []).append(p)
  return [(datetime.fromtimestamp(d * 86400 + 43200, timezone.utc),
           st.median(v)) for d, v in sorted(tage.items())]


def zeichne(spalten, gold_format):
  """PNG mit Preisverlauf. spalten = [(titel, [(name, einheit, hist), ...],
  routen_verlauf), ...]. Liefert bytes oder None ohne matplotlib."""
  try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
  except ImportError:
    return None

  zeilen = max(len(mats) for _, mats, _ in spalten) + 1
  fig, achsen = plt.subplots(
      zeilen, len(spalten), figsize=(6 * len(spalten), 2.6 * zeilen),
      squeeze=False, sharex=True,
  )
  hintergrund, text = "#2b2d31", "#dbdee1"
  fig.patch.set_facecolor(hintergrund)
  fmt = FuncFormatter(lambda y, _: gold_format(y))

  for s, (titel, mats, verlauf) in enumerate(spalten):
    for z in range(zeilen):
      ax = achsen[z][s]
      ax.set_facecolor(hintergrund)
      ax.tick_params(colors=text, labelsize=8)
      for kante in ax.spines.values():
        kante.set_color("#4e5058")
      ax.grid(alpha=0.15)
      ax.yaxis.set_major_formatter(fmt)
    for z, (name, einheit, hist) in enumerate(mats):
      ax = achsen[z][s]
      for seite, farbe, label in (("buy", "#f0b232", "EK (kaufen)"),
                                  ("sell", "#23a55a", "VK (verkaufen)")):
        tage = _tageswerte(hist[seite])
        ax.plot([d for d, _ in tage], [p for _, p in tage],
                color=farbe, lw=1.3, label=label)
      pro = "Stück" if einheit == 1 else f"{einheit} Stück"
      ax.set_title(f"{name} (pro {pro})", color=text, fontsize=10)
      ax.legend(fontsize=7, facecolor=hintergrund, labelcolor=text,
                edgecolor="#4e5058", loc="upper left")
    ax = achsen[-1][s]
    tage = _tageswerte(verlauf)
    ax.bar([d for d, _ in tage], [g for _, g in tage], width=1.0,
           color=["#23a55a" if g > 0 else "#da373c" for _, g in tage])
    ax.axhline(0, color=text, lw=0.6)
    ax.set_title(f"{titel}: Gewinn pro Stack (Tagesmedian)",
                 color=text, fontsize=10)

  fig.autofmt_xdate()
  fig.tight_layout()
  puffer = io.BytesIO()
  fig.savefig(puffer, format="png", dpi=90, facecolor=hintergrund)
  plt.close(fig)
  return puffer.getvalue()


# ---------------------------------------------------------------- Texte

def zeitfenster(von, bis):
  return f"{von}–{bis} Uhr"


def prozent(wert, stellen=0):
  s = f"{wert:+.{stellen}f}".replace(".", ",")
  return f"{s} %"
