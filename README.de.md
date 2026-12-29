# CircleCast für Home Assistant

[English](README.md)

Home Assistant als Mitglied eines [CircleCast](https://github.com/Dawinartor/circlecast)-Circles: tritt mit derselben 6-stelligen PIN bei wie ein Pager, zeigt die neueste Nachricht und bringt eine Dashboard-Karte mit, die das runde Pager-Display zeichnet. Es empfängt nur: Aus Home Assistant lässt sich nichts senden.

## Was du bekommst

Ein Gerät „CircleCast &lt;Circle&gt;“ mit:

| Entität | Was sie tut |
|---|---|
| `sensor.…_letzte_nachricht` | Text der neuesten Nachricht, so wie die Pager ihn zeigen (`Bild` bei einem Bild, Zeichensalat bei einer noch nicht geknackten geheimen Nachricht). Attribute: `kind` (`text`, `image`, `secret`), `message_id`, `sent_at`, `circle_name` / `circle_tag` / `circle_color` (Nachricht eines Circles, in dem es mitliest, oder eines Kanals), `source` (`member`, `guest`, `channel`), `channel_name` / `channel_tag` / `channel_color`, `channels_subscribed` (Namen der abonnierten Kanäle), `secret_state` (`open`, `cracked`, `lost`), `secret_right` / `secret_total` (Kabel in der richtigen Buchse / alle) und `secret_cables` (für die Karte), `announcement`, `announcement_until` und `announcement_circle_tag` / `announcement_circle_color` während einer Durchsage, `quiet_from` / `quiet_until`, `live`, `joined_at` (seit wann dieses Gerät im Circle ist) und `listening` (Circles, in denen es mitliest, je mit `name` und `since`), `countdown_label` / `countdown_date`, solange der Countdown des Circles läuft |
| `image.…_bild` | Das Bild, solange die neueste Nachricht eines ist (JPEG, 240 × 240), z. B. für `image.snapshot`. Sonst `unknown`: Die Integration behält es nicht, sobald eine andere Nachricht die neueste ist. |
| `event.…_nachricht` | Löst bei einer neuen Nachricht aus (`event_type: message`, Daten `text`, `kind`, `message_id`, `circle_*`, `source`, `channel_*`), bei einer Durchsage (`announcement`, Daten `text`, `until`, `circle_*`) und wenn eine geheime Nachricht vorbei ist (`secret_solved` mit dem lesbaren `text` oder `secret_lost`), solange inzwischen keine neuere kam. Zwei Nachrichten in derselben Minute lösen zwei Events aus, die ältere zuerst. Nachrichten, die beim Start von Home Assistant schon da waren, lösen nicht aus. |

Ab Version 0.5.0 (CircleCast-Server ab Patch 80) bekommt Home Assistant eine eigene Identität im IoT Hub von CircleCast und hält eine MQTT-Verbindung über WebSockets (Port 443). Jede neue Nachricht oder Durchsage kommt als Anstoß im Device Twin und wird sofort geholt; sonst fragt Home Assistant nur alle 30 Minuten nach. Das Sensor-Attribut `live` zeigt, ob die Verbindung steht. Ohne sie (älterer Server oder solange sie unterbrochen ist) fragt Home Assistant wie bisher einmal pro Minute: Solange sich nichts geändert hat, kommt ein 304 ohne Inhalt. Der Status (Nachtruhe, Countdown, Kanäle) kommt höchstens alle 10 Minuten. Solange eine geheime Nachricht offen ist, fragt es alle 5 Minuten, weil ein einzelnes Kabel keinen Anstoß auslöst; das Ende kommt sofort an. Jeder Anstoß zählt als eine IoT-Hub-Nachricht, wie eine Nachricht an einen Pager.

Die Entitäts-IDs richten sich nach der Sprache von Home Assistant (auf Englisch z. B. `sensor.…_last_message`).

## Update auf 0.6.0

Home Assistant empfängt jetzt nur noch. `notify.…_senden`, `text.…_nachricht_senden` und `sensor.…_heute_gesendet` sind entfernt (auch aus der Entitätsliste), ebenso das Attribut `own`. Nimm sie aus Dashboards und Automationen heraus. Tippen auf die Karte blendet keine Nachricht mehr aus, wie am Pager und in der App.

## Installieren

1. Der Circle muss App und Home Assistant erlauben: Moderator-Seite → Zahnrad → *App und Home Assistant*. Es braucht einen freien Platz, ein Circle hat höchstens 12 Geräte.
2. HACS → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/Dawinartor/circlecast-ha`, Typ *Integration*. *CircleCast* installieren, Home Assistant neu starten.
3. Moderator-Seite → *Geräte* → *Gerät hinzufügen* → PIN für ein neues Gerät erzeugen (15 Minuten gültig).
4. Einstellungen → Geräte & Dienste → *Integration hinzufügen* → *CircleCast*. Server-Adresse lassen, PIN eingeben.

Die Moderator-Seite zeigt Home Assistant mit Haus-Symbol. **Entfernen** nimmt dort den Zugang weg; Home Assistant bittet dann, mit einer neuen PIN wieder beizutreten (Reparatur-Hinweis). Wer die Integration in Home Assistant löscht, verlässt damit auch den Circle.

Zieht CircleCast auf eine andere Adresse um: ⋮ an der Integration → *Neu konfigurieren*. Die Kopplung bleibt.

Sobald euer Moderator Kanäle eingeschaltet hat (CircleCast-Server ab Patch 78): *Konfigurieren* an der Integration → **Abonniert** (welche Kanäle Home Assistant bekommt, anfangs keiner) und **Wichtig**. Ein wichtiger Kanal bleibt wie eine Circle-Nachricht 30 Minuten die letzte Nachricht, die anderen weichen; das Event kommt für jede Nachricht eines abonnierten Kanals.

## Dashboard-Karte

Die Karte kommt mit der Integration, keine zweite Installation. Karte hinzufügen → *Nach Karte* → *CircleCast*, im Editor Sensor, Nachtruhe-Anzeige und deren Formate wählen, oder in YAML:

```yaml
type: custom:circlecast-card
entity: sensor.circlecast_innerer_kreis_letzte_nachricht
standby: [logo, clock]   # Nachtruhe: beliebig aus logo, clock, date, countdown (Aufteilung wie am Pager)
clock: 24h               # 24h, 24h-seconds oder 12h
date: full               # short (24.12.), weekday (Do, 24. Dez.) oder full (24.12.2026)
show_joined: true        # Zeile „Im Circle seit“ unter der Anzeige (Standard an)
fullscreen: false        # so groß wie der Bildschirm, schwarz, ohne Textzeilen (am besten in einer Ansicht mit Layout „Panel (single card)“)
```

Sie zeigt eine laufende Durchsage (Amber-Ring), in der Nachtruhe den Standby-Bildschirm, sonst die neueste Nachricht oder das Logo. Bilder füllen das runde Display; eine geheime Nachricht zeigt ihren Zeichensalat und die Kabel als Punkte am Rand, wie am Pager. Die Texte um das Display herum sind Deutsch, Englisch oder Türkisch, je nach Sprache von Home Assistant; das Display selbst bleibt Deutsch wie der Pager.

## Beispiel: Lampe blinkt bei einer Durchsage

```yaml
automation:
  - alias: CircleCast Durchsage
    triggers:
      - trigger: state
        entity_id: event.circlecast_innerer_kreis_nachricht
    conditions:
      - condition: state
        entity_id: event.circlecast_innerer_kreis_nachricht
        attribute: event_type
        state: announcement
    actions:
      - action: light.turn_on
        target: { entity_id: light.wohnzimmer }
        data: { flash: long, color_name: orange }
```

## Beispiel: nur Nachrichten eines Circles

Lässt der Betreiber dieses Home Assistant in anderen Circles mitlesen, tragen deren Nachrichten den Circle (`circle_name`, `circle_tag`, `circle_color` am Event und am Sensor; leer beim eigenen Circle). Jede Nachricht löst ein eigenes Event aus, auch wenn zwei in derselben Minute kommen.

```yaml
automation:
  - alias: CircleCast Nachricht aus OOC
    triggers:
      - trigger: state
        entity_id: event.circlecast_innerer_kreis_message
    conditions:
      - condition: state
        entity_id: event.circlecast_innerer_kreis_message
        attribute: circle_tag
        state: OOC
    actions:
      - action: notify.mobile_app_handy
        data: { message: "{{ state_attr('event.circlecast_innerer_kreis_message', 'text') }}" }
```

## Entwicklung

```bash
pip install -r requirements_test.txt
pytest
```

Display-Layout und Zeichnung, Schrift und Emoji-Bilder in `custom_components/circlecast/frontend/` sind Kopien aus dem Haupt-Repo. Nach Layout-Änderungen dort: `scripts/sync-layout.sh ../circlecast`.

Releases: `version` in `manifest.json` erhöhen, Tag `vX.Y.Z`, GitHub-Release anlegen; HACS bietet es als Update an. Die Version steht auch in der Adresse der Karte, damit Browser die neue Karte laden.

## Lizenzen

- Für CircleCast selbst ist noch keine Lizenz gewählt. Bis dahin sind alle Rechte vorbehalten.
- Schrift JetBrains Mono: SIL Open Font License 1.1 (`frontend/JetBrainsMono-OFL.txt`)
- Emoji-Grafiken: [Twemoji](https://github.com/jdecked/twemoji), © Twitter, Inc and other contributors, [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) (`frontend/emoji/LICENSE-GRAPHICS`). Die beiden Circles sind CircleCasts eigene.
