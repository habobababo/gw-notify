# GW Trade – Salvage-Gewinn-Alert

Ein kleines Python-Script, das regelmäßig die Händlerpreise in Kamadan (Guild Wars) abfragt und in einem Discord-Kanal anzeigt, ob sich Salvagen lohnt. Standardmäßig sind acht Routen eingetragen.

Salvagen (Ausbeute laut Guild Wars Wiki, Mittelwert):

- **Leinen → Fasern:** 1 *Bolt of Linen* ergibt 3,5 *Plant Fiber*
- **Stahl → Eisen:** 1 *Steel Ingot* ergibt 4,5 *Iron Ingot*

Herstellen beim Handwerker (Artisan). Jedes Material zählt mit seiner günstigsten Quelle: Händler, Salvage (Eisen aus Stahl, Fasern aus Leinen, plus 4g Kit pro Vorgang) oder selbst hergestellt (Glasfläschchen für Tinte). Kommt etwas nicht vom Händler, steht es in der Übersicht dabei.

- **Lederquadrat:** 5 *Tanned Hide Square* + 50g
- **Elona-Lederquadrat:** 5 *Tanned Hide Square* + 5 *Pile of Glittering Dust* + 50g
- **Glasfläschchen (Tempered Glass Vial):** 5 *Pile of Glittering Dust* + 20g
- **Tinte (Vial of Ink):** 4 *Plant Fiber* + 1 *Tempered Glass Vial* + 20g
- **Damastballen:** 5 *Plant Fiber* + 5 *Pile of Glittering Dust* + 200g
- **Deldrimor-Stahl:** 10 *Iron Ingot* + 1 *Lump of Charcoal* + 5 *Pile of Glittering Dust* + 200g

