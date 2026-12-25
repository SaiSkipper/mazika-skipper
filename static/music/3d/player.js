/* Plays 30 seconds of the song in front, and says how loud each pitch is right now
   so the scene can move with it. Sound follows a skip or the button, never the page opening:
   browsers don't allow that, and nobody likes it.

   A preview is fetched whole and played from memory. It is under 1 MB, it starts at once when it was
   fetched ahead, and the scene can listen to it (an <audio> element from another site reads as silence). */
const KEY = "mazika-sound";
const KEPT = 3; // decoded songs held in memory, about 10 MB each

function remembered() {
  try { return localStorage.getItem(KEY) !== "off"; } catch (error) { return true; }
}

export class Player {
  /* `changed(state)` hears "off", "loading", "playing", "ended", "missing" or "failed". */
  constructor(changed) {
    this.changed = changed;
    this.on = remembered();
    this.state = "off";
    this.files = new Map();
    this.songs = new Map();
  }

  say(state) { this.state = state; this.changed(state); }

  get playing() { return this.state === "playing"; }
  get progress() { return this.playing ? Math.min(1, (this.context.currentTime - this.began) / this.length) : 0; }

  /* Downloads a preview; asked for once per visit. Safe to call ahead of time. */
  fetch(url) {
    if (!this.files.has(url)) {
      this.files.set(url, (async () => {
        const answer = await fetch(url, { headers: { Accept: "application/json" } });
        if (!answer.ok) throw new Error("HTTP " + answer.status);
        const song = await answer.json();
        if (!song.audio) return null;
        const file = await fetch(song.audio);
        if (!file.ok) throw new Error("HTTP " + file.status);
        return { link: song.link, data: await file.arrayBuffer() };
      })().catch((error) => { this.files.delete(url); throw error; }));
    }
    return this.files.get(url);
  }

  async song(url) {
    if (!this.songs.has(url)) {
      const file = await this.fetch(url);
      if (!file) return null;
      // Decoding uses up the data it is given, so it gets a copy. It runs off the page's own thread.
      const sound = await this.context.decodeAudioData(file.data.slice(0));
      this.songs.set(url, { link: file.link, sound: sound });
      if (this.songs.size > KEPT) this.songs.delete(this.songs.keys().next().value);
    }
    return this.songs.get(url);
  }

  /* Must first be called from a click: that is when the browser lets a page make sound. */
  unlock() {
    if (!this.context) {
      this.context = new (window.AudioContext || window.webkitAudioContext)();
      this.ears = this.context.createAnalyser();
      this.ears.fftSize = 512;
      this.ears.smoothingTimeConstant = 0.7;
      this.heard = new Uint8Array(this.ears.frequencyBinCount);
      this.ears.connect(this.context.destination);
    }
    if (this.context.state !== "running") this.context.resume();
  }

  /* Each song has its own volume, so one fades out under the next. */
  hush() {
    const now = this.now;
    this.now = null;
    if (!now) return;
    const time = this.context.currentTime;
    now.source.onended = null;
    now.volume.gain.cancelScheduledValues(time);
    now.volume.gain.setTargetAtTime(0, time, 0.07);
    now.source.stop(time + 0.5);
  }

  play(song) {
    const time = this.context.currentTime;
    const source = this.context.createBufferSource(), volume = this.context.createGain();
    source.buffer = song.sound;
    volume.gain.setValueAtTime(0, time);
    volume.gain.linearRampToValueAtTime(0.8, time + 0.4);
    source.connect(volume).connect(this.ears);
    source.onended = () => { this.now = null; this.say("ended"); };
    source.start();
    this.now = { source: source, volume: volume };
    this.began = time;
    this.length = song.sound.duration;
    this.link = song.link;
    this.say("playing");
  }

  /* Call on every change of song. Waits a moment, so flicking past ten songs doesn't start ten. */
  follow(url, wait) {
    const turn = this.turn = (this.turn || 0) + 1;
    clearTimeout(this.timer);
    this.hush();
    if (!this.on) { this.say("off"); return; }
    try { this.unlock(); } catch (error) { this.say("failed"); return; }
    this.say("loading");
    this.timer = setTimeout(async () => {
      try {
        const song = await this.song(url);
        if (turn !== this.turn) return;
        if (song) this.play(song); else this.say("missing");
      } catch (error) {
        if (turn === this.turn) this.say("failed");
      }
    }, wait);
  }

  /* The listener's choice is kept for their next visit. */
  toggle(url) {
    this.on = this.state !== "playing" && this.state !== "loading";
    try { localStorage.setItem(KEY, this.on ? "on" : "off"); } catch (error) { /* private window */ }
    this.follow(url, 0);
  }

  /* `count` values from 0 to 1, low notes first. */
  levels(count) {
    if (!this.playing) return null;
    this.ears.getByteFrequencyData(this.heard);
    this.usual = this.usual || [];
    const out = [];
    let from = 1;
    for (let i = 0; i < count; i++) {
      // Each band is wider than the last, the way the ear splits sound.
      const to = Math.max(from + 1, Math.round(Math.pow(110, (i + 1) / count)));
      let sum = 0;
      for (let k = from; k < to; k++) sum += this.heard[k];
      const level = sum / (to - from) / 255;
      from = to;
      // Measured against the band's own recent average, so quiet and loud songs both dance on the beat.
      const usual = this.usual[i] = this.usual[i] === undefined ? level : this.usual[i] + (level - this.usual[i]) * 0.02;
      out.push(Math.min(1, Math.max(0, level * 0.3 + (level - usual) * 3.2)));
    }
    return out;
  }
}
