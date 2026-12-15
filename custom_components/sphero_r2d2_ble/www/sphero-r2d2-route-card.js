/*
 * Sphero R2-D2 route card.
 *
 * Draw a route from the droid's starting spot and send it to the
 * sphero_r2d2_ble.drive_path service. Shipped with the sphero_r2d2_ble
 * integration and loaded automatically on every dashboard.
 *
 * type: custom:sphero-r2d2-route-card
 * device_id: abc123            # optional: only needed with more than one droid
 * area_cm: 200                  # width of the drawing area in centimetres
 * grid_cm: 25                   # grid spacing
 * speed: 80                     # default speed (1-255)
 * full_speed_cm_s: 100          # calibration: cm/s at speed 255
 */

const DOMAIN = "sphero_r2d2_ble";
const CARD_VERSION = "0.5.0";
const MAX_POINTS = 200;
const TURN_DELAY_S = 0.8;
const TURN_IN_PLACE_DEGREES = 60; // Mirrors route.TURN_IN_PLACE_DEGREES.
const START_TURN_DEGREES = 20; // Mirrors route.START_TURN_DEGREES.
const MIN_POINT_SPACING_CM = 4; // Mirrors route.MIN_POINT_SPACING_CM.
const PREPARE_S = 1.5;

const DEFAULTS = {
  area_cm: 200,
  grid_cm: 25,
  speed: 80,
  full_speed_cm_s: 100,
};

// Ramer-Douglas-Peucker simplification of [{x, y}] (any units).
function simplify(points, tolerance) {
  if (points.length < 3) return points.slice();
  const sqTol = tolerance * tolerance;
  const keep = new Uint8Array(points.length);
  keep[0] = keep[points.length - 1] = 1;
  const stack = [[0, points.length - 1]];
  while (stack.length) {
    const [first, last] = stack.pop();
    let maxDist = 0;
    let index = -1;
    const a = points[first];
    const b = points[last];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const lenSq = dx * dx + dy * dy;
    for (let i = first + 1; i < last; i++) {
      const p = points[i];
      let t = lenSq ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq : 0;
      t = Math.max(0, Math.min(1, t));
      const ex = a.x + t * dx - p.x;
      const ey = a.y + t * dy - p.y;
      const d = ex * ex + ey * ey;
      if (d > maxDist) {
        maxDist = d;
        index = i;
      }
    }
    if (maxDist > sqTol && index > 0) {
      keep[index] = 1;
      stack.push([first, index], [index, last]);
    }
  }
  return points.filter((_, i) => keep[i]);
}

function headingBetween(a, b) {
  // Plan coordinates: +x right, +y forward.
  const deg = (Math.atan2(b.x - a.x, b.y - a.y) * 180) / Math.PI;
  return ((Math.round(deg) % 360) + 360) % 360;
}

function headingChange(a, b) {
  const diff = Math.abs(a - b) % 360;
  return Math.min(diff, 360 - diff);
}

