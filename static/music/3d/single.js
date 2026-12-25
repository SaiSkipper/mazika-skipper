/* One sleeve to hold: drag to turn it, or flip it with the button to read its back.
   The song page shows a published song; the submit page prints what is being typed. */
import { Sleeve } from "./sleeve.js?v=8";
import { Stage, ease, paint, pause, reading, reducedMotion } from "./stage.js?v=8";


async function hold(holder) {
  const section = holder.closest("[data-scene]");
  const canvas = holder.querySelector("canvas");
  const form = document.querySelector("[data-live-sleeve]");
  /* The sleeve's edge stands on the edge of the column, with the disc beside it. */
  const stage = new Stage(canvas, function (width, height) {
    const column = holder.getBoundingClientRect(), all = canvas.getBoundingClientRect();
    const start = reading > 0 ? column.left - all.left : all.right - column.right;
    const units = Math.max(2.86, 3.02 * height / column.width);
    const middle = start + height / units;
    return { height: units, eye: units * 0.31, at: reading > 0 ? middle : width - middle };
  });
  const sleeve = new Sleeve(Object.assign({}, holder.dataset), 1024, true);
  stage.scene.add(sleeve.group);
  await pause();
  await sleeve.print();
  sleeve.disc.visible = true; // so that its materials are made ready too
  await stage.prepare(sleeve.textures);

  let turn = reducedMotion ? 0 : -reading * 0.9, target = 0, out = 0, angle = 0, dragging = null;

  stage.start(function (dt) {
    const before = turn + out;
    if (!dragging) turn = ease(turn, target, 4.5, dt);
    out = ease(out, Math.abs(turn - target) < 0.5 || dragging ? 1 : out, 3.5, dt);
    if (!reducedMotion && (out < 1 || turn !== target)) angle -= dt * (0.4 + Math.min(4, Math.abs(turn - target) * 3));
    sleeve.stand(0, 0, turn, 0);
    sleeve.slideDisc(out * Math.cos(turn), reading); // on the same side of the page, whichever face is showing
    sleeve.spin(angle);
    return before === turn + out && turn === target && !dragging ? "still" : "moving";
  });

  const flip = section.querySelector("[data-flip]");
  function showing() { return Math.abs(Math.round(target / Math.PI)) % 2; }
  function label() { if (flip) flip.textContent = showing() ? flip.dataset.front : flip.dataset.back; }
  if (flip) {
    flip.hidden = false;
    flip.addEventListener("click", function () {
      target += Math.PI * reading;
      if (reducedMotion) turn = target;
      label();
      stage.wake();
    });
  }

  canvas.addEventListener("pointerdown", function (event) {
    if (event.button) return;
    dragging = { x: event.clientX, from: turn, id: event.pointerId };
    canvas.setPointerCapture(event.pointerId);
    canvas.style.cursor = "grabbing";
  });
  canvas.addEventListener("pointermove", function (event) {
    if (!dragging || dragging.id !== event.pointerId) return;
    turn = dragging.from + (event.clientX - dragging.x) / 130;
    stage.wake();
  });
  function release() {
    if (!dragging) return;
    dragging = null;
    canvas.style.cursor = "";
    target = Math.round(turn / Math.PI) * Math.PI; // settle on the nearer side
    label();
    stage.wake();
  }
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  if (form) followForm(form, sleeve, stage);
  section.classList.add("is-lit");
}

function followForm(form, sleeve, stage) {
  const looks = JSON.parse(document.getElementById("genre-looks").textContent);
  const empty = Object.assign({}, sleeve.data);
  let timer, picture = "";
  function reprint() {
    const field = form.elements;
    Object.assign(sleeve.data, looks[field.genre.value], {
      title: field.title.value.trim() || empty.title,
      artist: field.artist.value.trim() || empty.artist,
      story: field.description.value.trim() || empty.story,
      cover: picture
    });
    sleeve.print().then(function () { stage.wake(); });
    if (sleeve.data.room) paint(sleeve.data.room);
  }
  form.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(reprint, 90); });
  form.elements.cover_image.addEventListener("change", function () {
    const file = this.files[0];
    if (picture) URL.revokeObjectURL(picture);
    picture = file ? URL.createObjectURL(file) : "";
    reprint();
  });
  reprint(); // the browser may have kept what was typed before a reload
}

document.querySelectorAll("[data-sleeve]").forEach(function (holder) {
  hold(holder).catch(function (error) { console.warn("The sleeve stays flat:", error); });
});
