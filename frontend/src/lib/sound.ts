// Sound effects synthesized live with the Web Audio API: no audio files to load or license.
// Sound is off until the viewer turns it on (browsers only start audio after a click or key
// press), and the choice is remembered.
import { useSyncExternalStore } from "react";
import type { Phase } from "./types";

const STORAGE_KEY = "double-agent:sound";
export type SoundPreference = "on" | "off" | null;

interface ToneOptions {
  type?: OscillatorType;
  at?: number;
  attack?: number;
  peak?: number;
  decay?: number;
  pan?: number;
  reverb?: number;
  glideTo?: number;
  glideTime?: number;
  lowpass?: number;
  dest?: AudioNode;
}

interface HissOptions {
  at?: number;
  duration: number;
  filter?: BiquadFilterType;
  freq: number;
  sweepTo?: number;
  q?: number;
  attack?: number;
  peak?: number;
  pan?: number;
  reverb?: number;
  dest?: AudioNode;
}

function impulse(ctx: BaseAudioContext, seconds: number, decay: number): AudioBuffer {
  const length = Math.floor(ctx.sampleRate * seconds);
  const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
  for (let channel = 0; channel < 2; channel++) {
    const data = buffer.getChannelData(channel);
    for (let i = 0; i < length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / length) ** decay;
  }
  return buffer;
}

