// CircleCast dashboard card: draws the round pager display like the CircleCast app does.
// Served by the integration (/circlecast_static/), loaded on every dashboard, no extra install.
//
//   type: custom:circlecast-card
//   entity: sensor.circlecast_innerer_kreis_letzte_nachricht
//   standby: [logo, clock]      # quiet hours: any of logo, clock, date, countdown (default logo + clock);
//                               # laid out like on the pager, the logo as the ring along the edge
//   clock: 24h                  # 24h, 24h-seconds or 12h, like the pager's setting
//   date: full                  # short (24.12.), weekday (Do, 24. Dez.) or full (24.12.2026)
//   show_joined: true           # line "Im Circle seit TT.MM.JJJJ" under the display (default on)
//   fullscreen: false           # display as large as the screen, black, no text lines (best in a
//                               # view with layout "Panel (single card)")
//
// What it shows, in this order: a running announcement (amber ring), the standby screen in the
// quiet hours, the newest message, otherwise the logo. It only shows, there is nothing to tap.
//   picture         from the integration's image entity, round, from another circle with its thin ring
//   secret message  noise and the cables as dots on the edge, like the pager (firmware v0.10.0)
//   channel         feed symbol and its tag at the bottom, no ring
// circle-layout.js and pager-display.js come from the main repo (scripts/sync-layout.sh), so the
// text breaks and the standby look exactly like on the pager.

const BASE = new URL('.', import.meta.url).pathname;   // /circlecast_static/
const VERSION = new URL(import.meta.url).searchParams.get('v') || '';
const STANDBY_PARTS = ['logo', 'clock', 'date', 'countdown'];   // countdown: server from Patch 80
const CLOCKS = ['24h', '24h-seconds', '12h'];
const DATES = ['short', 'weekday', 'full'];
const TZ = 'Europe/Berlin';                              // CircleCast's quiet hours are Berlin time
const RETRY_MS = 30_000;                                 // a picture that did not load: again after this

const TEXTS = {
  de: { quiet: 'Nachtruhe – neue Nachrichten kommen danach', announce: 'Durchsage',
    missing: 'Entität nicht gefunden', offline: 'Keine Verbindung zu CircleCast',
    entity: 'Sensor „Letzte Nachricht“', standby: 'Anzeige in der Nachtruhe', logo: 'Logo', clock: 'Uhrzeit', date: 'Datum', countdown: 'Countdown',
    joined: 'Im Circle seit', show_joined: '„Im Circle seit“ anzeigen', fullscreen: 'Vollbild (für eine Panel-Ansicht)',
    clockFormat: 'Uhrzeit Format', dateFormat: 'Datum Format', loading: 'Bild wird geladen …', failed: 'Das Bild lässt sich gerade nicht laden.',
    secret: 'Geheime Nachricht', cables: '{0} von {1} Kabeln richtig', cracked: 'Geknackt', lost: 'Kurzschluss' },
  en: { quiet: 'Quiet hours – new messages come after', announce: 'Announcement',
    missing: 'Entity not found', offline: 'No connection to CircleCast',
    entity: 'Sensor “Last message”', standby: 'Shown in the quiet hours', logo: 'Logo', clock: 'Time', date: 'Date', countdown: 'Countdown',
    joined: 'In the circle since', show_joined: 'Show “In the circle since”', fullscreen: 'Full screen (for a panel view)',
    clockFormat: 'Time format', dateFormat: 'Date format', loading: 'Loading picture …', failed: 'The picture can’t be loaded right now.',
    secret: 'Secret message', cables: '{0} of {1} cables right', cracked: 'Cracked', lost: 'Short circuit' },
  tr: { quiet: 'Sessiz saatler – yeni mesajlar sonra gelir', announce: 'Duyuru',
    missing: 'Varlık bulunamadı', offline: 'CircleCast bağlantısı yok',
    entity: '“Son mesaj” sensörü', standby: 'Sessiz saatlerde gösterilen', logo: 'Logo', clock: 'Saat', date: 'Tarih', countdown: 'Geri sayım',
    joined: 'Circle’a katılma', show_joined: '“Circle’a katılma” satırını göster', fullscreen: 'Tam ekran (panel görünümü için)',
    clockFormat: 'Saat biçimi', dateFormat: 'Tarih biçimi', loading: 'Resim yükleniyor …', failed: 'Resim şu anda yüklenemiyor.',
    secret: 'Gizli mesaj', cables: '{1} kablodan {0} doğru', cracked: 'Çözüldü', lost: 'Kısa devre' },
};

const textsFor = (hass) => TEXTS[(hass && hass.language || 'en').slice(0, 2)] || TEXTS.en;

// Shared layout, drawing and font, loaded once for all cards
const ready = (async () => {
  await import(BASE + 'circle-layout.js?v=' + VERSION);      // UMD: sets window.CircleLayout
  await import(BASE + 'pager-display.js?v=' + VERSION);      // sets window.PagerDisplay
  window.CircleLayout.setAssetBase(BASE + 'emoji/');
  const font = new FontFace('JetBrains Mono', `url(${BASE}JetBrainsMono-SemiBold.woff2)`, { weight: '600' });
  document.fonts.add(font);
  await font.load().catch(() => {});                          // falls back to monospace
})();

