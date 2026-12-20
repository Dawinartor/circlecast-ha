// CircleCast dashboard card: draws the round pager display like the CircleCast app does.
// Served by the integration (/circlecast_static/), loaded on every dashboard, no extra install.
//
//   type: custom:circlecast-card
//   entity: sensor.circlecast_innerer_kreis_letzte_nachricht
//   standby: [logo, clock]      # quiet hours: any of logo, clock, date (default logo + clock)
//   show_joined: true           # line "Im Circle seit TT.MM.JJJJ" under the display (default on)
//
// What it shows, in this order: a running announcement (amber ring), the standby screen in the
// quiet hours, the newest message until it is tapped away (only on this browser, like on the
// app), otherwise the logo. A channel message has the feed symbol and the channel's tag at
// the bottom, no ring (like the pager since firmware v0.8.0). The layout comes from circle-layout.js of the main repo
// (scripts/sync-layout.sh), so the text breaks exactly like on the pager.

const BASE = new URL('.', import.meta.url).pathname;   // /circlecast_static/
const VERSION = new URL(import.meta.url).searchParams.get('v') || '';
const TZ = 'Europe/Berlin';                              // CircleCast's quiet hours are Berlin time

const TEXTS = {
  de: { tap: 'Tippen zum Quittieren', quiet: 'Nachtruhe – neue Nachrichten kommen danach', announce: 'Durchsage',
    missing: 'Entität nicht gefunden', offline: 'Keine Verbindung zu CircleCast',
    entity: 'Sensor „Letzte Nachricht“', standby: 'Anzeige in der Nachtruhe', logo: 'Logo', clock: 'Uhrzeit', date: 'Datum',
    joined: 'Im Circle seit', show_joined: '„Im Circle seit“ anzeigen' },
  en: { tap: 'Tap to dismiss', quiet: 'Quiet hours – new messages come after', announce: 'Announcement',
    missing: 'Entity not found', offline: 'No connection to CircleCast',
    entity: 'Sensor “Last message”', standby: 'Shown in the quiet hours', logo: 'Logo', clock: 'Time', date: 'Date',
    joined: 'In the circle since', show_joined: 'Show “In the circle since”' },
};

// Shared layout and font, loaded once for all cards
const ready = (async () => {
  await import(BASE + 'circle-layout.js?v=' + VERSION);      // UMD: sets window.CircleLayout
  window.CircleLayout.setAssetBase(BASE + 'emoji/');
  const font = new FontFace('JetBrains Mono', `url(${BASE}JetBrainsMono-SemiBold.woff2)`, { weight: '600' });
  document.fonts.add(font);
  await font.load().catch(() => {});                          // falls back to monospace
})();

function berlin(date = new Date()) {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(date);
  const get = (type) => Number(parts.find((p) => p.type === type)?.value);
  return { hour: get('hour'), minute: get('minute') };
}

function isQuiet(from, until) {
  if (typeof from !== 'number' || typeof until !== 'number' || from === until) return false;
  const { hour } = berlin();
  return from > until ? hour >= from || hour < until : hour >= from && hour < until;
}

// Black round screen, 240 × 240 units like the pager
function blank(canvas) {
  const ctx = canvas.getContext('2d');
  const s = canvas.width / 240;
  ctx.setTransform(s, 0, 0, s, 0, 0);
  ctx.clearRect(0, 0, 240, 240);
  ctx.fillStyle = '#000';
  ctx.beginPath();
  ctx.arc(120, 120, 120, 0, Math.PI * 2);
  ctx.fill();
  return ctx;
}

