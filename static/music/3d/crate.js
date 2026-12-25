/* The home page: ten records standing in line on a polished floor. The front one faces you, large, and the page
   takes its colour. A skip slides it away and the next one turns to the front; the last place is refilled from
   the start, so the line never ends. Each skip plays the song that comes to the front, and the line hops to it. */
import { MathUtils, Raycaster, Vector2 } from "../vendor/three.min.js?v=8";
import { Player } from "./player.js?v=8";
import { SLEEVE, Sleeve, loadImage } from "./sleeve.js?v=8";
import { Stage, ease, paint, pause, reading, reducedMotion } from "./stage.js?v=8";

const smooth = MathUtils.smoothstep;

/* The front record's edge lines up with the text under it, whatever the width of the page. */
function frame(width, height) {
  const units = 2.86, scale = height / units;
  const edge = parseFloat(getComputedStyle(document.querySelector(".crate-deck")).marginInlineStart) + scale * SLEEVE / 2;
  return { height: units, eye: 0.88, at: reading > 0 ? edge : width - edge };
}

async function open(crate) {
  const items = Array.from(crate.querySelectorAll("[data-title]"));
  const canvas = crate.querySelector("canvas");
  const count = items.length;
  if (!count) return;
  const stage = new Stage(canvas, frame);
  if (stage.light) items.forEach(function (item) { item.dataset.cover = item.dataset.cover.replace("/1000x1000bb", "/600x600bb"); });
  items.forEach(function (item) { loadImage(item.dataset.cover); }); // all at once; they are printed one by one below

  const sleeves = items.map(function (item, index) {
    const sleeve = new Sleeve(Object.assign({}, item.dataset), stage.light ? 640 : 1024, false);
    sleeve.body.userData.index = index;
    sleeve.hover = 0;
    sleeve.entered = 0; // glides in once it is printed
    sleeve.group.visible = false;
    stage.scene.add(sleeve.group);
    return sleeve;
  });
  // One sleeve at a time, with a breath in between: the page stays smooth while they are being printed.
  async function bring(sleeve) {
    await pause();
    await sleeve.print();
    sleeve.group.visible = true;
    sleeve.disc.visible = sleeve.discImage.visible = true; // so that its materials are made ready too
    await stage.prepare(sleeve.textures);
    if (reducedMotion) sleeve.entered = 1;
    sleeve.ready = true;
    stage.wake();
  }
  // The front one opens the show; the line behind it fills up while it is already there.
  await bring(sleeves[0]);

  const last = count - 1;
  let target = 0, offset = 0, active = 0, hovered = -1, out = 0, angle = 0, speed = 0;
  const jumps = sleeves.map(function () { return 0; });
  let intro = reducedMotion ? 1 : 0;

  /* Slot 0 is the front, 1 and up stand in line behind it, and -1 has left the page. */
  function place(sleeve, index, dt) {
    let slot = MathUtils.euclideanModulo(index - offset, count);
    if (slot > last) {
      // From leaving at the front to taking its place at the far end, which happens out of sight.
      const gone = count - slot;
      slot = gone < 0.62 ? -gone / 0.62 : last + (1 - (gone - 0.62) / 0.38) * 4;
    }
    const line = Math.max(0, slot - 1), leaving = Math.max(0, -slot);
    const turned = slot > 0 ? smooth(slot, 0, 1) : 0;
    const order = MathUtils.euclideanModulo(index - active, count);
    if (sleeve.ready) sleeve.entered = Math.min(1, sleeve.entered + dt / 1.1);
    const late = Math.pow(1 - sleeve.entered, 3);
    sleeve.hover = ease(sleeve.hover, hovered === index && slot > 0.5 ? 1 : 0, 12, dt);
    const x = turned * 2.78 + line * 0.8 - leaving * leaving * 5.5 + late * 7;
    const z = -turned * 0.75 - line * 0.5 + leaving * 0.5;
    sleeve.stand(reading * x, z, -reading * (turned * 1.02 - leaving * 0.5), jumps[order] * turned * 0.26 + sleeve.hover * 0.1);
    sleeve.shade(1 - 0.075 * Math.min(8, Math.max(0, slot)) + sleeve.hover * 0.1);
    sleeve.slideDisc(index === active && intro === 1 ? out * (1 - turned) : 0, reading);
  }

  function show(index) {
    items[active].classList.remove("is-active");
    active = index;
    items[active].classList.add("is-active");
    paint(items[active].dataset.room);
  }

  /* Hears the song in front. `wait` lets a quick run of skips pass in silence. */
  function hear(wait) {
    player.follow(items[active].dataset.preview, wait);
    drawProgress(0);
  }

  function skip(steps) {
    if (count < 2) return;
    intro = 1;
    target += steps;
    show(MathUtils.euclideanModulo(target, count));
    if (reducedMotion) offset = target;
    out = reducedMotion ? 1 : 0;
    hear(320);
    stage.wake();
  }

  // The sound button: a ring that fills as the preview plays, and a line that says what is going on.
  const button = crate.querySelector("[data-sound]"), ring = button.querySelector("[data-ring]");
  const note = crate.querySelector("[data-sound-note]"), link = crate.querySelector("[data-sound-link]");
  function drawProgress(amount) { ring.style.strokeDashoffset = String(1 - amount); }
  const player = new Player(function (state) {
    const busy = state === "playing" || state === "loading";
    button.dataset.state = state;
    button.setAttribute("aria-label", busy ? button.dataset.stop : button.dataset.play);
    button.title = busy ? button.dataset.stop : button.dataset.play;
    note.textContent = note.dataset[state] || "";
    link.hidden = state !== "playing" || !player.link;
    if (!link.hidden) link.href = player.link;
    if (state !== "playing") drawProgress(state === "ended" ? 1 : 0);
    if (state === "playing" || state === "missing") readyNext();
    stage.wake();
  });
  // The next song is fetched ahead, so it starts right with the skip. Not for listeners who keep the sound off,
  // or who asked their browser to save data.
  function readyNext() {
    if (!player.on || (navigator.connection && navigator.connection.saveData)) return;
    player.fetch(items[(active + 1) % count].dataset.preview).catch(function () {});
  }
  button.hidden = false;
  button.addEventListener("click", function () { player.toggle(items[active].dataset.preview); });

  stage.start(function (dt) {
    const before = offset + out + intro + hovered;
    const calm = reducedMotion || stage.slow;
    const levels = calm ? null : player.levels(last);
    let jumping = false;
    for (let i = 1; i < count; i++) {
      const to = levels ? levels[i - 1] : 0;
      jumps[i] = ease(jumps[i], to, to > jumps[i] ? 26 : 9, dt);
      jumping = jumping || jumps[i] > 0.001;
    }
    if (player.playing) drawProgress(player.progress);
    speed = ease(speed, player.playing && !calm ? 3.49 : 0, 2.5, dt); // 33⅓ turns a minute, and it takes a moment to stop
    if ((!player.playing || calm) && speed < 0.03) speed = 0;
    intro = Math.min(1, intro + dt / 1.7);
    offset = dragging ? offset : ease(offset, target, 5.5, dt);
    const settled = Math.abs(offset - target) < 0.12 && intro === 1;
    out = ease(out, settled && !dragging ? 1 : 0, 5, dt);
    if (!reducedMotion) angle -= dt * speed;
    sleeves.forEach(function (sleeve, index) { place(sleeve, index, dt); });
    sleeves[active].spin(angle);
    const busy = sleeves.some(function (sleeve) { return sleeve.hover > 0 && sleeve.hover < 1 || sleeve.ready && sleeve.entered < 1; });
    if (dragging || busy || jumping || speed || !settled || out < 1 || before !== offset + out + intro + hovered) return "moving";
    return player.playing ? "waiting" : "still"; // only the ring on the button moves
  });

  crate.querySelectorAll("[data-skip]").forEach(function (button) {
    button.hidden = count < 2;
    button.addEventListener("click", function () { skip(Number(button.dataset.skip)); });
  });

  // Pointer: tap a sleeve to bring it forward, tap the front one to open its page, or drag to flick.
  const ray = new Raycaster(), at = new Vector2();
  const bodies = sleeves.map(function (sleeve) { return sleeve.body; });
  function under(event) {
    const box = canvas.getBoundingClientRect();
    at.set((event.clientX - box.left) / box.width * 2 - 1, 1 - (event.clientY - box.top) / box.height * 2);
    ray.setFromCamera(at, stage.camera);
    const hit = ray.intersectObjects(bodies)[0];
    return hit ? hit.object.userData.index : -1;
  }
  var dragging = null;
  canvas.addEventListener("pointerdown", function (event) {
    if (event.button) return;
    dragging = { x: event.clientX, from: offset, moved: 0, id: event.pointerId };
  });
  canvas.addEventListener("pointermove", function (event) {
    if (dragging && dragging.id === event.pointerId) {
      const distance = (event.clientX - dragging.x) * -reading;
      dragging.moved = Math.max(dragging.moved, Math.abs(distance));
      if (dragging.moved > 8 && count > 1) {
        canvas.setPointerCapture(event.pointerId);
        intro = 1;
        offset = dragging.from + distance / 220;
        stage.wake();
      }
      return;
    }
    if (event.pointerType !== "mouse") return;
    hovered = under(event);
    canvas.style.cursor = hovered >= 0 ? "pointer" : count > 1 ? "grab" : "";
    stage.wake();
  });
  function release(event) {
    if (!dragging) return;
    const drag = dragging;
    dragging = null;
    if (drag.moved > 8) {
      const pulled = offset - drag.from;
      const steps = Math.abs(pulled) < 0.18 ? 0 : Math.sign(pulled) * Math.max(1, Math.round(Math.abs(pulled)));
      target = Math.round(drag.from) + steps;
      show(MathUtils.euclideanModulo(target, count));
      if (steps) hear(320);
      stage.wake();
    } else if (event.type === "pointerup") {
      const index = under(event);
      if (index === active) location.href = items[index].querySelector("a").href;
      else if (index >= 0) skip(MathUtils.euclideanModulo(index - active, count));
    }
  }
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", function () { if (!dragging) { hovered = -1; stage.wake(); } });

  show(0);
  crate.classList.add("is-3d");
  crate.classList.add("is-lit");
  for (const sleeve of sleeves.slice(1)) await bring(sleeve);
  readyNext();
}

const crate = document.querySelector("[data-crate]");
if (crate) {
  // Without WebGL the page keeps its plain row of covers.
  open(crate).catch(function (error) {
    crate.classList.add("is-flat");
    console.warn("The crate stays flat:", error);
  });
}
