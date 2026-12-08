# GW Trade – Salvage-Gewinn-Alert

Ein kleines Python-Script, das regelmäßig die Händlerpreise in Kamadan (Guild Wars) abfragt und dir eine Nachricht in einen Discord-Kanal schickt, sobald sich Salvagen lohnt:

- **Leinen → Fasern:** Einkaufspreis *Bolt of Linen* × 2,8571 ist kleiner als der Verkaufspreis von *Plant Fiber* (10er-Stack)
- **Stahl → Eisen:** Einkaufspreis *Steel Ingot* × 2,22 ist kleiner als der Verkaufspreis von *Iron Ingot* (10er-Stack)

Pro Gelegenheit kommt nur ein Alert. Ein neuer kommt erst, wenn die Gelegenheit zwischendurch vorbei war.

Das Script läuft in einem Docker-Container. Die Datei `script.py` wird nur eingebunden (gemountet) und nicht ins Image kopiert. Wenn du sie änderst, reicht ein Neustart des Containers, ein Neubau ist nicht nötig.

---

## Was du brauchst

1. **Docker** mit Docker Compose
   - Windows / macOS: [Docker Desktop](https://www.docker.com/products/docker-desktop/) installieren und starten
   - Linux: `docker` und das Plugin `docker compose` über deinen Paketmanager installieren
   - Test: `docker compose version` muss eine Versionsnummer ausgeben
2. **Einen Discord-Webhook** für den Kanal, in dem die Alerts landen sollen:
   - In Discord: Rechtsklick auf den Kanal → *Kanal bearbeiten* → *Integrationen* → *Webhooks* → *Neuer Webhook*
   - *Webhook-URL kopieren* anklicken. Die URL sieht so aus: `https://discord.com/api/webhooks/123.../abc...`
   - Gib diese URL niemandem: Wer sie hat, kann in deinen Kanal posten.

---

## Einrichtung (einmalig)

**1. Projekt herunterladen**

```bash
git clone https://github.com/habobababo/gw-notify.git
cd gw-notify
```

Ohne git: Auf GitHub auf *Code → Download ZIP* klicken, das ZIP entpacken und im Terminal in den Ordner wechseln.

**2. Konfiguration anlegen**

```bash
cp .env.example .env
```

Unter Windows (PowerShell) heißt der Befehl `copy .env.example .env`.

Öffne `.env` in einem Texteditor und trag deine Webhook-URL ein:

```
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/123.../abc...
PRUEF_INTERVALL=60
```

`PRUEF_INTERVALL` gibt an, wie viele Sekunden zwischen zwei Preisabfragen liegen.

**3. Starten**

```bash
docker compose up -d --build
```

Der Container läuft danach im Hintergrund. Er startet nach einem Neustart des Rechners oder nach einem Absturz automatisch wieder.

---

## Benutzung

| Was                         | Befehl                                 |
|-----------------------------|----------------------------------------|
| Läuft es? Ausgabe ansehen   | `docker compose logs -f` (Beenden mit Strg+C) |
| Stoppen                     | `docker compose down`                  |
| Nach Änderung an `script.py` | `docker compose restart`              |
| Nach Änderung an `.env`     | `docker compose up -d`                 |
| Update von GitHub holen     | `git pull` und danach `docker compose up -d --build` |

Wenn alles läuft, erscheint im Log jede Minute eine Zeile wie diese:

```
Leinen-Check: 285.71g vs. Fibre VK 300g | Stahl-Check: 444.0g vs. Iron VK 400g
```

---

## Ohne Docker Compose (nur `docker`)

```bash
docker build -t gw-trade .
docker run -d --name gw-trade --restart unless-stopped \
  -v "$(pwd)/script.py:/app/script.py:ro" \
  -e DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..." \
  gw-trade
```

Logs zeigst du mit `docker logs -f gw-trade` an, stoppen kannst du mit `docker rm -f gw-trade`.

---

## Anpassen

In `script.py` stehen oben die Einstellungen:

- `FAKTOR_LEINEN` und `FAKTOR_STAHL`: die Umrechnungsfaktoren für den Vergleich
- `API_URL`: die Adresse, von der die Preise kommen

Nach einer Änderung führst du `docker compose restart` aus.

---

## Probleme

- **`Fehler beim Abrufen: ...` im Log:** Die Preis-API war nicht erreichbar oder hat etwas Unerwartetes geliefert. Das Script versucht es beim nächsten Intervall automatisch erneut. Bleibt der Fehler, prüf `API_URL`.
- **Keine Discord-Nachricht:** Prüf, ob die Webhook-URL in `.env` stimmt. Danach `docker compose up -d` ausführen. Eine Nachricht kommt nur, wenn sich das Salvagen tatsächlich lohnt.
- **`docker: command not found` oder Fehler beim Verbinden zum Docker-Daemon:** Docker ist nicht installiert oder Docker Desktop läuft nicht.