// The CircleCast logo (ring of dots, the sender in amber), like on the pager
function drawLogo(ctx, cx, cy, size, color = '#1D9E75') {
  const k = size / 240;
  const at = (x, y) => [cx + (x - 120) * k, cy + (y - 120) * k];
  ctx.strokeStyle = color;
  ctx.lineWidth = 7 * k;
  ctx.beginPath();
  ctx.arc(cx, cy, 96 * k, 0, Math.PI * 2);
  ctx.stroke();
  const dots = [[72, 36.86, 22, '#EF9F27'], [168, 36.86, 16], [216, 120, 16], [168, 203.14, 16], [72, 203.14, 16], [24, 120, 16]];
  for (const [x, y, r, c] of dots) {
    ctx.fillStyle = c || color;
    ctx.beginPath();
    ctx.arc(...at(x, y), r * k, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawStandby(canvas, parts) {
  const ctx = blank(canvas);
  const now = new Date();
  const lines = [];
  if (parts.includes('clock')) lines.push({ text: now.toLocaleTimeString('de-DE', { timeZone: TZ, hour: '2-digit', minute: '2-digit' }), size: 40 });
  if (parts.includes('date')) lines.push({ text: now.toLocaleDateString('de-DE', { timeZone: TZ, day: '2-digit', month: '2-digit' }) + '.', size: 18 });
  const logo = parts.includes('logo') ? (lines.length ? 70 : 150) : 0;
  const total = logo + lines.reduce((h, l) => h + l.size + 12, 0);
  let y = 120 - total / 2;
  if (logo) { drawLogo(ctx, 120, y + logo / 2, logo); y += logo + 12; }
  ctx.fillStyle = '#9a978e';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (const l of lines) {
    ctx.font = `600 ${l.size}px "JetBrains Mono", ui-monospace, monospace`;
    ctx.fillText(l.text, 120, y + l.size / 2);
    y += l.size + 12;
  }
}

class CircleCastCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) throw new Error('entity is required (sensor "Letzte Nachricht" of CircleCast)');
    const standby = Array.isArray(config.standby) ? config.standby.filter((p) => ['logo', 'clock', 'date'].includes(p)) : ['logo', 'clock'];
    this._config = { ...config, standby: standby.length ? standby : ['logo'], show_joined: config.show_joined !== false };
    this._key = 'circlecast-card-ack-' + config.entity;
    if (!this.shadowRoot) this._build();
    this._draw();
  }

  set hass(hass) {
    const old = this._hass && this._hass.states[this._config.entity];
    this._hass = hass;
    if (hass.states[this._config.entity] !== old) this._draw();
  }

  getCardSize() { return 6; }

  // Sections view: full width of a section by default, at least a third
  getGridOptions() { return { columns: 12, min_columns: 4, rows: 'auto' }; }

  static getConfigElement() { return document.createElement('circlecast-card-editor'); }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find((id) => id.startsWith('sensor.')
      && 'message_id' in hass.states[id].attributes && 'quiet_from' in hass.states[id].attributes);
    return { entity: entity || '' };
  }

  connectedCallback() {
    // Clock in the quiet hours and the end of an announcement need a redraw without a new state
    this._timer = setInterval(() => this._draw(), 30_000);
    this._draw();
  }

  disconnectedCallback() { clearInterval(this._timer); }

  _build() {
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `
      <style>
        ha-card { padding: 16px; display: flex; flex-direction: column; align-items: center; gap: 10px; }
        canvas { width: 100%; max-width: 320px; aspect-ratio: 1; border-radius: 50%; cursor: pointer;
          box-shadow: 0 0 0 6px #1a1a1a, 0 0 0 7px #2a2a2a; }
        .hint { min-height: 1.3em; color: var(--secondary-text-color); font-size: 14px; text-align: center; }
        .joined { color: var(--secondary-text-color); font-size: 12px; text-align: center; }
      </style>
      <ha-card><canvas width="480" height="480"></canvas><div class="hint"></div><div class="joined" hidden></div></ha-card>`;
    this._canvas = root.querySelector('canvas');
    this._hint = root.querySelector('.hint');
    this._joined = root.querySelector('.joined');
    this._canvas.addEventListener('click', () => this._ack());
    ready.then(() => {
      window.CircleLayout.loadEmojis(() => this._draw());
      this._draw();
    });
  }

  _texts() {
    const lang = (this._hass && this._hass.language || 'de').slice(0, 2);
    return TEXTS[lang] || TEXTS.en;
  }

  // Tapping a message hides it on this browser only (other dashboards and the pagers keep it)
  _ack() {
    const st = this._hass && this._hass.states[this._config.entity];
    const id = st && st.attributes.message_id;
    if (!id) return;
    try { localStorage.setItem(this._key, id); } catch (e) { /* private mode: not kept */ }
    this._draw();
  }

  _acked() {
    try { return localStorage.getItem(this._key); } catch (e) { return null; }
  }

  _draw() {
    if (!this._canvas || !this._config || !this._hass || !window.CircleLayout) return;
    const t = this._texts();
    const st = this._hass.states[this._config.entity];
    const canvas = this._canvas;
    let hint = '';
    if (!st) {
      drawLogo(blank(canvas), 120, 120, 200, '#555');
      hint = t.missing;
    } else if (st.state === 'unavailable') {
      drawLogo(blank(canvas), 120, 120, 200, '#555');
      hint = t.offline;
    } else {
      const a = st.attributes;
      const announcing = a.announcement && Date.parse(a.announcement_until) > Date.now();
      if (announcing) {
        window.CircleLayout.render(canvas, { text: a.announcement, kind: 'announce' });
        hint = t.announce;
      } else if (isQuiet(a.quiet_from, a.quiet_until)) {
        drawStandby(canvas, this._config.standby);
        hint = t.quiet;
      } else if (a.message_id && a.message_id !== this._acked() && st.state && st.state !== 'unknown') {
        // A channel: feed symbol and its tag at the bottom, no ring (Patch 79). From a circle this
        // device reads along in: its tag at the bottom and a ring in its colour
        const channel = a.source === 'channel' ? { tag: a.channel_tag || '', color: a.channel_color || '' } : null;
        const circle = !channel && (a.circle_tag || a.circle_color) ? { tag: a.circle_tag || '', color: a.circle_color || '' } : null;
        window.CircleLayout.render(canvas, { text: st.state, kind: a.own ? 'own' : 'message', circle, channel });
        hint = t.tap;
      } else {
        drawLogo(blank(canvas), 120, 120, 200);
      }
    }
    this._hint.textContent = hint;
    // "Im Circle seit" (server from Patch 80): only with a date and if not switched off
    const joined = st && Date.parse(st.attributes.joined_at);
    this._joined.hidden = !(this._config.show_joined && joined);
    this._joined.textContent = this._joined.hidden ? ''
      : t.joined + ' ' + new Date(joined).toLocaleDateString('de-DE', { timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric' });
  }
}

// Visual editor (card configuration dialog): Home Assistant's own ha-form with three fields
class CircleCastCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const lang = (this._hass.language || 'de').slice(0, 2);
    const t = TEXTS[lang] || TEXTS.en;
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.addEventListener('value-changed', (ev) => {
        const config = { ...this._config, ...ev.detail.value };
        this._config = config;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this._form);
    }
    this._form.computeLabel = (field) => t[field.name] || field.name;
    this._form.schema = [
      { name: 'entity', required: true, selector: { entity: { filter: { domain: 'sensor', integration: 'circlecast' } } } },
      {
        name: 'standby',
        selector: { select: { multiple: true, mode: 'list', options: ['logo', 'clock', 'date'].map((v) => ({ value: v, label: t[v] })) } },
      },
      { name: 'show_joined', selector: { boolean: {} } },
    ];
    this._form.hass = this._hass;
    this._form.data = { standby: ['logo', 'clock'], show_joined: true, ...this._config };
  }
}

if (!customElements.get('circlecast-card-editor')) customElements.define('circlecast-card-editor', CircleCastCardEditor);

if (!customElements.get('circlecast-card')) {
  customElements.define('circlecast-card', CircleCastCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: 'circlecast-card',
    name: 'CircleCast',
    description: 'Das runde Display wie am Pager / the round display like on the pager',
    preview: true,
  });
}
