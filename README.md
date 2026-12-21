# CircleCast for Home Assistant

[Deutsch](README.de.md)

Home Assistant as a member of a [CircleCast](https://github.com/Dawinartor/circlecast) circle: it joins with the same 6-digit PIN as a pager, shows the newest message, can send, and brings a dashboard card that draws the round pager display.

## What you get

One device "CircleCast &lt;circle&gt;" with:

| Entity | What it does |
|---|---|
| `sensor.…_last_message` | Text of the newest message. Attributes: `message_id`, `own` (sent by this Home Assistant), `sent_at`, `circle_name` / `circle_tag` / `circle_color` (message of a circle it reads along in, or of a channel), `source` (`member`, `guest`, `channel`), `channel_name` / `channel_tag` / `channel_color`, `channels_subscribed` (names of the subscribed channels), `announcement` and `announcement_until` while an announcement runs, `quiet_from` / `quiet_until`, `live`, `joined_at` (since when this device is in its circle) and `listening` (circles it reads along in, each with `name` and `since`; server from Patch 80), `countdown_label` / `countdown_date` while the circle's countdown runs |
| `event.…_message` | Fires on a new message (`event_type: message`, data `text`, `own`, `message_id`, `circle_*`) and on an announcement (`announcement`, data `text`, `until`, `circle_*`). Two messages within the same minute fire two events, oldest first. Messages that were already there when Home Assistant started don't fire. |
| `sensor.…_sent_today` | Messages Home Assistant sent today. Attributes: `max_per_day`, `remaining_today`, `waiting`, `waiting_position`, `queue_length` |
| `notify.…_send` | `notify.send_message` puts the text into the circle's queue, with the same rules as a pager (daily limit, one waiting message, must fit on the display). A refusal shows the server's reason. |
| `text.…_send_message` | Text field "Send message" on the device page and in any dashboard (from 0.5.1): type, press Enter, the message goes into the queue like with `notify.send_message`; the field is empty again afterwards. A refusal shows the server's reason. |

From version 0.5.0 (CircleCast server from Patch 80) Home Assistant gets its own identity in CircleCast's IoT Hub and keeps an MQTT connection over WebSockets (port 443). Each new message or announcement comes as a nudge in its device twin and is fetched right away; otherwise Home Assistant only asks every 30 minutes. The sensor attribute `live` shows whether the connection is up. Without it (older server, or while it is down) Home Assistant asks once a minute as before: while nothing changed the answer is a 304 without a body. Status (sent today, quiet hours) comes every 10 minutes at most and after sending. Each nudge counts as one IoT Hub message, like a message to a pager.

Entity IDs follow the language of Home Assistant (in German e.g. `sensor.…_letzte_nachricht`).

## Install

1. In CircleCast, app and Home Assistant must be allowed: app setting `APPS_ALLOWED` = `true` on the Function App.
2. HACS → ⋮ → *Custom repositories* → `https://github.com/Dawinartor/circlecast-ha`, type *Integration*. Install *CircleCast*, restart Home Assistant.
3. Admin page → *Pager hinzufügen* → create a PIN (valid for 15 minutes).
4. Settings → Devices & services → *Add integration* → *CircleCast*. Keep the server address, enter the PIN.

The admin page lists Home Assistant with a house icon. **Entfernen** there takes its access away; Home Assistant then asks to join again with a new PIN (repair notice). Deleting the integration in Home Assistant also leaves the circle.

If CircleCast moves to another address: ⋮ on the integration → *Reconfigure*. The pairing stays.

Once your moderator has turned on channels (CircleCast server from Patch 78): *Configure* on the integration → **Subscribed** (which channels Home Assistant gets, none at first) and **Important**. An important channel stays the last message for 30 minutes like a circle message, the others give way; the event fires for every message of a subscribed channel.

## Dashboard card

The card comes with the integration, no extra install. Add a card → *By card* → *CircleCast* and choose the sensor and the quiet-hours screen in the editor, or in YAML:

```yaml
type: custom:circlecast-card
entity: sensor.circlecast_innerer_kreis_last_message
standby: [logo, clock]   # quiet hours: any of logo, clock, date, countdown (laid out like on the pager)
show_joined: true        # line "In the circle since" under the display (default on)
fullscreen: false        # as large as the screen, black, no text lines (best in a view with layout "Panel (single card)")
```

It shows a running announcement (amber ring), the standby screen in the quiet hours, the newest message, or the logo. Tapping a message hides it on that browser only.

## Example: lamp flashes on an announcement

```yaml
automation:
  - alias: CircleCast announcement
    triggers:
      - trigger: state
        entity_id: event.circlecast_innerer_kreis_message
    conditions:
      - condition: state
        entity_id: event.circlecast_innerer_kreis_message
        attribute: event_type
        state: announcement
    actions:
      - action: light.turn_on
        target: { entity_id: light.living_room }
        data: { flash: long, color_name: orange }
```

## Example: only messages of one circle

If the operator lets this Home Assistant read along in other circles, their messages carry the circle (`circle_name`, `circle_tag`, `circle_color` on the event and the sensor; empty for the own circle). Each message fires its own event, also when two arrive within the same minute.

```yaml
automation:
  - alias: CircleCast message from OOC
    triggers:
      - trigger: state
        entity_id: event.circlecast_innerer_kreis_message
    conditions:
      - condition: state
        entity_id: event.circlecast_innerer_kreis_message
        attribute: circle_tag
        state: OOC
    actions:
      - action: notify.mobile_app_phone
        data: { message: "{{ state_attr('event.circlecast_innerer_kreis_message', 'text') }}" }
```

Sending from an automation:

```yaml
- action: notify.send_message
  target: { entity_id: notify.circlecast_innerer_kreis_send }
  data: { message: "Waschmaschine ist fertig 🎉" }
```

## Development

```bash
pip install -r requirements_test.txt
pytest
```

The display layout, font and emoji pictures in `custom_components/circlecast/frontend/` are copies from the main repo. After layout changes there: `scripts/sync-layout.sh ../circlecast`.

Releases: raise `version` in `manifest.json`, tag `vX.Y.Z`, create a GitHub release; HACS offers it as an update. The version is also in the card's URL, so browsers load the new card.

## Licenses

- No license has been chosen for CircleCast itself yet. Until then, all rights are reserved.
- Font JetBrains Mono: SIL Open Font License 1.1 (`frontend/JetBrainsMono-OFL.txt`)
- Emoji graphics: [Twemoji](https://github.com/jdecked/twemoji), © Twitter, Inc and other contributors, [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) (`frontend/emoji/LICENSE-GRAPHICS`). The two circles are CircleCast's own.