class SpheroR2D2RouteCard extends HTMLElement {
  static getStubConfig() {
    return { ...DEFAULTS };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "device_id", selector: { device: { integration: DOMAIN } } },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "area_cm", selector: { number: { min: 50, max: 2000, step: 10, mode: "box", unit_of_measurement: "cm" } } },
            { name: "grid_cm", selector: { number: { min: 5, max: 200, step: 5, mode: "box", unit_of_measurement: "cm" } } },
            { name: "speed", selector: { number: { min: 1, max: 255, mode: "slider" } } },
            { name: "full_speed_cm_s", selector: { number: { min: 5, max: 1000, mode: "box", unit_of_measurement: "cm/s" } } },
          ],
        },
      ],
      computeLabel: (s) =>
        ({
          device_id: "Droid (only needed if you have more than one)",
          area_cm: "Drawing area width",
          grid_cm: "Grid spacing",
          speed: "Default speed",
          full_speed_cm_s: "Speed at 255 (calibration)",
        })[s.name],
    };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._strokes = []; // Each stroke: array of {x, y} in plan cm.
    this._drawing = null;
    this._progress = null;
    this._size = 0;
    this._built = false;
  }

  setConfig(config) {
    this._config = { ...DEFAULTS, ...(config || {}) };
    for (const key of ["area_cm", "grid_cm", "speed", "full_speed_cm_s"]) {
      const value = Number(this._config[key]);
      if (!Number.isFinite(value) || value <= 0) {
        throw new Error(`${key} must be a positive number`);
      }
      this._config[key] = value;
    }
    this._speed = Math.max(1, Math.min(255, Math.round(this._config.speed)));
    if (this._built) {
      this._speedInput.value = this._speed;
      this._update();
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._updateStatus();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    if (this._built && !this._resizeObserver) this._observe();
  }

  disconnectedCallback() {
    this._resizeObserver?.disconnect();
    this._resizeObserver = null;
    cancelAnimationFrame(this._raf);
  }

  // ------------------------------------------------------------ droid lookup

  _droidEntities() {
    const entities = this._hass?.entities || {};
    // device_id is the current option; entity is still accepted from 0.5.0 configs.
    let deviceId = this._config.device_id || entities[this._config.entity]?.device_id;
    if (!deviceId) {
      const first = Object.values(entities).find((e) => e.platform === DOMAIN && e.device_id);
      deviceId = first?.device_id;
    }
    if (!deviceId) return null;
    const own = Object.values(entities).filter(
      (e) => e.platform === DOMAIN && e.device_id === deviceId,
    );
    const byKey = (key) => own.find((e) => e.translation_key === key)?.entity_id;
    return {
      target: own[0]?.entity_id,
      deviceId,
      driving: byKey("driving"),
      connected: byKey("connected"),
    };
  }

  // ------------------------------------------------------------------- layout

  _build() {
    this._built = true;
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 12px 16px 16px; color: var(--primary-text-color); }
        .header { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
        .title { font-size: 1.1em; font-weight: 500; }
        .status { font-size: 0.85em; color: var(--secondary-text-color); white-space: nowrap; }
        .status.driving { color: var(--primary-color); font-weight: 500; }
        .canvas-wrap { position: relative; width: 100%; aspect-ratio: 1 / 1; border-radius: 12px; overflow: hidden;
          background: var(--secondary-background-color); touch-action: none; user-select: none; }
        canvas { position: absolute; inset: 0; width: 100%; height: 100%; cursor: crosshair; }
        .hint { position: absolute; left: 0; right: 0; top: 12px; text-align: center; font-size: 0.85em;
          color: var(--secondary-text-color); pointer-events: none; }
        .stats { display: flex; justify-content: space-between; font-size: 0.85em; color: var(--secondary-text-color); margin: 8px 2px 4px; }
        .speed { display: flex; align-items: center; gap: 10px; margin: 4px 0 10px; font-size: 0.9em; }
        .speed input { flex: 1; accent-color: var(--primary-color); }
        .speed output { min-width: 2.5em; text-align: right; font-variant-numeric: tabular-nums; }
        .buttons { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
        button { font: inherit; font-size: 0.9em; padding: 10px 6px; border-radius: 10px; cursor: pointer;
          border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
        button:disabled { opacity: 0.4; cursor: default; }
        button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: transparent; font-weight: 500; }
        button.stop { background: var(--error-color, #db4437); color: #fff; border-color: transparent; font-weight: 500; }
        .error { color: var(--error-color, #db4437); font-size: 0.85em; margin-top: 8px; min-height: 1.2em; }
      </style>
      <ha-card>
        <div class="header">
          <div class="title">R2-D2 route</div>
          <div class="status" id="status"></div>
        </div>
        <div class="canvas-wrap" id="wrap">
          <canvas id="canvas"></canvas>
          <div class="hint" id="hint">Draw a path from R2-D2. The arrow is the way it faces.</div>
        </div>
        <div class="stats"><span id="distance"></span><span id="time"></span></div>
        <label class="speed">Speed <input id="speed" type="range" min="1" max="255" step="1"><output id="speedOut"></output></label>
        <div class="buttons">
          <button id="undo">Undo</button>
          <button id="clear">Clear</button>
          <button id="stop" class="stop">Stop</button>
          <button id="drive" class="primary">Drive</button>
        </div>
        <div class="error" id="error"></div>
      </ha-card>`;
    const $ = (id) => this.shadowRoot.getElementById(id);
    this._canvas = $("canvas");
    this._wrap = $("wrap");
    this._speedInput = $("speed");
    this._speedInput.value = this._speed;
    this._speedInput.addEventListener("input", () => {
      this._speed = Number(this._speedInput.value);
      this._update();
    });
    $("undo").addEventListener("click", () => {
      this._strokes.pop();
      this._update();
    });
    $("clear").addEventListener("click", () => {
      this._strokes = [];
      this._update();
    });
    $("drive").addEventListener("click", () => this._drive());
    $("stop").addEventListener("click", () => this._stop());
    this._canvas.addEventListener("pointerdown", (ev) => this._pointerDown(ev));
    this._canvas.addEventListener("pointermove", (ev) => this._pointerMove(ev));
    this._canvas.addEventListener("pointerup", (ev) => this._pointerUp(ev));
    this._canvas.addEventListener("pointercancel", (ev) => this._pointerUp(ev));
    this._observe();
    this._update();
  }

  _observe() {
    this._resizeObserver = new ResizeObserver(() => this._resize());
    this._resizeObserver.observe(this._wrap);
  }

  _resize() {
    const rect = this._wrap.getBoundingClientRect();
    if (!rect.width) return;
    const dpr = window.devicePixelRatio || 1;
    this._size = rect.width;
    this._canvas.width = Math.round(rect.width * dpr);
    this._canvas.height = Math.round(rect.width * dpr);
    this._draw();
  }

  // ------------------------------------------------------------ coordinates

  get _scale() {
    return this._size / this._config.area_cm; // px per cm
  }

  // The droid starts horizontally centred, a fifth of the way up from the bottom.
  get _originPx() {
    return { x: this._size / 2, y: this._size * 0.8 };
  }

  _toPlan(px) {
    const o = this._originPx;
    return { x: (px.x - o.x) / this._scale, y: (o.y - px.y) / this._scale };
  }

  _toPx(p) {
    const o = this._originPx;
    return { x: o.x + p.x * this._scale, y: o.y - p.y * this._scale };
  }

  _eventPx(ev) {
    const rect = this._canvas.getBoundingClientRect();
    return { x: ev.clientX - rect.left, y: ev.clientY - rect.top };
  }

  _lastPoint() {
    for (let i = this._strokes.length - 1; i >= 0; i--) {
      const stroke = this._strokes[i];
      if (stroke.length) return stroke[stroke.length - 1];
    }
    return { x: 0, y: 0 };
  }

  // ------------------------------------------------------------------ input

  _pointerDown(ev) {
    if (this._isDriving()) return;
    ev.preventDefault();
    this._canvas.setPointerCapture(ev.pointerId);
    const start = this._lastPoint();
    this._drawing = [start, this._toPlan(this._eventPx(ev))];
    this._strokes.push(this._drawing);
    this._update();
  }

  _pointerMove(ev) {
    if (!this._drawing) return;
    const p = this._toPlan(this._eventPx(ev));
    const last = this._drawing[this._drawing.length - 1];
    if (Math.hypot(p.x - last.x, p.y - last.y) * this._scale >= 3) {
      this._drawing.push(p);
      this._update();
    }
  }

  _pointerUp() {
    if (!this._drawing) return;
    const stroke = this._drawing;
    this._drawing = null;
    // Generous tolerance: hand-drawn wobble becomes a few long, smooth legs.
    const simplified = simplify(stroke, Math.max(2, this._config.area_cm / 100));
    this._strokes[this._strokes.length - 1] = simplified;
    if (this._routePoints().length > MAX_POINTS) {
      this._strokes.pop();
      this._showError(`Route is limited to ${MAX_POINTS} points. Try a simpler path.`);
    }
    this._update();
  }

  // ----------------------------------------------------------------- route

  _routePoints() {
    const all = this._strokes.flat();
    const points = [{ x: 0, y: 0 }];
    all.forEach((p, i) => {
      const last = points[points.length - 1];
      const min = i === all.length - 1 ? 1 : MIN_POINT_SPACING_CM;
      if (Math.hypot(p.x - last.x, p.y - last.y) >= min) points.push(p);
    });
    return points;
  }

  _plan() {
    // Mirrors route.plan_route() so the estimate matches what the droid does.
    const points = this._routePoints();
    const velocity = (this._config.full_speed_cm_s * this._speed) / 255;
    const legs = [];
    let distance = 0;
    let seconds = PREPARE_S;
    let heading = 0;
    for (let i = 1; i < points.length; i++) {
      const length = Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
      const next = headingBetween(points[i - 1], points[i]);
      const turn =
        headingChange(heading, next) >= (legs.length === 0 ? START_TURN_DEGREES : TURN_IN_PLACE_DEGREES);
      const duration = length / velocity;
      seconds += duration + (turn ? TURN_DELAY_S : 0);
      legs.push({ from: points[i - 1], to: points[i], start: seconds - duration, duration });
      distance += length;
      heading = next;
    }
    return { points, legs, distance, seconds };
  }

  async _drive() {
    const plan = this._plan();
    const droid = this._droidEntities();
    if (!droid) return this._showError("No Sphero R2-D2 found. Set the card's entity option.");
    if (plan.points.length < 2) return this._showError("Draw a route first.");
    this._showError("");
    const points = plan.points.map((p) => [Math.round(p.x * 10) / 10, Math.round(p.y * 10) / 10]);
    try {
      await this._hass.callService(DOMAIN, "drive_path", {
        points,
        speed: this._speed,
        full_speed_cm_s: this._config.full_speed_cm_s,
        device_id: droid.deviceId,
      });
      this._startProgress(plan);
    } catch (err) {
      this._showError(err?.message || String(err));
    }
  }

  async _stop() {
    const droid = this._droidEntities();
    this._stopProgress();
    if (!droid) return;
    try {
      await this._hass.callService(DOMAIN, "stop", { device_id: droid.deviceId });
    } catch (err) {
      this._showError(err?.message || String(err));
    }
  }

  _isDriving() {
    const droid = this._droidEntities();
    return droid?.driving ? this._hass.states[droid.driving]?.state === "on" : false;
  }

  // Estimated position along the route while the droid drives it.
  _startProgress(plan) {
    this._progress = { plan, started: performance.now(), sawDriving: false };
    const tick = () => {
      if (!this._progress) return;
      const elapsed = (performance.now() - this._progress.started) / 1000;
      if (elapsed > plan.seconds + 3) return this._stopProgress();
      this._draw();
      this._raf = requestAnimationFrame(tick);
    };
    cancelAnimationFrame(this._raf);
    this._raf = requestAnimationFrame(tick);
  }

  _stopProgress() {
    this._progress = null;
    cancelAnimationFrame(this._raf);
    this._draw();
  }

  _progressPoint() {
    if (!this._progress) return null;
    const { plan, started } = this._progress;
    const t = (performance.now() - started) / 1000;
    let point = plan.points[0];
    for (const leg of plan.legs) {
      if (t < leg.start) break;
      const f = Math.min(1, (t - leg.start) / leg.duration);
      point = { x: leg.from.x + (leg.to.x - leg.from.x) * f, y: leg.from.y + (leg.to.y - leg.from.y) * f };
    }
    return point;
  }

  // ---------------------------------------------------------------- render

  _update() {
    if (!this._built) return;
    const plan = this._plan();
    const $ = (id) => this.shadowRoot.getElementById(id);
    $("speedOut").textContent = this._speed;
    $("hint").style.display = this._strokes.length ? "none" : "";
    const hasRoute = plan.points.length > 1;
    $("distance").textContent = hasRoute ? `${(plan.distance / 100).toFixed(2)} m` : "";
    $("time").textContent = hasRoute ? `≈ ${plan.seconds.toFixed(1)} s` : "";
    $("undo").disabled = !this._strokes.length;
    $("clear").disabled = !this._strokes.length;
    this._updateStatus();
    this._draw();
  }

  _updateStatus() {
    if (!this._built || !this._hass) return;
    const droid = this._droidEntities();
    const status = this.shadowRoot.getElementById("status");
    const driving = this._isDriving();
    if (this._progress && driving) this._progress.sawDriving = true;
    if (this._progress?.sawDriving && !driving) this._stopProgress();
    let text = "";
    if (!droid) text = "No droid found";
    else if (driving) text = "Driving…";
    else if (droid.connected) {
      text = this._hass.states[droid.connected]?.state === "on" ? "Connected" : "Not connected";
    }
    status.textContent = text;
    status.classList.toggle("driving", driving);
    this.shadowRoot.getElementById("drive").disabled = !droid || driving || this._plan().points.length < 2;
  }

  _showError(message) {
    if (this._built) this.shadowRoot.getElementById("error").textContent = message;
  }

  _draw() {
    const canvas = this._canvas;
    if (!canvas || !this._size) return;
    const ctx = canvas.getContext("2d");
    const dpr = canvas.width / this._size;
    const css = getComputedStyle(this);
    const color = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    const primary = color("--primary-color", "#03a9f4");
    const divider = color("--divider-color", "rgba(127,127,127,0.25)");
    const text = color("--secondary-text-color", "#888");

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, this._size, this._size);

    // Grid, aligned to the droid's start.
    const step = this._config.grid_cm * this._scale;
    const o = this._originPx;
    ctx.strokeStyle = divider;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = o.x % step; x <= this._size; x += step) {
      ctx.moveTo(Math.round(x) + 0.5, 0);
      ctx.lineTo(Math.round(x) + 0.5, this._size);
    }
    for (let y = o.y % step; y <= this._size; y += step) {
      ctx.moveTo(0, Math.round(y) + 0.5);
      ctx.lineTo(this._size, Math.round(y) + 0.5);
    }
    ctx.stroke();
    ctx.fillStyle = text;
    ctx.font = "11px sans-serif";
    ctx.fillText(`grid ${this._config.grid_cm} cm`, 8, this._size - 8);

    // Route.
    const points = this._routePoints().map((p) => this._toPx(p));
    if (points.length > 1) {
      ctx.strokeStyle = primary;
      ctx.lineWidth = 4;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(points[0].x, points[0].y);
      for (const p of points.slice(1)) ctx.lineTo(p.x, p.y);
      ctx.stroke();
      const end = points[points.length - 1];
      ctx.fillStyle = primary;
      ctx.beginPath();
      ctx.arc(end.x, end.y, 6, 0, Math.PI * 2);
      ctx.fill();
    }

    // Droid at the start, facing up.
    this._drawDroid(ctx, o, primary, text);

    // Estimated position while driving.
    const at = this._progressPoint();
    if (at) {
      const p = this._toPx(at);
      ctx.fillStyle = color("--accent-color", "#ff9800");
      ctx.beginPath();
      ctx.arc(p.x, p.y, 8, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  _drawDroid(ctx, o, primary, text) {
    const r = 14;
    ctx.fillStyle = "rgba(255,255,255,0.9)";
    ctx.strokeStyle = text;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(o.x, o.y, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = primary;
    ctx.beginPath();
    ctx.arc(o.x, o.y, r * 0.45, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = text;
    ctx.beginPath();
    ctx.moveTo(o.x, o.y - r - 12);
    ctx.lineTo(o.x - 7, o.y - r - 2);
    ctx.lineTo(o.x + 7, o.y - r - 2);
    ctx.closePath();
    ctx.fill();
  }
}

if (!customElements.get("sphero-r2d2-route-card")) {
  customElements.define("sphero-r2d2-route-card", SpheroR2D2RouteCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "sphero-r2d2-route-card",
    name: "Sphero R2-D2 route",
    description: "Draw a route and have R2-D2 drive it.",
    preview: false,
    documentationURL: "https://github.com/FutureGUIs/sphero_r2d2_ble",
  });
  console.info(`%c SPHERO-R2D2-ROUTE-CARD %c ${CARD_VERSION} `, "background:#1565c0;color:#fff", "");
}
