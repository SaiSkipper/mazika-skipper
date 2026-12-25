/* Where every 3D scene stands: camera, light and the render loop. The canvas is transparent,
   so the page's own colour is the room, and records stand on a floor that mirrors them.

   Kept light on purpose: simple materials, no shadow maps, everything sent to the graphics card a piece
   at a time before the scene appears, and not a single frame drawn while nothing moves.
   A slow machine loses sharpness only in motion; whatever comes to rest is drawn again at full quality. */
import { DirectionalLight, HemisphereLight, MathUtils, PerspectiveCamera, Scene, WebGLRenderer } from "../vendor/three.min.js?v=8";

export const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Which way the page reads: 1 for left to right, -1 for right to left. */
export const reading = document.documentElement.dir === "rtl" ? -1 : 1;

/* Moves `value` toward `target` the same way at any frame rate. */
export function ease(value, target, speed, dt) {
  return Math.abs(target - value) < 0.0004 ? target : MathUtils.damp(value, target, speed, dt);
}

/* Lets the page breathe between two pieces of heavy work. */
export function pause() {
  return new Promise(function (resolve) {
    const timer = setTimeout(resolve, 60); // frames stop in a hidden tab
    requestAnimationFrame(function () { clearTimeout(timer); setTimeout(resolve); });
  });
}

/* The colour of the whole page. The stylesheet fades from one to the next. */
export function paint(colour) { document.body.style.setProperty("--tone", colour); }

/* Is there a graphics card behind WebGL? With acceleration switched off in the browser's settings, the processor
   draws every pixel. Asked this way, and not by the card's name, because some browsers hide the name. */
function hasGraphicsCard() {
  const gl = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
  if (!gl) return false;
  const free = gl.getExtension("WEBGL_lose_context");
  if (free) free.loseContext();
  return true;
}

const LENS = Math.tan(MathUtils.degToRad(13)); // half of the camera's 26 degrees

export class Stage {
  /* `frame(width, height)` answers how many units high the view is, and at which pixel from the left x = 0 stands. */
  constructor(canvas, frame) {
    this.canvas = canvas;
    this.frame = frame;
    this.light = !hasGraphicsCard(); // the processor is drawing: fewer pixels, and nothing that isn't asked for
    this.slow = false; // too slow to move for as long as a song plays
    this.renderer = new WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    this.best = this.light ? 1 : MathUtils.clamp(devicePixelRatio || 1, 1.5, 2); // how sharp a resting scene is
    this.moving = this.best; // and one in motion
    this.ratio = this.best;
    if (this.light) document.documentElement.classList.add("is-light");

    this.scene = new Scene();
    const key = new DirectionalLight("#ffffff", 1.75);
    key.position.set(-reading * 1.6, 2.4, 6);
    this.scene.add(key, new HemisphereLight("#ffffff", "#b9b2b4", 1.75));

    this.camera = new PerspectiveCamera(26, 1, 0.1, 80);
    this.pointer = { x: 0, y: 0 };
    this.lean = { x: 0, y: 0 };
    this.size = "";
    this.pace = [];
    this.tick = this.tick.bind(this);

    if (!reducedMotion && !this.light && matchMedia("(hover: hover)").matches) {
      canvas.parentElement.addEventListener("pointermove", (event) => {
        this.pointer.x = event.clientX / innerWidth * 2 - 1;
        this.pointer.y = event.clientY / innerHeight * 2 - 1;
        this.wake();
      }, { passive: true });
    }
    new ResizeObserver(() => { this.measure(); this.wake(); }).observe(canvas);
    new IntersectionObserver((entries) => {
      this.onScreen = entries[entries.length - 1].isIntersecting;
      this.wake();
    }).observe(canvas);
    document.addEventListener("visibilitychange", () => { this.wake(); });
    this.measure();
  }

