import assert from "node:assert/strict";
import test from "node:test";
import {
  FULL_MODEL_SHA256, RunScope, ScoreAudit, SourceTimeline, checkedModel, detectorTimestamp, lostSample,
  makeRecord, metrics, packedRgb, pngDimensions, referenceFrames, scoreCategory, serializePose, sha256,
} from "../app/camera_protocol.mjs";

const hash = "a".repeat(64);
const points = () => Array.from({length: 33}, () => ({x: .2, y: .4, z: -.1, visibility: .9}));

test("scores diferencia propriedade, undefined, null, inválidos e valor bruto", () => {
  const expected = ["absent", "undefined", "null", "non_finite", "valid", "out_of_range", "non_numeric"];
  const variants = [{}, {presence: undefined}, {presence: null}, {presence: NaN}, {presence: 0},
    {presence: 1.25}, {presence: "0.6"}];
  assert.deepEqual(variants.map((value) => scoreCategory(value, "presence")), expected);
  const lm = points().map((point, i) => ({...point, ...variants[i % 7]}));
  delete lm[0].visibility;
  const audit = new ScoreAudit();
  const sample = serializePose({landmarks: [lm], worldLandmarks: [lm]}, 0, 0, audit, hash);
  assert.deepEqual(sample.landmarks.slice(0, 7).map((row) => row[4]), [null, null, null, null, 0, 1.25, null]);
  assert.equal(sample.landmarks[0][3], null);
  assert.equal(sample.rgb_sha256, hash);
  assert.equal(sample.landmarks.length, 33);
  assert.ok(!("worldLandmarks" in sample));
  const report = audit.report();
  assert.equal(report.run.presence.total, 33);
  assert.equal(report.run.presence.property_present, 28);
  assert.equal(report.run.presence.counts.valid, 5);
  assert.equal(report.run.presence.fractions.undefined, 5/33);
  assert.equal(report.joints[1].presence.counts.undefined, 1);
  assert.equal(report.frames[0].scores.visibility.counts.absent, 1);
});

test("sem pose e perda têm estados distintos, ausência preserva o RGB conhecido", () => {
  const audit = new ScoreAudit();
  assert.deepEqual(serializePose({landmarks: []}, 0, 0, audit, hash),
    {frame_index: 0, timestamp_ms: 0, state: "no_pose", landmarks: null, rgb_sha256: hash});
  assert.deepEqual(lostSample(1, 1000/30),
    {frame_index: 1, timestamp_ms: 1000/30, state: "frame_lost", landmarks: null});
  assert.equal(audit.report().frames[0].scores.presence.fractions.valid, null);
  assert.throws(() => serializePose({landmarks: [[{}]]}, 0, 0, audit), /inesperado/);
});

test("origem depende do contador da fonte, e gaps não fabricam PTS", () => {
  const clock = new SourceTimeline();
  assert.deepEqual(clock.step(1, 62), {index: 0, timestamp: 0});
  assert.equal(clock.step(1 + 1/30, 63).index, 1);
  assert.deepEqual(clock.step(1 + 5/30, 67), {code: "FRAME_GAP"});
  assert.equal(clock.lost, 3);
  assert.equal(clock.events.at(-1).presented_frames, 67);
  assert.deepEqual(new SourceTimeline().step(undefined, 2), {code: "TIMESTAMP_ORDER"});
});

test("índice repetido, relógio repetido, regressivo ou colidindo no SDK são recusados", () => {
  for (const [time, index, code] of [[1.02, 9, "FRAME_ORDER"], [1, 10, "TIMESTAMP_ORDER"],
    [.99, 10, "TIMESTAMP_ORDER"], [1.0001, 10, "TIMESTAMP_ORDER"]]) {
    const clock = new SourceTimeline();
    clock.step(1, 9);
    assert.deepEqual(clock.step(time, index), {code});
    assert.equal(clock.unobservable, 1);
  }
  assert.deepEqual([.5, 1.5, 2.5, 2.6, 33.333].map(detectorTimestamp), [0,2,2,3,33]);
});