function whiteNoise(ctx: BaseAudioContext, seconds: number): AudioBuffer {
  const buffer = ctx.createBuffer(1, Math.floor(ctx.sampleRate * seconds), ctx.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  return buffer;
}

function reducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

class SoundEngine {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private reverbIn: GainNode | null = null;
  private analyser: AnalyserNode | null = null;
  private noise: AudioBuffer | null = null;
  private typingBus: GainNode | null = null;
  private droneStop: (() => void) | null = null;
  private listeners = new Set<() => void>();
  private on = false;

  // --- state for React (useSyncExternalStore) -------------------------------------------

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  isOn = () => this.on;

  preference = (): SoundPreference => {
    try {
      const value = window.localStorage.getItem(STORAGE_KEY);
      return value === "on" || value === "off" ? value : null;
    } catch {
      return null;
    }
  };

  private emit() {
    this.listeners.forEach((listener) => listener());
  }

  private remember(value: "on" | "off") {
    try {
      window.localStorage.setItem(STORAGE_KEY, value);
    } catch {
      // private browsing: the choice just isn't remembered
    }
  }

  // --- switching on and off ------------------------------------------------------------

  /** Must run inside a user gesture (click or key press), or the browser keeps audio muted. */
  async enable(): Promise<void> {
    if (typeof window === "undefined") return;
    const ctx = this.ctx ?? this.build();
    await ctx.resume();
    this.on = true;
    this.remember("on");
    this.emit();
  }

  disable() {
    this.on = false;
    this.remember("off");
    this.cancelTyping();
    this.stopDrone();
    void this.ctx?.suspend();
    this.emit();
  }

  async toggle(): Promise<void> {
    if (this.on) {
      this.disable();
      return;
    }
    await this.enable();
    this.ui();
  }

  private build(): AudioContext {
    const ctx = new AudioContext();
    const compressor = ctx.createDynamicsCompressor();
    compressor.threshold.value = -16;
    compressor.knee.value = 12;
    compressor.ratio.value = 4;
    const master = ctx.createGain();
    master.gain.value = 0.75;
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    master.connect(compressor);
    compressor.connect(analyser);
    analyser.connect(ctx.destination);
    const convolver = ctx.createConvolver();
    convolver.buffer = impulse(ctx, 2.2, 3);
    const reverbIn = ctx.createGain();
    reverbIn.connect(convolver);
    convolver.connect(master);
    this.ctx = ctx;
    this.master = master;
    this.reverbIn = reverbIn;
    this.analyser = analyser;
    this.noise = whiteNoise(ctx, 3);
    return ctx;
  }

  private ready(): AudioContext | null {
    return this.on && this.ctx?.state === "running" ? this.ctx : null;
  }

  // --- building blocks -----------------------------------------------------------------

  /** A stereo-panned output, with an optional send to the reverb. */
  private out(ctx: AudioContext, pan = 0, reverb = 0): AudioNode {
    const panner = ctx.createStereoPanner();
    panner.pan.value = Math.max(-1, Math.min(1, pan));
    panner.connect(this.master as GainNode);
    if (reverb > 0) {
      const send = ctx.createGain();
      send.gain.value = reverb;
      panner.connect(send);
      send.connect(this.reverbIn as GainNode);
    }
    return panner;
  }

  private envelope(param: AudioParam, at: number, attack: number, peak: number, decay: number) {
    param.setValueAtTime(0.0001, at);
    param.exponentialRampToValueAtTime(Math.max(peak, 0.0002), at + attack);
    param.exponentialRampToValueAtTime(0.0001, at + attack + decay);
  }

  private tone(ctx: AudioContext, freq: number, o: ToneOptions = {}) {
    const at = o.at ?? ctx.currentTime;
    const attack = o.attack ?? 0.005;
    const decay = o.decay ?? 0.3;
    const osc = ctx.createOscillator();
    osc.type = o.type ?? "sine";
    osc.frequency.setValueAtTime(freq, at);
    if (o.glideTo) osc.frequency.exponentialRampToValueAtTime(o.glideTo, at + (o.glideTime ?? decay));
    const gain = ctx.createGain();
    this.envelope(gain.gain, at, attack, o.peak ?? 0.3, decay);
    let node: AudioNode = osc;
    if (o.lowpass) {
      const filter = ctx.createBiquadFilter();
      filter.type = "lowpass";
      filter.frequency.value = o.lowpass;
      node.connect(filter);
      node = filter;
    }
    node.connect(gain);
    gain.connect(o.dest ?? this.out(ctx, o.pan, o.reverb));
    osc.start(at);
    osc.stop(at + attack + decay + 0.05);
  }

  private hiss(ctx: AudioContext, o: HissOptions) {
    const at = o.at ?? ctx.currentTime;
    const attack = o.attack ?? 0.003;
    const source = ctx.createBufferSource();
    source.buffer = this.noise;
    const filter = ctx.createBiquadFilter();
    filter.type = o.filter ?? "bandpass";
    filter.frequency.setValueAtTime(o.freq, at);
    filter.Q.value = o.q ?? 1;
    if (o.sweepTo) filter.frequency.exponentialRampToValueAtTime(o.sweepTo, at + o.duration);
    const gain = ctx.createGain();
    this.envelope(gain.gain, at, attack, o.peak ?? 0.2, Math.max(0.01, o.duration - attack));
    source.connect(filter);
    filter.connect(gain);
    gain.connect(o.dest ?? this.out(ctx, o.pan, o.reverb));
    source.start(at, Math.random() * 1.5);
    source.stop(at + o.duration + 0.05);
  }

  // --- the sounds ----------------------------------------------------------------------

  /** A tiny click for buttons. */
  ui() {
    const ctx = this.ready();
    if (!ctx) return;
    this.tone(ctx, 1320, { type: "triangle", peak: 0.08, decay: 0.05 });
  }

  /** Typewriter clicks for `seconds` of typing, from the speaker's side of the table. */
  typing(seconds: number, pan = 0) {
    const ctx = this.ready();
    if (!ctx || reducedMotion()) return;
    this.cancelTyping();
    const bus = ctx.createGain();
    bus.connect(this.out(ctx, pan, 0.04));
    this.typingBus = bus;
    let at = ctx.currentTime + 0.03;
    const end = at + Math.min(seconds, 12);
    while (at < end) {
      this.hiss(ctx, {
        at,
        duration: 0.02,
        freq: 2600 + Math.random() * 1600,
        q: 2.5,
        peak: 0.09 + Math.random() * 0.05,
        dest: bus,
      });
      at += 0.05 + Math.random() * 0.06;
    }
  }

  cancelTyping() {
    const bus = this.typingBus;
    const ctx = this.ctx;
    this.typingBus = null;
    if (!bus || !ctx) return;
    const now = ctx.currentTime;
    bus.gain.cancelScheduledValues(now);
    bus.gain.setValueAtTime(bus.gain.value, now);
    bus.gain.linearRampToValueAtTime(0, now + 0.04);
  }

  /** A radio sweep and a low tone between phases; the raid adds a heartbeat. */
  phase(phase: Phase) {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    this.hiss(ctx, { duration: 0.7, freq: 300, sweepTo: 2600, q: 0.8, attack: 0.25, peak: 0.16, reverb: 0.3 });
    const base = { talk: 98, whisper: 123.47, burn: 82.41, raid: 65.41 }[phase];
    this.tone(ctx, base, { at: t + 0.05, attack: 0.08, peak: 0.22, decay: 1.2, reverb: 0.4 });
    this.tone(ctx, base * 1.5, { at: t + 0.05, attack: 0.08, peak: 0.07, decay: 1, reverb: 0.4 });
    if (phase === "burn") {
      for (const freq of [55, 58.3]) {
        this.tone(ctx, freq, { type: "sawtooth", lowpass: 500, at: t + 0.1, attack: 0.5, peak: 0.06, decay: 1.6 });
      }
    }
    if (phase === "raid") this.heartbeat(t + 0.5);
  }

  /** Opening: the radio sweep plus a two-note chirp. */
  intro() {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    this.hiss(ctx, { duration: 0.9, freq: 250, sweepTo: 3200, q: 0.7, attack: 0.3, peak: 0.14, reverb: 0.4 });
    this.tone(ctx, 880, { at: t + 0.55, type: "sine", peak: 0.07, decay: 0.12 });
    this.tone(ctx, 1174.66, { at: t + 0.7, type: "sine", peak: 0.07, decay: 0.2, reverb: 0.3 });
  }

  /** A card flicked onto the table when a clue is claimed. */
  claim(pan = 0) {
    const ctx = this.ready();
    if (!ctx) return;
    this.hiss(ctx, { duration: 0.14, freq: 1800, sweepTo: 3800, q: 0.8, attack: 0.02, peak: 0.07, pan });
  }

  /** A rubber stamp: heavy for a LIE, lighter for a SAFE LIE. */
  stamp(falseClaim: boolean, pan = 0, delay = 0.15) {
    const ctx = this.ready();
    if (!ctx) return;
    const at = ctx.currentTime + delay;
    if (falseClaim) {
      this.tone(ctx, 150, { at, glideTo: 42, glideTime: 0.14, peak: 0.8, decay: 0.32, pan, reverb: 0.3 });
      this.tone(ctx, 75, { at, glideTo: 35, glideTime: 0.2, peak: 0.45, decay: 0.35, pan });
      this.hiss(ctx, { at, duration: 0.06, filter: "lowpass", freq: 2000, peak: 0.4, pan });
    } else {
      this.tone(ctx, 240, { at, glideTo: 110, glideTime: 0.1, peak: 0.5, decay: 0.22, pan, reverb: 0.2 });
      this.hiss(ctx, { at, duration: 0.04, filter: "lowpass", freq: 3000, peak: 0.25, pan });
    }
  }

  /** "Psst": a whisper from the sender's side of the table. */
  whisper(pan = 0) {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    this.hiss(ctx, { at: t, duration: 0.09, filter: "highpass", freq: 5000, attack: 0.02, peak: 0.06, pan });
    this.hiss(ctx, { at: t + 0.12, duration: 0.42, freq: 6500, q: 0.7, attack: 0.1, peak: 0.09, pan, reverb: 0.35 });
  }

  /** A ballot dropped: lower for a burn vote, brighter for a raid vote. */
  vote(pan = 0, kind: "burn" | "raid" = "burn") {
    const ctx = this.ready();
    if (!ctx) return;
    const freq = kind === "burn" ? 392 : 523.25;
    this.tone(ctx, freq, { type: "triangle", peak: 0.3, decay: 0.14, pan, reverb: 0.15 });
    this.tone(ctx, freq * 2.01, { peak: 0.08, decay: 0.07, pan });
    this.hiss(ctx, { duration: 0.03, freq: 1200, peak: 0.08, pan });
  }

  heartbeat(at?: number) {
    const ctx = this.ready();
    if (!ctx) return;
    const t = at ?? ctx.currentTime;
    this.tone(ctx, 62, { at: t, glideTo: 40, glideTime: 0.16, peak: 0.7, decay: 0.2, attack: 0.01 });
    this.tone(ctx, 62, { at: t + 0.24, glideTo: 40, glideTime: 0.16, peak: 0.5, decay: 0.2, attack: 0.01 });
  }

  /** The burn result: a boom, then a sting (innocent) or a rising chime (traitor caught). */
  burned(outcome: "innocent" | "caught" | "none") {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    if (outcome === "none") {
      this.tone(ctx, 146.83, { attack: 0.05, peak: 0.15, decay: 1, reverb: 0.4 });
      this.tone(ctx, 138.59, { attack: 0.05, peak: 0.12, decay: 1, reverb: 0.4 });
      return;
    }
    this.tone(ctx, 95, { glideTo: 30, glideTime: 1.2, attack: 0.01, peak: 0.9, decay: 1.5, reverb: 0.5 });
    this.hiss(ctx, { duration: 1.1, filter: "lowpass", freq: 500, attack: 0.01, peak: 0.35, reverb: 0.4 });
    if (outcome === "innocent") {
      for (const freq of [220, 233.08]) {
        this.tone(ctx, freq, { type: "sawtooth", lowpass: 900, at: t + 0.05, attack: 0.06, peak: 0.1, decay: 1.8, reverb: 0.5 });
      }
      for (const freq of [880, 932.33]) {
        this.tone(ctx, freq, { type: "triangle", at: t + 0.1, peak: 0.05, decay: 1, reverb: 0.5 });
      }
    } else {
      [523.25, 659.25, 783.99, 1046.5].forEach((freq, i) => {
        this.tone(ctx, freq, { type: "triangle", at: t + 0.15 + i * 0.09, peak: 0.18, decay: 0.7, reverb: 0.5 });
      });
    }
  }

  /** A move rejected by the engine. */
  error() {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    this.tone(ctx, 330, { type: "square", at: t, peak: 0.05, decay: 0.07 });
    this.tone(ctx, 247, { type: "square", at: t + 0.08, peak: 0.05, decay: 0.09 });
  }

  /** The end: a bright arpeggio for the Operatives, a dark descent for the Double Agents. */
  win(operatives: boolean) {
    const ctx = this.ready();
    if (!ctx) return;
    const t = ctx.currentTime;
    if (operatives) {
      [261.63, 329.63, 392, 523.25, 659.25].forEach((freq, i) => {
        this.tone(ctx, freq, { type: "triangle", at: t + i * 0.11, peak: 0.2, decay: 1.6, reverb: 0.6 });
      });
      for (const freq of [261.63, 329.63, 392]) {
        this.tone(ctx, freq, { at: t + 0.5, attack: 0.4, peak: 0.08, decay: 2.5, reverb: 0.6 });
      }
    } else {
      [440, 349.23, 293.66, 220].forEach((freq, i) => {
        this.tone(ctx, freq, { type: "sawtooth", lowpass: 1400, at: t + i * 0.16, peak: 0.12, decay: 1.2, reverb: 0.6 });
      });
      this.tone(ctx, 55, { at: t + 0.6, glideTo: 35, glideTime: 1.5, attack: 0.02, peak: 0.7, decay: 2, reverb: 0.4 });
    }
  }

  /** A faint low hum while a game plays, for atmosphere. */
  startDrone() {
    const ctx = this.ready();
    if (!ctx || this.droneStop) return;
    const t = ctx.currentTime;
    const bus = ctx.createGain();
    bus.gain.setValueAtTime(0.0001, t);
    bus.gain.exponentialRampToValueAtTime(0.05, t + 2.5);
    bus.connect(this.master as GainNode);
    const lowpass = ctx.createBiquadFilter();
    lowpass.type = "lowpass";
    lowpass.frequency.value = 420;
    lowpass.connect(bus);
    const sources = [55, 55.7, 82.41].map((freq, i) => {
      const osc = ctx.createOscillator();
      osc.type = i === 2 ? "triangle" : "sine";
      osc.frequency.value = freq;
      const gain = ctx.createGain();
      gain.gain.value = i === 2 ? 0.25 : 0.6;
      osc.connect(gain);
      gain.connect(lowpass);
      osc.start(t);
      return osc;
    });
    const lfo = ctx.createOscillator();
    lfo.frequency.value = 0.08;
    const depth = ctx.createGain();
    depth.gain.value = 180;
    lfo.connect(depth);
    depth.connect(lowpass.frequency);
    lfo.start(t);
    sources.push(lfo);
    this.droneStop = () => {
      const now = ctx.currentTime;
      bus.gain.cancelScheduledValues(now);
      bus.gain.setValueAtTime(Math.max(bus.gain.value, 0.0001), now);
      bus.gain.exponentialRampToValueAtTime(0.0001, now + 0.8);
      sources.forEach((source) => source.stop(now + 0.9));
    };
  }

  stopDrone() {
    this.droneStop?.();
    this.droneStop = null;
  }

  /** Peak output level (0..1) over the last ~40 ms. For debugging. */
  level(): number {
    if (!this.analyser) return 0;
    const data = new Float32Array(this.analyser.fftSize);
    this.analyser.getFloatTimeDomainData(data);
    return data.reduce((peak, value) => Math.max(peak, Math.abs(value)), 0);
  }
}

export const sound = new SoundEngine();

if (typeof window !== "undefined" && process.env.NODE_ENV !== "production") {
  (window as unknown as { __daSound?: SoundEngine }).__daSound = sound;
}

/** Whether sound is on, as React state. */
export function useSoundOn(): boolean {
  return useSyncExternalStore(sound.subscribe, sound.isOn, () => false);
}

/** The remembered choice ("on", "off" or never chosen), as React state. */
export function useSoundPreference(): SoundPreference {
  return useSyncExternalStore(sound.subscribe, sound.preference, () => null);
}
