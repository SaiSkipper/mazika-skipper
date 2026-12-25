/* A record sleeve you can hold: the cover, a back with the listener's story, a disc that slides
   out of the side, and all of it mirrored in the floor. Every 3D scene on the site is built from it. */
import {
  BoxGeometry, CanvasTexture, CircleGeometry, Color, CylinderGeometry, Group, Mesh, MeshLambertMaterial, PlaneGeometry, RingGeometry,
  SRGBColorSpace
} from "../vendor/three.min.js?v=8";

export const SLEEVE = 2;
const THICKNESS = 0.05;
const DISC = 0.93;
const RTL_LETTER = /[\u0590-\u08ff\ufb1d-\ufefc]/;
const LETTER = /\p{L}/u;
const TITLE = "Zain, sans-serif";

const images = new Map();
export function loadImage(url) {
  if (!url) return Promise.resolve(null);
  if (!images.has(url)) {
    images.set(url, new Promise(function (resolve) {
      const image = new Image();
      // Covers on other sites can only be drawn if that site allows it; otherwise the printed sleeve is used.
      image.crossOrigin = "anonymous";
      image.onload = function () { resolve(image); };
      image.onerror = function () { resolve(null); };
      image.src = url;
    }));
  }
  return images.get(url);
}

function isRtl(text) {
  const first = LETTER.exec(text);
  return Boolean(first && RTL_LETTER.test(first[0]));
}

function wrap(ctx, text, width, maxLines) {
  const lines = [];
  text.split(/\r?\n/).forEach(function (paragraph) {
    let line = "";
    paragraph.split(/\s+/).filter(Boolean).forEach(function (word) {
      const longer = line ? line + " " + word : word;
      if (line && ctx.measureText(longer).width > width) { lines.push(line); line = word; } else line = longer;
    });
    if (line) lines.push(line);
  });
  if (lines.length > maxLines) {
    lines.length = maxLines;
    lines[maxLines - 1] += "…";
  }
  return lines;
}

function writeLines(ctx, text, options) {
  const rtl = isRtl(text);
  ctx.direction = rtl ? "rtl" : "ltr";
  ctx.textAlign = "start";
  let y = options.y;
  wrap(ctx, text, options.width, options.lines).forEach(function (line) {
    ctx.fillText(line, rtl ? options.x + options.width : options.x, y, options.width);
    y += options.leading;
  });
  return y;
}

function drawCover(ctx, image, size) {
  const scale = Math.max(size / image.width, size / image.height);
  const w = image.width * scale, h = image.height * scale;
  ctx.drawImage(image, (size - w) / 2, (size - h) / 2, w, h);
}

function face(pixels) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = pixels;
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 8;
  return { canvas: canvas, ctx: canvas.getContext("2d"), texture: texture };
}

function onThousand(ctx, draw) {
  ctx.save();
  ctx.scale(ctx.canvas.width / 1000, ctx.canvas.width / 1000);
  draw();
  ctx.restore();
}

/* A song without a cover gets one set in type alone: the title as large as it fits, the artist at the foot.
   .cover-type in the stylesheet is the same design. */
function printFront(target, data, cover) {
  const ctx = target.ctx;
  onThousand(ctx, function () {
    ctx.fillStyle = data.ground;
    ctx.fillRect(0, 0, 1000, 1000);
    if (cover) { drawCover(ctx, cover, 1000); return; }
    // The grooves of the record inside, pressed into the card.
    ctx.strokeStyle = data.ink;
    ctx.globalAlpha = 0.1;
    ctx.lineWidth = 2;
    for (let r = 170; r < 1500; r += 34) { ctx.beginPath(); ctx.arc(1000, 1000, r, 0, Math.PI * 2); ctx.stroke(); }
    ctx.globalAlpha = 1;
    const title = data.title || "";
    const size = title.length <= 8 ? 260 : title.length <= 15 ? 190 : 140;
    ctx.fillStyle = data.ink;
    ctx.textBaseline = "alphabetic";
    ctx.font = "800 " + size + "px " + TITLE;
    writeLines(ctx, title, { x: 70, y: 60 + size * 0.8, width: 860, leading: size * 0.92, lines: size > 140 ? 3 : 4 });
    ctx.font = "400 58px " + TITLE;
    writeLines(ctx, data.artist || "", { x: 72, y: 925, width: 856, leading: 60, lines: 1 });
  });
  target.texture.needsUpdate = true;
}

