// Contrato de bancada EN-01. Os diagnósticos ficam fora do registro live-pose/1.
export const SDK_VERSION = "1.2.3";
export const SDK_ROOT = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@" + SDK_VERSION + "/";
export const FULL_MODEL_SHA256 = "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad";
export const MAX_SAMPLES = 900;
export const MAX_SOURCE_MS = 30_000;
export const MAX_DIMENSION = 8192;
export const MAX_PIXELS = 8_294_400;
export const POSE_OPTIONS = Object.freeze({
  runningMode: "VIDEO", numPoses: 1, minPoseDetectionConfidence: 0.5,
  minPosePresenceConfidence: 0.5, minTrackingConfidence: 0.5, outputSegmentationMasks: false,
});
const FIELDS = ["visibility", "presence"];
const CATEGORIES = ["absent", "undefined", "null", "non_finite", "valid", "out_of_range", "non_numeric"];
const FLOAT32_MAX = 3.4028234663852886e38;
const SHA256 = /^[a-f0-9]{64}$/;

export function sha256(bytes) {
  return crypto.subtle.digest("SHA-256", bytes).then((hash) =>
    Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, "0")).join(""));
}

export function packedRgb(rgba) {
  if (rgba.length % 4) throw new Error("Buffer RGBA inválido.");
  const rgb = new Uint8Array(rgba.length / 4 * 3);
  for (let i = 0, j = 0; i < rgba.length; i += 4, j += 3) {
    if (rgba[i + 3] !== 255) throw new Error("O ensaio pareado exige pixels PNG opacos.");
    rgb[j] = rgba[i]; rgb[j + 1] = rgba[i + 1]; rgb[j + 2] = rgba[i + 2];
  }
  return rgb;
}