In Discord gibt es **zwei Nachrichten**, die laufend bearbeitet werden: die Übersicht und die [Angebote über 10 Ektos](#angebote-über-10-ektos). Es stapeln sich also keine Nachrichten. Die Übersicht enthält:

- **Guild Wars heute:** die aktuellen Dailies mit Wiki-Links: Zaishen Mission (mit geschätzter Spielzeit), Bounty, Vanquish und Combat, Wanted by the Shining Blade, Vanguard Quest, Nicholas Sandford, Nicholas the Traveler und der Weekly Bonus. Dazu ein Countdown bis zum nächsten Reset. Die Dailies wechseln um 16:00 UTC, das ist 17 Uhr deutscher Winterzeit.
- **Material-Routen** als Bild: jede Route als Formel mit den Icons aus dem Spiel, die höchste Marge (%) zuerst. Unter der Marge steht der Gewinn pro Stack, rechts der Grenzpreis, bis zu dem (≤ EK) oder ab dem (≥ VK) es sich lohnt. Gelb unter einem Material steht die Quelle, wenn sie billiger ist als der Händler, z. B. „aus Stahl“. Darunter die Händlerpreise (EK / VK) aller Routen-Materialien.
- **Ektoplasma:** Händler-EK/VK, der Spielerpreis aus dem Kamadan-Chat (Median der WTS- und WTB-Angebote, z. B. „6e/100k“, „18k ea“) und ein Textdiagramm der letzten 28 Tage: je Zeile der Händler-EK im Schnitt von 2 Tagen und die Änderung zur Zeile davor. Der kürzeste Balken ist der tiefste Preis, der längste der höchste.
- **Preisverlauf** als Bild für Eisen, Fasern, Stahl und Leinen: aktueller Preis, Abstand zum 30-Tage-Schnitt und die Kurve der letzten 90 Tage. Grüner Rand = guter Moment, roter Rand = eher warten (Lage innerhalb der letzten 90 Tage). Darunter der Gewinn pro Stack je Salvage-Route als Säulen.
- **Beste Verkaufszeit:** Aus den letzten 60 Tagen rechnet das Script, wie stark der Preis je Uhrzeit und Wochentag schwankt. Es nennt das beste Zeitfenster, den nächsten Top-Termin und den dann erwarteten Preis. Für Eisen und Fasern gilt das beim Verkaufen, für Stahl und Leinen beim Einkaufen. Das ist ein statistisches Muster, keine Garantie.
- **Herstellung** als Bild: Formel, Kosten → Marktpreis und Gewinn der Crafter-Waren (Conset, Armor of Salvation, Grail of Might, Essence of Celerity, Powerstone of Courage, Scroll of Resurrection, Star of Transference, Perfect Salvage Kit), sortiert nach Gewinn pro Skillpunkt. Material wird zum Händler-EK gerechnet oder per Salvage, wenn das billiger ist: Eisen aus Stahl ergibt ca. 4,5 Eisen pro Stahl, plus 4g Salvage-Kit pro Vorgang. Den Verkaufspreis liest das Script aus dem Kamadan-Handelschat (Median der WTS-Angebote der letzten 60 Tage). Findet es zu wenige Angebote, nimmt es einen Festpreis.

Die Bilder zeichnet `bild.py`, die Icons liegen in `icons/` (Dateiname = Model-ID) und stammen von kamadan.gwtoolbox.com. Discord zeigt Bilder höchstens 400 × 300 Punkte groß, deshalb stehen höchstens vier Zeilen in einem Bild. Fehlt Pillow, stehen die Formeln als Text da. Ändert sich nichts, sendet der Bot nur alle 10 Minuten neu, damit die Bilder nicht ständig neu laden.

### Angebote über 10 Ektos

Die zweite Nachricht listet alles aus dem Kamadan-Handelschat, was **pro Stück mehr als 10 Ektos** kosten soll, das Teuerste zuerst: Waffen und Schilde, dann andere Items. Jede Zeile zeigt Preis, Item, Spieler und die Uhrzeit der Nachricht. „+1“ hinter dem Namen heißt: Ein weiterer Spieler bietet dasselbe zum gleichen Preis an.

- Waffen und Schilde stehen als Bild mit Icon da. `waffen.py` erkennt den Skin am Namen, auch Abkürzungen (BDS, DSR, VS, CC, Froggy …) und Tippfehler; neue Abkürzungen kommen in `ABKUERZUNG`. Ist nur die Waffenart klar, erscheint ein allgemeines Bild. Die Icons lädt der Bot bei Bedarf aus dem GitHub-Projekt [GW-Market](https://github.com/Eta92/GW-Market) und behält sie in `data/waffen/`. Die Spielernamen stehen zusätzlich als Text darüber, zum Kopieren.
- Armbraces werden mit dem aktuellen Kurs aus dem Chat umgerechnet, er steht oben in der Nachricht.
- Stapelware (Corn, Cupcakes, Lockpicks …), Runs und Missionen fehlen absichtlich. Die Liste dafür steht in `angebote.py` unter `AUSSCHLUSS`.
- Angebote ohne Preis („pm offer“) erscheinen nicht.
- Je Gruppe stehen höchstens 15 Angebote da, am Ende steht, wie viele günstigere fehlen.
- Einstellungen in der `.env`: `ANGEBOT_MIN_EKTOS` (Standard 10), `ANGEBOT_ZEILEN` (je Gruppe, Standard 15), `ANGEBOT_STUNDEN` (wie weit zurück, Standard 6) und `ANGEBOT_INTERVALL` (Sekunden, Standard 120).

Nach dem ersten Start dauert es ein paar Minuten, bis die Nachricht erscheint.

Beträge ab 1000 Gold stehen in Platin (1p = 1000g).

Weil die Nachricht nur bearbeitet wird, schickt Discord dabei **keine Benachrichtigung**. Am besten pinnst du die Nachrichten im Kanal an.

Das Script läuft in einem Docker-Container. Der Projektordner mit den Scripts und Icons wird nur eingebunden (gemountet) und nicht ins Image kopiert. Wenn du die Dateien änderst, reicht ein Neustart des Containers, ein Neubau ist nicht nötig.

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

Nach dem Start lädt ein Hintergrund-Thread einmal die komplette Preis-Historie (wenige Sekunden pro Material, die API erlaubt 5 Anfragen pro 30 Sekunden) und liest die Chatpreise (ca. 3 Minuten). Bis dahin fehlt die Statistik in der Nachricht, und die Herstellung rechnet mit Festpreisen. Die Historie liegt danach in `data/historie/`, die Chatpreise in `data/markt.json`. Später wird nur noch nachgeladen.

Wenn alles läuft, erscheint im Log jede Minute eine Zeile wie diese:

```
Leinen → Fasern: 7p 502g/Stack (7,7 %) | Stahl → Eisen: 3p 153g/Stack (12,6 %)
```

---

## Ohne Docker Compose (nur `docker`)

```bash
docker build -t gw-trade .
docker run -d --name gw-trade --restart unless-stopped \
  -v "$(pwd):/app:ro" \
  -v "$(pwd)/data:/app/data" \
  -e DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..." \
  gw-trade
```

Logs zeigst du mit `docker logs -f gw-trade` an, stoppen kannst du mit `docker rm -f gw-trade`.

---

## Mit Arcane (Docker-Weboberfläche)

Mit [Arcane](https://getarcane.app) verwaltest du Docker im Browser. Die Konfiguration trägst du dort ein, nur `script.py` muss einmal auf den Server.

**1. Script auf den Server legen**

Auf dem Server, auf dem Arcane läuft (per SSH):

```bash
git clone https://github.com/habobababo/gw-notify.git /opt/gw-notify
```

Wenn du einen anderen Ordner als `/opt/gw-notify` nimmst, musst du den Pfad in Schritt 2 unter `volumes:` anpassen.

**2. Projekt in Arcane anlegen**

1. In Arcane auf **Projects** gehen (in älteren Versionen heißt das **Stacks**) und ein neues Projekt erstellen, z. B. mit dem Namen `gw-notify`
2. Den Inhalt von [`arcane-compose.yml`](arcane-compose.yml) aus diesem Repo komplett in das Compose-Feld kopieren
3. In das Feld für die Umgebungsvariablen (`.env`) Folgendes eintragen:
   ```
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/123.../abc...
   PRUEF_INTERVALL=60
   ```
4. Speichern und **Deploy** bzw. **Start** klicken

Diese Variante braucht keinen eigenen Image-Build. Sie nutzt das offizielle Python-Image und installiert die Abhängigkeit beim Start. Der erste Start dauert deshalb ein paar Sekunden länger.

**3. Im Alltag**

- **Logs:** Projekt öffnen und den Container `gw-notify` anklicken, dann **Logs** öffnen
- **Webhook oder Intervall ändern:** Die `.env` im Projekt bearbeiten, dann das Projekt neu deployen
- **`script.py` geändert oder Update geholt** (auf dem Server `cd /opt/gw-notify && git pull`): Den Container in Arcane neu starten

---

## Anpassen

In `script.py` stehen oben die Einstellungen:

- `ROUTEN`: die überwachten Umwandlungen. Jeder Eintrag ist eine Route:
  ```python
  {"titel": "Leinen → Fasern", "statistik": True,
   "ein": {"Bolt of Linen": 1}, "aus": {"Plant Fiber": 3.5}},
  {"titel": "Fasern + Glitzerstaub → Damastballen", "gold": 200,
   "ein": {"Plant Fiber": 5, "Pile of Glittering Dust": 5},
   "aus": {"Bolt of Damask": 1}},
  ```
  `ein` und `aus` sind Stück pro Vorgang, `gold` ist die Gebühr beim Handwerker. Mit mehreren Materialien in `ein` darf in `aus` nur eins stehen. `statistik` zeigt die Route in Langzeit-Statistik und Grafik, dafür braucht sie genau ein Material auf jeder Seite. Für die Namen kannst du jedes Material aus `MATERIALIEN` nehmen, das sind alle 36 Materialien beim Händler in Kamadan. Ein Tippfehler im Namen fällt beim Start auf.
- `STACK`: Stück pro Stack (250)
- `API_URL`: die Adresse, von der die Preise kommen

Weitere Einstellungen über Umgebungsvariablen (`.env`): `STAT_INTERVALL` (Sekunden zwischen zwei Statistik-Aktualisierungen, Standard 3600), `MARKT_INTERVALL` (Chatpreise, Standard 21600 = 6 Stunden) und `ZEITZONE` (für die Uhrzeiten der Prognose, Standard `Europe/Berlin`).

In `statistik.py` stehen `PROFIL_TAGE` (wie viele Tage in das Uhrzeit-Muster einfließen) und `MUSTER_SCHWELLE` (darunter heißt es „kein deutliches Muster“).

In `herstellung.py` stehen:

- `REZEPTE` und `PAKETE`: Gold und Material pro Rezept, laut Guild Wars Wiki. Jedes Rezept braucht zusätzlich einen Skillpunkt.
- `FESTPREISE`: Verkaufspreise in Gold, falls im Chat zu wenig gefunden wird
- `SKILLPUNKT_WERT`: Gold pro Skillpunkt, der als Kosten angerechnet wird (Standard 0)
- `KIT_PRO_SALVAGE`: Kosten pro Salvage-Vorgang (Standard 4g)

In `daily.py` steht `MISSION_DAUER`, die Spielzeit pro Zaishen-Mission in Minuten. Das sind grobe Schätzwerte für den Normalmodus mit Helden. Trag gern eigene Zeiten ein.

Die Rotationen der Dailies stammen aus [GWToolbox++](https://github.com/gwdevhub/GWToolboxpp). Das Script rechnet sie selbst aus und braucht dafür keine Internetabfrage.

Nach einer Änderung führst du `docker compose restart` aus.

### Preise und Routen vergleichen

Zwei Befehle geben eine Tabelle aus, ohne dass der Alert-Dienst läuft:

```bash
# Alle Materialien: Kauf- und Verkaufspreis, pro Einheit und pro Stack
docker compose run --rm gw-trade python /app/script.py --preise

# Alle Routen nach Marge sortiert, mit Gewinn pro Stack und Break-even
docker compose run --rm gw-trade python /app/script.py --routen

# Langzeit-Statistik und beste Verkaufszeit, Grafik landet in data/statistik1.png
docker compose run --rm gw-trade python /app/script.py --statistik

# Herstellungskosten (u. a. 1x Conset) und Gewinn je Crafter-Ware
docker compose run --rm gw-trade python /app/script.py --herstellung

# Chat-Angebote über 10 Ektos
docker compose run --rm gw-trade python /app/script.py --angebote
```

Ohne Docker geht auch direkt `python script.py --preise` (bzw. `--routen`, `--statistik`, `--herstellung`, `--angebote`).

---

## Probleme

- **`Fehler: ...` im Log:** Die Preis-API war nicht erreichbar oder hat etwas Unerwartetes geliefert. Das Script versucht es beim nächsten Intervall automatisch erneut. Bleibt der Fehler, prüf `API_URL`.
- **Keine Discord-Nachricht:** Prüf, ob die Webhook-URL in `.env` stimmt. Danach `docker compose up -d` ausführen.
- **Neue Nachricht statt der alten gewünscht:** Lösch die alte Nachricht einfach in Discord. Das Script merkt das und legt beim nächsten Durchlauf eine neue an. Die IDs stehen in `data/discord_message_id` und `data/discord_angebote_id`.
- **`ModuleNotFoundError: No module named 'daily'` oder „daily.py nicht gefunden“:** Der Container läuft noch mit alten Einstellungen. Führ `git pull` und danach `docker compose up -d` aus. `restart` reicht nach Änderungen an der Compose-Datei nicht. Prüf außerdem mit `ls -la daily.py`, ob `daily.py` eine Datei ist und kein leerer Ordner. Einen leeren Ordner hat Docker angelegt, als die Datei noch fehlte: einfach löschen und `git pull` wiederholen.
- **Text statt Bilder:** `matplotlib` oder `pillow` fehlt. Mit `docker compose up -d --build` neu bauen, in Arcane die aktuelle `arcane-compose.yml` übernehmen und neu deployen.
- **Marktpreis wirkt falsch:** Die Chatpreise sind Freitext. Das Script erkennt die meisten Formate („40 Essences 15e“, „x2 for 2k“, „20=7e“, „1e/ea“). Preise in Armbraces („2a“) und Bündelpreise („all for 10e“) lässt es aus. Bei wenigen Angeboten ist der Median grob. Trag dann einen Festpreis in `FESTPREISE` ein und setz `MIN_ANGEBOTE` hoch.
- **`docker: command not found` oder Fehler beim Verbinden zum Docker-Daemon:** Docker ist nicht installiert oder Docker Desktop läuft nicht.