  measure() {
    const width = this.canvas.clientWidth, height = this.canvas.clientHeight;
    if (!width || !height) return;
    const size = [width, height, this.ratio].join();
    if (size !== this.size) { // resizing clears the canvas, so only when it did change
      this.size = size;
      this.renderer.setPixelRatio(this.ratio);
      this.renderer.setSize(width, height, false);
    }
    const view = this.frame(width, height);
    this.distance = view.height / 2 / LENS;
    this.eye = view.eye;
    this.camera.aspect = width / height;
    this.camera.setViewOffset(width, height, width / 2 - view.at, 0, width, height);
  }

  /* Sends pictures and materials to the graphics card one by one, so no single frame has to wait for all of them. */
  async prepare(textures) {
    for (const texture of textures) {
      if (this.light) texture.anisotropy = 2;
      this.renderer.initTexture(texture);
      await pause();
    }
    this.aim(0);
    await this.renderer.compileAsync(this.scene, this.camera);
  }

  aim(dt) {
    this.lean.x = ease(this.lean.x, this.pointer.x, 4, dt);
    this.lean.y = ease(this.lean.y, this.pointer.y, 4, dt);
    const turn = this.lean.x * 0.07, tilt = 0.05 - this.lean.y * 0.025;
    this.camera.position.set(Math.sin(turn) * this.distance, this.eye + Math.sin(tilt) * this.distance, Math.cos(turn) * this.distance);
    this.camera.lookAt(0, this.eye, 0);
    return Math.abs(this.lean.x - this.pointer.x) + Math.abs(this.lean.y - this.pointer.y) > 0.002;
  }

  /* `update(dt)` moves the scene; it returns "still", "moving", or "waiting" (nothing to draw, but ask again). */
  start(update) {
    this.update = update;
    this.wake();
  }

  wake() {
    clearTimeout(this.rest);
    this.rest = 0;
    this.drawn = true; // something changed, so even a still scene is drawn once more
    if (this.running || !this.update || !this.onScreen || document.hidden) return;
    this.running = true;
    this.last = 0;
    this.pace.length = 0;
    requestAnimationFrame(this.tick);
  }

  tick(now) {
    const gap = this.last ? (now - this.last) / 1000 : 1 / 60;
    const dt = Math.min(gap, 0.05);
    this.last = now;
    const state = this.update(dt);
    const still = !this.aim(dt) && state !== "moving";
    if (still) this.settle();
    else {
      clearTimeout(this.rest);
      this.rest = 0;
      this.draw(this.moving);
      this.judge(gap);
    }
    if ((still && state === "still") || !this.onScreen || document.hidden) this.running = false;
    else requestAnimationFrame(this.tick);
  }

  draw(ratio) {
    if (ratio !== this.ratio) { this.ratio = ratio; this.measure(); }
    this.renderer.render(this.scene, this.camera);
    this.drawn = true;
  }

  /* Nothing moves any more: draw the last frame, then leave it on screen as sharp as this screen can show it. */
  settle() {
    if (!this.drawn) return;
    if (!this.rest) this.draw(this.ratio);
    this.drawn = false;
    clearTimeout(this.rest);
    if (this.ratio === this.best) return;
    this.rest = setTimeout(() => {
      this.draw(this.best);
      this.drawn = false;
      this.rest = 0;
    }, 160);
  }

  /* Is this machine keeping up? Judged on half a second of steady frames, by the middle one, so a hiccup
     doesn't count. Long gaps are the browser holding a covered page back, which says nothing about the machine.
     Each step down has to prove itself: when it brings no more frames, the pixels weren't the problem and they come back. */
  judge(gap) {
    if (gap > 0.18) { this.pace.length = 0; return; }
    if (this.pace.push(gap) < 30) return;
    const middle = this.pace.sort(function (a, b) { return a - b; })[15];
    this.pace.length = 0;
    if (this.trial) {
      const helped = middle < this.trial.middle * 0.85;
      if (!helped) this.moving = this.trial.from;
      this.trial = null;
      if (!helped) { this.slow = true; return; }
    }
    if (middle < 0.024 || this.slow) return;
    if (this.moving > 0.7) {
      this.trial = { from: this.moving, middle: middle };
      this.moving = this.moving > 1 ? 1 : 0.7;
    } else this.slow = true;
  }
}