export async function checkedModel(file) {
  if (!file || file.size > 20 * 1024 * 1024) throw new Error("Selecione o arquivo Full float16 de referência.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  const hash = await sha256(bytes);
  if (hash !== FULL_MODEL_SHA256) throw new Error("SHA-256 do Full float16 diverge da referência RA-13.");
  return {bytes, hash};
}

export function checkDimensions(width, height) {
  if (![width, height].every((value) => Number.isInteger(value) && value >= 1 && value <= MAX_DIMENSION)
      || width * height > MAX_PIXELS) {
    throw new Error("Dimensões fora do limite de bancada (até 8.294.400 pixels).");
  }
}

export function scoreCategory(point, key) {
  if (!(key in point)) return "absent";
  const value = point[key];
  if (value === undefined) return "undefined";
  if (value === null) return "null";
  if (typeof value !== "number") return "non_numeric";
  if (!Number.isFinite(value)) return "non_finite";
  return value >= 0 && value <= 1 ? "valid" : "out_of_range";
}

function float32Range(value) {
  return Number.isFinite(value) && Math.abs(value) <= FLOAT32_MAX ? value : null;
}

function counters() {
  return Object.fromEntries(FIELDS.map((field) => [
    field, Object.fromEntries(CATEGORIES.map((category) => [category, 0])),
  ]));
}

function summarize(counts) {
  return Object.fromEntries(FIELDS.map((field) => {
    const values = counts[field];
    const total = Object.values(values).reduce((a, b) => a + b, 0);
    const withProperty = total - values.absent;
    return [field, {
      total, property_present: withProperty, property_present_fraction: total ? withProperty / total : null,
      counts: {...values}, fractions: Object.fromEntries(CATEGORIES.map((c) => [c, total ? values[c] / total : null])),
    }];
  }));
}

export class ScoreAudit {
  total = counters();
  joints = Array.from({length: 33}, counters);
  frames = [];

  observe(frameIndex, points, state = points ? "pose" : "no_pose") {
    const frame = counters();
    points?.forEach((point, joint) => {
      for (const field of FIELDS) {
        const category = scoreCategory(point, field);
        frame[field][category]++;
        this.joints[joint][field][category]++;
        this.total[field][category]++;
      }
    });
    this.frames.push({frame_index: frameIndex, state, scores: summarize(frame)});
  }

  report() {
    return {run: summarize(this.total), joints: this.joints.map(summarize), frames: this.frames};
  }
}

export function serializePose(result, frameIndex, timestamp, audit, rgbHash) {
  const poses = result.landmarks;
  if (!Array.isArray(poses) || poses.length > 1
      || (poses.length && (!Array.isArray(poses[0]) || poses[0].length !== 33
        || poses[0].some((point) => point === null || typeof point !== "object")))) {
    throw new Error("O Pose Landmarker retornou um número inesperado de poses ou pontos.");
  }
  const points = poses[0] ?? null;
  audit.observe(frameIndex, points);
  const sample = {
    frame_index: frameIndex,
    timestamp_ms: timestamp,
    state: points ? "pose" : "no_pose",
    landmarks: points?.map((point) => [point.x, point.y, point.z, ...FIELDS.map((key) => point[key])].map(float32Range)) ?? null,
  };
  if (rgbHash !== undefined) sample.rgb_sha256 = rgbHash;
  return sample;
}

export function lostSample(frameIndex, timestamp) {
  return {frame_index: frameIndex, timestamp_ms: timestamp, state: "frame_lost", landmarks: null};
}

export function makeRecord({width, height, sourceHash, delegate, environment}, samples) {
  if (!samples.length) return null;
  checkDimensions(width, height);
  return {
    header: {
      protocol: "live-pose/1", width, height, pose_model_sha256: FULL_MODEL_SHA256,
      source_sha256: sourceHash, runtime: {kind: "web", sdk_version: SDK_VERSION, delegate, environment},
    },
    samples,
  };
}

// Python round usa o inteiro par no empate. O registro guarda o PTS fracionário.
export function detectorTimestamp(ms) {
  const base = Math.floor(ms);
  return ms - base === 0.5 ? base + (base % 2) : Math.round(ms);
}

export class SourceTimeline {
  first = null;
  last = null;
  events = [];
  lost = 0;
  unobservable = 0;

  step(mediaTime, presentedFrames) {
    const sourceMs = mediaTime * 1000;
    const when = Number.isFinite(sourceMs) ? sourceMs : null;
    const count = Number.isSafeInteger(presentedFrames) ? presentedFrames : null;
    const event = {media_time_ms: when, presented_frames: count};
    // Só o primeiro callback depois do limite pode ser registado.
    if (this.events.length > MAX_SAMPLES) return {code: "SESSION_LIMIT"};
    this.events.push(event);
    if (!Number.isFinite(mediaTime) || !Number.isFinite(sourceMs) || mediaTime < 0 || count === null || count < 0) {
      this.unobservable++;
      return {code: "TIMESTAMP_ORDER"};
    }

    const first = this.first ?? event;
    if (this.last) {
      const delta = count - this.last.presented_frames;
      if (delta <= 0) {
        this.unobservable++;
        return {code: "FRAME_ORDER"};
      }
      if (delta > 1) this.lost += delta - 1;
      if (sourceMs <= this.last.media_time_ms
          || detectorTimestamp(sourceMs - first.media_time_ms) <= detectorTimestamp(this.last.media_time_ms - first.media_time_ms)) {
        this.unobservable++;
        return {code: "TIMESTAMP_ORDER"};
      }
      if (delta > 1) return {code: "FRAME_GAP"};
    }
    this.first = first;
    const timestamp = sourceMs - first.media_time_ms;
    const index = count - first.presented_frames;
    if (timestamp >= MAX_SOURCE_MS || index >= MAX_SAMPLES) return {code: "SESSION_LIMIT"};
    this.last = event;
    return {index, timestamp};
  }
}

function stats(values) {
  if (!values.length) return {count: 0, min: null, median: null, p95: null, max: null};
  const ordered = [...values].sort((a, b) => a - b);
  const quantile = (p) => {
    const pos = (ordered.length - 1) * p;
    const left = Math.floor(pos);
    return ordered[left] + (ordered[Math.ceil(pos)] - ordered[left]) * (pos - left);
  };
  return {count: values.length, min: ordered[0], median: quantile(.5), p95: quantile(.95), max: ordered.at(-1)};
}

export function metrics(samples, latencies, timeline, termination) {
  const times = samples.map((sample) => sample.timestamp_ms);
  const duration = times.length > 1 ? times.at(-1) - times[0] : 0;
  const deltas = times.slice(1).map((time, i) => time - times[i]);
  const drift = times.length ? Math.max(...samples.map((s) => Math.abs(s.timestamp_ms - s.frame_index * 1000 / 30))) : null;
  const processed = samples.filter((s) => s.state !== "frame_lost").length;
  const counters = timeline?.events.map(({presented_frames}) => presented_frames).filter((n) => n !== null) ?? [];
  const presented = counters.length && counters.at(-1) >= counters[0] ? counters.at(-1) - counters[0] + 1 : null;
  const lost = (timeline?.lost ?? 0) + samples.length - processed;
  const unobservable = timeline?.unobservable ?? 0;
  const insufficient = ["FRAME_GAP", "FRAME_ORDER", "TIMESTAMP_ORDER", "INFERENCE_ERROR", "RAF_FALLBACK"].includes(termination);
  const cadence = lost || unobservable || insufficient || (drift !== null && drift > .5)
    ? "incompatible" : samples.length < 30 ? "unconfirmed" : "compatible";
  return {
    submitted_samples: samples.length, frames_presented: timeline ? presented : samples.length,
    frames_processed: processed, frame_lost: lost, unobservable,
    source_observed_fps: duration ? 1000 * (samples.at(-1).frame_index - samples[0].frame_index) / duration : null,
    source_interval_ms: stats(deltas), inference_ms: stats(latencies), max_cfr_drift_ms: drift,
    ra13_cadence: cadence, source_events: timeline?.events ?? null,
  };
}

export async function pngDimensions(file) {
  const bytes = new Uint8Array(await file.slice(0, 24).arrayBuffer());
  const signature = [137, 80, 78, 71, 13, 10, 26, 10];
  if (bytes.length !== 24 || !signature.every((b, i) => bytes[i] === b)
      || String.fromCharCode(...bytes.slice(12, 16)) !== "IHDR") {
    throw new Error("Esperado PNG com cabeçalho IHDR.");
  }
  const view = new DataView(bytes.buffer);
  const dims = [view.getUint32(16), view.getUint32(20)];
  checkDimensions(...dims);
  return dims;
}

export function referenceFrames(reference, files) {
  const h = reference?.header;
  const samples = reference?.samples;
  if (h?.protocol !== "live-pose/1" || h.runtime?.kind !== "python"
      || !SHA256.test(h.source_sha256 ?? "") || h.pose_model_sha256 !== FULL_MODEL_SHA256
      || !Array.isArray(samples) || samples.length < 1 || samples.length > MAX_SAMPLES) {
    throw new Error("Selecione uma referência Python pareada live-pose/1 com o Full float16.");
  }
  checkDimensions(h.width, h.height);
  const byName = new Map([...files].map((file) => [file.name, file]));
  if (byName.size !== files.length || files.length !== samples.length) {
    throw new Error("Selecione exatamente os PNGs correspondentes à referência.");
  }
  return samples.map((sample, index) => {
    const pts = sample.timestamp_ms;
    const file = byName.get(String(index).padStart(4, "0") + ".png");
    if (sample.frame_index !== index || !Number.isFinite(pts) || pts < 0 || pts >= MAX_SOURCE_MS
        || (!index && pts !== 0) || Math.abs(pts - index * 1000 / 30) > .5
        || (index && pts <= samples[index - 1].timestamp_ms) || !SHA256.test(sample.rgb_sha256 ?? "")
        || !["pose", "no_pose"].includes(sample.state) || !file || file.size > 32 * 1024 * 1024) {
      throw new Error("Frame, PTS, hash ou PNG inválido na referência, índice " + index + ".");
    }
    return {index, pts, expectedHash: sample.rgb_sha256, file};
  });
}

export class RunScope {
  #releases = [];
  #controller = new AbortController();

  get closed() { return this.signal.aborted; }
  get signal() { return this.#controller.signal; }

  assertOpen() {
    if (this.closed) throw new DOMException("Sessão encerrada.", "AbortError");
  }

  own(value, release) {
    if (this.closed) {
      release(value);
      this.assertOpen();
    }
    this.#releases.push(() => release(value));
    return value;
  }

  close() {
    if (this.closed) return;
    this.#controller.abort();
    for (const release of this.#releases.reverse()) {
      try { release(); } catch { /* As demais liberações ainda precisam executar. */ }
    }
    this.#releases.length = 0;
  }
}