function printBack(target, data) {
  const ctx = target.ctx;
  onThousand(ctx, function () {
    ctx.fillStyle = "#" + new Color(data.room).lerp(new Color("#ffffff"), 0.022).getHexString();
    ctx.fillRect(0, 0, 1000, 1000);
    ctx.fillStyle = "#f7f1ee";
    ctx.textBaseline = "alphabetic";
    ctx.font = "800 84px " + TITLE;
    let y = writeLines(ctx, data.title || "", { x: 80, y: 140, width: 840, leading: 84, lines: 1 });
    ctx.font = "400 50px " + TITLE;
    writeLines(ctx, data.story || "", { x: 80, y: y + 30, width: 840, leading: 68, lines: 8 });
    if (data.by) writeLines(ctx, data.by, { x: 80, y: 915, width: 840, leading: 60, lines: 1 });
  });
  target.texture.needsUpdate = true;
}

/* The disc's face is painted once and shared by every sleeve: fine grooves, and the two bright
   wedges light makes on vinyl. The wedges stay put while only the label turns, as on a real record. */
let vinyl;
function vinylMaterial() {
  if (vinyl) return vinyl;
  const size = 768, half = size / 2;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#131115";
  ctx.fillRect(0, 0, size, size);
  const light = ctx.createConicGradient(-0.5, half, half);
  [[0, 0], [0.04, 0.28], [0.075, 0.8], [0.11, 0.28], [0.17, 0], [0.5, 0], [0.54, 0.22], [0.575, 0.6], [0.61, 0.22], [0.67, 0], [1, 0]]
    .forEach(function (stop) { light.addColorStop(stop[0], "rgba(255, 244, 228, " + stop[1] + ")"); });
  ctx.fillStyle = light;
  ctx.fillRect(0, 0, size, size);
  for (let r = size * 0.17; r < half; r += 1.5) {
    const gap = [0.25, 0.33, 0.41].some(function (at) { return Math.abs(r / size - at) < 0.0035; });
    ctx.strokeStyle = gap ? "rgba(0, 0, 0, .75)" : "rgba(0, 0, 0, " + (0.18 + 0.3 * Math.abs(Math.sin(r * 2.7))) + ")";
    ctx.lineWidth = gap ? 2.5 : 0.9;
    ctx.beginPath();
    ctx.arc(half, half, r, 0, Math.PI * 2);
    ctx.stroke();
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 8;
  vinyl = new MeshLambertMaterial({ map: texture });
  return vinyl;
}

/* Things every sleeve can share. */
const shared = {};
function share(name, make) {
  return shared[name] || (shared[name] = make());
}

/* The same shape for the mirror image in the floor: strongest where it touches the floor, gone a little further on. */
function fading(geometry) {
  const at = geometry.attributes.position, colours = new Float32Array(at.count * 4);
  for (let i = 0; i < at.count; i++) {
    colours.set([1, 1, 1, Math.max(0, 0.4 * (1 - (at.getY(i) + SLEEVE / 2) / 0.5))], i * 4);
  }
  geometry.setAttribute("color", new at.constructor(colours, 4));
  return geometry;
}
function mirrored(texture) {
  return new MeshLambertMaterial({ map: texture, transparent: true, vertexColors: true, depthWrite: false });
}

export class Sleeve {
  /* `pixels` is the size of the printed faces. Only a sleeve that can be turned over needs a `back`. */
  constructor(data, pixels, turns) {
    this.data = data;
    this.front = face(pixels);
    this.back = turns ? face(pixels) : null;
    this.label = face(256);
    this.edge = new MeshLambertMaterial();
    const front = new MeshLambertMaterial({ map: this.front.texture });
    const back = turns ? new MeshLambertMaterial({ map: this.back.texture }) : this.edge;

    this.group = new Group();
    this.solid = new Group();
    this.image = new Group(); // in the floor
    this.image.scale.y = -1;
    this.group.add(this.solid, this.image);

    this.body = new Mesh(
      share("body", function () { return new BoxGeometry(SLEEVE, SLEEVE, THICKNESS); }),
      [this.edge, this.edge, this.edge, this.edge, front, back]
    );
    const flat = share("flat", function () { return fading(new PlaneGeometry(SLEEVE, SLEEVE, 1, 12)); });
    const below = new Mesh(flat, mirrored(this.front.texture));
    below.position.z = THICKNESS / 2;
    this.solid.add(this.body);
    this.image.add(below);
    this.lit = [front, below.material];
    if (turns) {
      const behind = new Mesh(flat, mirrored(this.back.texture));
      behind.position.z = -THICKNESS / 2;
      behind.rotation.y = Math.PI;
      this.image.add(behind);
    }

    this.disc = new Group();
    this.disc.add(new Mesh(
      share("rim", function () { return new CylinderGeometry(DISC, DISC, 0.016, 96, 1, true).rotateX(Math.PI / 2); }),
      share("rimColour", function () { return new MeshLambertMaterial({ color: "#0b0a0c" }); })
    ));
    const grooves = share("grooves", function () { return new CircleGeometry(DISC, 96); });
    const paper = share("label", function () { return new RingGeometry(0.03, 0.32, 64); });
    const labelMaterial = new MeshLambertMaterial({ map: this.label.texture });
    this.labels = [];
    [0, Math.PI].forEach(function (turn) {
      const side = new Group();
      const record = new Mesh(grooves, vinylMaterial());
      record.position.z = 0.0085;
      const label = new Mesh(paper, labelMaterial);
      label.position.z = 0.0105;
      side.add(record, label);
      side.rotation.y = turn;
      this.disc.add(side);
      this.labels.push(label);
    }, this);
    this.discImage = new Mesh(
      share("discImage", function () { return fading(new CircleGeometry(DISC, 64)); }),
      share("discImageColour", function () { return mirrored(vinylMaterial().map); })
    );
    this.disc.visible = this.discImage.visible = false;
    this.solid.add(this.disc);
    this.image.add(this.discImage);
  }

  /* Prints the sleeve again after `data` changes. Resolves once it is painted. */
  async print() {
    const data = this.data, turn = this.turn = (this.turn || 0) + 1;
    const words = (data.title || "") + (data.artist || "") + (data.story || "") + (data.by || "") + " …";
    const loaded = await Promise.all([
      loadImage(data.cover),
      document.fonts.load("800 100px Zain", words).catch(function () {}),
      document.fonts.load("400 50px Zain", words).catch(function () {})
    ]);
    if (turn !== this.turn) return; // typed over while loading
    const cover = loaded[0];
    printFront(this.front, data, cover);
    if (this.back) printBack(this.back, data);
    this.edge.color = new Color(cover ? data.room : data.ground).lerp(new Color("#ffffff"), 0.12);
    const label = this.label;
    label.ctx.fillStyle = data.ground;
    label.ctx.fillRect(0, 0, 256, 256);
    if (cover) drawCover(label.ctx, cover, 256);
    label.texture.needsUpdate = true;
  }

  get textures() {
    return [this.front, this.back, this.label].filter(Boolean).map(function (side) { return side.texture; });
  }

  /* 1 = in full light, 0 = black. */
  shade(amount) { this.lit.forEach(function (material) { material.color.setScalar(amount); }); }

  /* Where it stands on the floor. `lift` is the height of its lower edge. */
  stand(x, z, turn, lift) {
    this.group.position.set(x, 0, z);
    this.group.rotation.y = turn;
    this.solid.position.y = SLEEVE / 2 + lift;
    this.image.position.y = -SLEEVE / 2 - lift;
  }

  /* 0 = inside the sleeve, 1 = out. `side` is -1 for left, 1 for right. */
  slideDisc(amount, side) {
    this.disc.visible = this.discImage.visible = Math.abs(amount) > 0.002;
    this.disc.position.x = this.discImage.position.x = side * amount * 0.98;
  }

  spin(angle) { this.labels[0].rotation.z = angle; this.labels[1].rotation.z = -angle; }
}