test("limites de amostras e duração são independentes", () => {
  const fast = new SourceTimeline();
  for (let i = 0; i < 900; i++) assert.equal(fast.step(i / 60, i + 5).index, i);
  assert.deepEqual(fast.step(900/60, 905), {code: "SESSION_LIMIT"});
  const slow = new SourceTimeline();
  slow.step(0, 3);
  assert.deepEqual(slow.step(30, 4), {code: "SESSION_LIMIT"});
});

test("FPS médio pode encobrir jitter e ausência de clock fica explícita", () => {
  const samples = Array.from({length: 31}, (_, i) =>
    ({frame_index: i, timestamp_ms: i * 1000/30, state: "no_pose"}));
  assert.equal(metrics(samples, [1, 2, 3], null).ra13_cadence, "compatible");
  samples[12].timestamp_ms += 2;
  const summary = metrics(samples, [1, 2, 3], null);
  assert.equal(summary.source_observed_fps, 30);
  assert.equal(summary.ra13_cadence, "incompatible");
  assert.equal(summary.inference_ms.median, 2);
  assert.equal(summary.inference_ms.p95, 2.9);
  assert.equal(metrics([], [], null, "RAF_FALLBACK").ra13_cadence, "incompatible");
});

test("reference exige ordem, dimensão, hash e mesmos PNGs; registro público é mínimo", () => {
  const samples = [{frame_index: 0, timestamp_ms: 0, state: "pose", rgb_sha256: hash},
    {frame_index: 1, timestamp_ms: 1000/30, state: "no_pose", rgb_sha256: hash}];
  const reference = {header: {protocol: "live-pose/1", runtime: {kind: "python"}, width: 100, height: 80,
    pose_model_sha256: FULL_MODEL_SHA256, source_sha256: hash}, samples};
  const files = [{name: "0001.png", size: 1}, {name: "0000.png", size: 1}];
  assert.equal(referenceFrames(reference, files)[1].file, files[0]);
  assert.throws(() => referenceFrames(reference, [files[1]]), /exatamente/);
  samples[1].timestamp_ms += 1;
  assert.throws(() => referenceFrames(reference, files), /PTS/);
  const record = makeRecord({width: 100, height: 80, sourceHash: null, delegate: "GPU", environment: "controle"},
    [lostSample(0, 0)]);
  assert.deepEqual(Object.keys(record), ["header", "samples"]);
  assert.equal(record.header.runtime.delegate, "GPU");
  assert.equal(record.header.source_sha256, null);
});

test("hash calcula bytes efetivos de RGB em vez de reutilizar o esperado", async () => {
  assert.deepEqual(packedRgb(Uint8ClampedArray.of(255, 0, 1, 255, 2, 3, 4, 255)), Uint8Array.of(255, 0, 1, 2, 3, 4));
  assert.throws(() => packedRgb([1, 2, 3, 0]), /opacos/);
  assert.equal(await sha256(new Uint8Array()), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  await assert.rejects(checkedModel(new Blob(["wrong model"])), /SHA-256/);
});

test("recursos são liberados uma vez, inclusive aquisição tardia e falha parcial", () => {
  const released = [];
  const scope = new RunScope();
  scope.own("tracks", (resource) => released.push(resource));
  scope.own("model", (resource) => {released.push(resource); throw new Error("close failed");});
  scope.own("callback", (resource) => released.push(resource));
  scope.close();
  scope.close();
  assert.throws(() => scope.own("late", (item) => released.push(item)), {name: "AbortError"});
  assert.deepEqual(released, ["callback", "model", "tracks", "late"]);
  assert.equal(new RunScope().closed, false);
});

test("a dimensão PNG é validada antes da decodificação", async () => {
  const header = Buffer.from("89504e470d0a1a0a0000000d4948445200000500000002d0", "hex");
  assert.deepEqual(await pngDimensions(new Blob([header])), [1280,720]);
  await assert.rejects(pngDimensions(new Blob(["truncated"])), /IHDR/);
  header.writeUint32BE(10000, 16);
  await assert.rejects(pngDimensions(new Blob([header])), /Dimensões/);
});