// A picture (240 × 240) fills the round display; from another circle with the thin ring in its colour
function drawPicture(canvas, img, ring) {
  const ctx = window.PagerDisplay.blank(canvas);
  ctx.save();
  ctx.beginPath();
  ctx.arc(120, 120, 120, 0, Math.PI * 2);
  ctx.clip();
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(img, 0, 0, 240, 240);
  if (ring) {
    ctx.strokeStyle = ring;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(120, 120, 118, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
}

class CircleCastCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) throw new Error('entity is required (sensor "Letzte Nachricht" of CircleCast)');
    const standby = Array.isArray(config.standby) ? config.standby.filter((p) => STANDBY_PARTS.includes(p)) : ['logo', 'clock'];
    this._config = { ...config, standby: standby.length ? standby : ['logo'], show_joined: config.show_joined !== false, fullscreen: config.fullscreen === true,
      clock: CLOCKS.includes(config.clock) ? config.clock : '24h', date: DATES.includes(config.date) ? config.date : 'full' };
    this.toggleAttribute('fullscreen', this._config.fullscreen);
    if (!this.shadowRoot) this._build();
    if (this._timer) this._tick();
    this._draw();
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    const changed = (id) => id && (!old || hass.states[id] !== old.states[id]);
    if (changed(this._config.entity) || changed(this._imageEntity()) || !old || old.language !== hass.language) this._draw();
  }

  // The integration's image entity of the same device
  _imageEntity() {
    const all = this._hass.entities || {};
    const device = (all[this._config.entity] || {}).device_id;
    return device ? Object.keys(all).find((id) => id.startsWith('image.') && all[id].device_id === device && all[id].platform === 'circlecast') : undefined;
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
    this._tick();
    this._draw();
  }

  // Clock in the quiet hours and the end of an announcement need a redraw without a new state
  _tick() {
    clearInterval(this._timer);
    const seconds = this._config && this._config.clock === '24h-seconds' && this._config.standby.includes('clock');
    this._timer = setInterval(() => this._draw(), seconds ? 1000 : 30_000);
  }

  disconnectedCallback() { clearInterval(this._timer); this._timer = null; }

  // Draws at the size the canvas really has on screen (× pixel ratio), so the display stays sharp
  // also in full screen; all drawing works in 240 × 240 units and scales with canvas.width
  _fit() {
    const css = this._canvas.getBoundingClientRect().width;
    if (!css) return;
    const px = Math.max(240, Math.min(2048, Math.round(css * (window.devicePixelRatio || 1))));
    if (Math.abs(px - this._canvas.width) < 8) return;
    this._canvas.width = px;
    this._canvas.height = px;
    this._draw();
  }

  _build() {
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `
      <style>
        ha-card { padding: 16px; display: flex; flex-direction: column; align-items: center; gap: 10px; }
        canvas { width: 100%; max-width: 320px; aspect-ratio: 1; border-radius: 50%;
          box-shadow: 0 0 0 6px #1a1a1a, 0 0 0 7px #2a2a2a; }
        .hint { min-height: 1.3em; color: var(--secondary-text-color); font-size: 14px; text-align: center; }
        .joined { color: var(--secondary-text-color); font-size: 12px; text-align: center; }
        /* Full screen: black like the pager, as large as width and height allow, no text lines */
        :host([fullscreen]) { --cc-free: calc(100vh - var(--header-height, 56px) - env(safe-area-inset-top, 0px) - env(safe-area-inset-bottom, 0px));
          --cc-free: calc(100dvh - var(--header-height, 56px) - env(safe-area-inset-top, 0px) - env(safe-area-inset-bottom, 0px)); }
        :host([fullscreen]) ha-card { padding: 0; gap: 0; justify-content: center; min-height: var(--cc-free);
          background: #000; border: none; border-radius: 0; box-shadow: none; }
        :host([fullscreen]) canvas { max-width: min(100%, var(--cc-free)); box-shadow: none; }
        :host([fullscreen]) .hint, :host([fullscreen]) .joined { display: none; }
      </style>
      <ha-card><canvas width="480" height="480"></canvas><div class="hint"></div><div class="joined" hidden></div></ha-card>`;
    this._canvas = root.querySelector('canvas');
    this._hint = root.querySelector('.hint');
    this._joined = root.querySelector('.joined');
    if (window.ResizeObserver) new ResizeObserver(() => this._fit()).observe(this._canvas);
    ready.then(() => {
      window.CircleLayout.loadEmojis(() => this._draw());
      this._draw();
    });
  }

  // The picture of this message, or the words under the display while there is none
  _picture(messageId, t) {
    if (this._pic && this._pic.id === messageId && (this._pic.img || !this._pic.failedAt || Date.now() - this._pic.failedAt < RETRY_MS)) {
      return this._pic.img || (this._pic.failedAt ? t.failed : t.loading);
    }
    const id = this._imageEntity();
    const st = id && this._hass.states[id];
    if (!st) return t.failed;                                     // entity switched off
    if (st.attributes.message_id !== messageId || !st.attributes.entity_picture) return t.loading;   // its state comes in a moment
    const pic = { id: messageId, img: null, failedAt: 0 };
    this._pic = pic;
    const img = new Image();
    const url = st.attributes.entity_picture;
    img.src = this._hass.hassUrl ? this._hass.hassUrl(url) : url;
    img.decode().then(() => { pic.img = img; }, () => { pic.failedAt = Date.now(); })
      .then(() => { if (this._pic === pic) this._draw(); });
    return t.loading;
  }

  _draw() {
    if (!this._canvas || !this._config || !this._hass || !window.CircleLayout || !window.PagerDisplay) return;
    const { blank, drawLogo, drawStandby, isQuiet } = window.PagerDisplay;
    const t = textsFor(this._hass);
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
        window.CircleLayout.render(canvas, { text: a.announcement, kind: 'announce',
          circle: a.announcement_circle_tag || a.announcement_circle_color ? { tag: a.announcement_circle_tag || '', color: a.announcement_circle_color || '' } : null });
        hint = t.announce;
      } else if (typeof a.quiet_from === 'number' && typeof a.quiet_until === 'number' && isQuiet({ quietFrom: a.quiet_from, quietUntil: a.quiet_until })) {
        const countdown = a.countdown_label && a.countdown_date ? { label: a.countdown_label, date: a.countdown_date } : null;
        drawStandby(canvas, { parts: this._config.standby, countdown, clock: this._config.clock, date: this._config.date });
        hint = t.quiet;
      } else if (a.message_id && st.state && st.state !== 'unknown') {
        // A channel: feed symbol and its tag at the bottom, no ring (Patch 79). From a circle this
        // device reads along in: its tag at the bottom and a ring in its colour
        const channel = a.source === 'channel' ? { tag: a.channel_tag || '', color: a.channel_color || '' } : null;
        const circle = !channel && (a.circle_tag || a.circle_color) ? { tag: a.circle_tag || '', color: a.circle_color || '' } : null;
        if (a.kind === 'image') {
          const picture = this._picture(a.message_id, t);
          if (typeof picture === 'string') {
            drawLogo(blank(canvas), 120, 120, 200);
            hint = picture;
          } else {
            drawPicture(canvas, picture, circle && circle.color);
          }
        } else {
          const vault = a.secret_state ? { state: a.secret_state, seats: a.secret_cables || '' } : null;
          window.CircleLayout.render(canvas, { text: st.state, circle, channel, vault });
          if (vault) {
            const how = t[vault.state] || t.cables.replace('{0}', a.secret_right).replace('{1}', a.secret_total);
            hint = `${t.secret} · ${how}`;
          }
        }
      } else {
        drawLogo(blank(canvas), 120, 120, 200);
      }
    }
    if (!st || st.attributes.kind !== 'image') this._pic = null;   // not kept longer than it is shown
    this._hint.textContent = hint;
    // "Im Circle seit" (server from Patch 80): only with a date and if not switched off
    const joined = st && Date.parse(st.attributes.joined_at);
    this._joined.hidden = !(this._config.show_joined && joined);
    this._joined.textContent = this._joined.hidden ? ''
      : t.joined + ' ' + new Date(joined).toLocaleDateString('de-DE', { timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric' });
  }
}

