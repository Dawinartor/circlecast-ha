# CircleCast für Home Assistant

[English](README.md)

Home Assistant als Mitglied eines [CircleCast](https://github.com/Dawinartor/circlecast)-Circles: tritt mit derselben 6-stelligen PIN bei wie ein Pager, zeigt die neueste Nachricht, kann senden und bringt eine Dashboard-Karte mit, die das runde Pager-Display zeichnet.

## Was du bekommst

Ein Gerät „CircleCast &lt;Circle&gt;“ mit:

| Entität | Was sie tut |
|---|---|
| `sensor.…_letzte_nachricht` | Text der neuesten Nachricht. Attribute: `message_id`, `own` (von diesem Home Assistant gesendet), `sent_at`, `circle_name` / `circle_tag` / `circle_color` (Nachricht eines Circles, in dem es mitliest, oder eines Kanals), `source` (`member`, `guest`, `channel`), `channel_name` / `channel_tag` / `channel_color`, `channels_subscribed` (Namen der abonnierten Kanäle), `announcement` und `announcement_until` während einer Durchsage, `quiet_from` / `quiet_until`, `live`, `joined_at` (seit wann dieses Gerät im Circle ist) und `listening` (Circles, in denen es mitliest, je mit `name` und `since`; Server ab Patch 80), `countdown_label` / `countdown_date`, solange der Countdown des Circles läuft |
| `event.…_nachricht` | Löst bei einer neuen Nachricht aus (`event_type: message`, Daten `text`, `own`, `message_id`, `circle_*`) und bei einer Durchsage (`announcement`, Daten `text`, `until`, `circle_*`). Zwei Nachrichten in derselben Minute lösen zwei Events aus, die ältere zuerst. Nachrichten, die beim Start von Home Assistant schon da waren, lösen nicht aus. |
| `sensor.…_heute_gesendet` | Heute von Home Assistant gesendete Nachrichten. Attribute: `max_per_day`, `remaining_today`, `waiting`, `waiting_position`, `queue_length` |
| `notify.…_senden` | `notify.send_message` legt den Text in die Warteschlange des Circles, mit denselben Regeln wie ein Pager (Tageslimit, eine wartende Nachricht, muss aufs Display passen). Bei einer Ablehnung steht der Grund vom Server da. |
| `text.…_nachricht_senden` | Textfeld „Nachricht senden“ auf der Geräteseite und in jedem Dashboard (ab 0.5.1): eintippen, Enter, die Nachricht geht wie mit `notify.send_message` in die Warteschlange; danach ist das Feld wieder leer. Bei einer Ablehnung steht der Grund vom Server da. |

Ab Version 0.5.0 (CircleCast-Server ab Patch 80) bekommt Home Assistant eine eigene Identität im IoT Hub von CircleCast und hält eine MQTT-Verbindung über WebSockets (Port 443). Jede neue Nachricht oder Durchsage kommt als Anstoß im Device Twin und wird sofort geholt; sonst fragt Home Assistant nur alle 30 Minuten nach. Das Sensor-Attribut `live` zeigt, ob die Verbindung steht. Ohne sie (älterer Server oder solange sie unterbrochen ist) fragt Home Assistant wie bisher einmal pro Minute: Solange sich nichts geändert hat, kommt ein 304 ohne Inhalt. Der Status (heute gesendet, Nachtruhe) kommt höchstens alle 10 Minuten und nach dem Senden. Jeder Anstoß zählt als eine IoT-Hub-Nachricht, wie eine Nachricht an einen Pager.

Die Entitäts-IDs richten sich nach der Sprache von Home Assistant (auf Englisch z. B. `sensor.…_last_message`).

## Installieren

1. In CircleCast müssen App und Home Assistant erlaubt sein: App-Einstellung `APPS_ALLOWED` = `true` in der Function App.
2. HACS → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/Dawinartor/circlecast-ha`, Typ *Integration*. *CircleCast* installieren, Home Assistant neu starten.
3. Admin-Seite → *Pager hinzufügen* → PIN erzeugen (15 Minuten gültig).
4. Einstellungen → Geräte & Dienste → *Integration hinzufügen* → *CircleCast*. Server-Adresse lassen, PIN eingeben.

Die Admin-Seite zeigt Home Assistant mit Haus-Symbol. **Entfernen** nimmt dort den Zugang weg; Home Assistant bittet dann, mit einer neuen PIN wieder beizutreten (Reparatur-Hinweis). Wer die Integration in Home Assistant löscht, verlässt damit auch den Circle.

Zieht CircleCast auf eine andere Adresse um: ⋮ an der Integration → *Neu konfigurieren*. Die Kopplung bleibt.

Sobald euer Moderator Kanäle eingeschaltet hat (CircleCast-Server ab Patch 78): *Konfigurieren* an der Integration → **Abonniert** (welche Kanäle Home Assistant bekommt, anfangs keiner) und **Wichtig**. Ein wichtiger Kanal bleibt wie eine Circle-Nachricht 30 Minuten die letzte Nachricht, die anderen weichen; das Event kommt für jede Nachricht eines abonnierten Kanals.

## Dashboard-Karte

Die Karte kommt mit der Integration, keine zweite Installation. Karte hinzufügen → *Nach Karte* → *CircleCast*, im Editor Sensor und Nachtruhe-Anzeige wählen, oder in YAML:

```yaml
type: custom:circlecast-card
entity: sensor.circlecast_innerer_kreis_letzte_nachricht
standby: [logo, clock]   # Nachtruhe: beliebig aus logo, clock, date, countdown (Aufteilung wie am Pager)
show_joined: true        # Zeile „Im Circle seit“ unter der Anzeige (Standard an)
fullscreen: false        # so groß wie der Bildschirm, schwarz, ohne Textzeilen (am besten in einer Ansicht mit Layout „Panel (single card)“)
```

Sie zeigt eine laufende Durchsage (Amber-Ring), in der Nachtruhe den Standby-Bildschirm, sonst die neueste Nachricht oder das Logo. Tippen auf eine Nachricht blendet sie nur in diesem Browser aus.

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

Senden aus einer Automation:

```yaml
- action: notify.send_message
  target: { entity_id: notify.circlecast_innerer_kreis_senden }
  data: { message: "Waschmaschine ist fertig 🎉" }
```

## Entwicklung

```bash
pip install -r requirements_test.txt
pytest
```

Display-Layout, Schrift und Emoji-Bilder in `custom_components/circlecast/frontend/` sind Kopien aus dem Haupt-Repo. Nach Layout-Änderungen dort: `scripts/sync-layout.sh ../circlecast`.

Releases: `version` in `manifest.json` erhöhen, Tag `vX.Y.Z`, GitHub-Release anlegen; HACS bietet es als Update an. Die Version steht auch in der Adresse der Karte, damit Browser die neue Karte laden.

## Lizenzen

- Für CircleCast selbst ist noch keine Lizenz gewählt. Bis dahin sind alle Rechte vorbehalten.
- Schrift JetBrains Mono: SIL Open Font License 1.1 (`frontend/JetBrainsMono-OFL.txt`)
- Emoji-Grafiken: [Twemoji](https://github.com/jdecked/twemoji), © Twitter, Inc and other contributors, [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) (`frontend/emoji/LICENSE-GRAPHICS`). Die beiden Circles sind CircleCasts eigene.