// Visual editor (card configuration dialog): Home Assistant's own ha-form
class CircleCastCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
    if (!window.PagerDisplay) ready.then(() => this._render());   // the formats as examples
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = textsFor(this._hass);
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.addEventListener('value-changed', (ev) => {
        const config = { ...this._config, ...ev.detail.value };
        this._config = config;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this._form);
    }
    this._form.computeLabel = (field) => ({ clock: t.clockFormat, date: t.dateFormat })[field.name] || t[field.name] || field.name;
    const { clockText, dateText } = window.PagerDisplay || {};
    const example = { year: 2026, month: 12, day: 24, wday: 4, hour: 18, minute: 5, second: 30 };
    const choice = (values, text) => ({ select: { mode: 'dropdown', options: values.map((v) => ({ value: v, label: text ? text(example, v) : v })) } });
    this._form.schema = [
      { name: 'entity', required: true, selector: { entity: { filter: { domain: 'sensor', integration: 'circlecast' } } } },
      {
        name: 'standby',
        selector: { select: { multiple: true, mode: 'list', options: STANDBY_PARTS.map((v) => ({ value: v, label: t[v] })) } },
      },
      { name: 'clock', selector: choice(CLOCKS, clockText) },
      { name: 'date', selector: choice(DATES, dateText) },
      { name: 'show_joined', selector: { boolean: {} } },
      { name: 'fullscreen', selector: { boolean: {} } },
    ];
    this._form.hass = this._hass;
    this._form.data = { standby: ['logo', 'clock'], clock: '24h', date: 'full', show_joined: true, fullscreen: false, ...this._config };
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
