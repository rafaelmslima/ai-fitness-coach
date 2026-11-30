import assert from "node:assert/strict";
import test from "node:test";
import {
  analysisReducer, canAnalyze, checkVideoDuration, checkVideoFile, createPreviewUrls,
  describeApiError, estimateAnalysisSeconds, initialAnalysisState, MAX_VIDEO_BYTES, type AnalysisState,
} from "../src/hooks/analysisState.ts";
import { demoAnalysis } from "../src/mocks/analysis.ts";
import type { AnalysisOutcome } from "../src/types/api.ts";

const mp4 = (name = "treino.mp4", size = 1024) =>
  new File([new Uint8Array(size)], name, { type: "video/mp4" });
const outcome: AnalysisOutcome = { result: demoAnalysis(), mode: "demo", httpStatus: 200 };

function idOf(state: AnalysisState) {
  assert.ok("id" in state);
  return state.id;
}

test("superficial check accepts MP4 and MOV up to the byte limit", () => {
  assert.equal(checkVideoFile({ name: "a.MP4", type: "video/mp4", size: MAX_VIDEO_BYTES }), null);
  assert.equal(checkVideoFile({ name: "a.mp4", type: "", size: 10 }), null);
  assert.equal(checkVideoFile({ name: "a.MOV", type: "video/quicktime", size: MAX_VIDEO_BYTES }), null);
  assert.equal(checkVideoFile({ name: "a.mov", type: "video/mp4", size: 10 }), null);
  assert.equal(checkVideoFile({ name: "a.mov", type: "", size: 10 }), null);
  assert.equal(checkVideoFile({ name: "a.mov", type: "application/octet-stream", size: 10 }), null);
  assert.match(checkVideoFile({ name: "a.mov", type: "text/plain", size: 10 })!, /MP4 ou MOV/);
  assert.match(checkVideoFile({ name: "a.mp4.txt", type: "text/plain", size: 10 })!, /MP4/);
  assert.match(checkVideoFile({ name: "a.mp4", type: "video/mp4", size: 0 })!, /vazio/);
  assert.equal(MAX_VIDEO_BYTES, 104_857_600);
  assert.match(checkVideoFile({ name: "a.mp4", type: "video/mp4", size: MAX_VIDEO_BYTES + 1 })!, /100 MB/);
});

test("duration blocks only when known and above 30 s", () => {
  assert.equal(checkVideoDuration(30), null);
  assert.equal(checkVideoDuration(Number.NaN), null);
  assert.equal(checkVideoDuration(Number.POSITIVE_INFINITY), null);
  assert.match(checkVideoDuration(31.2)!, /31,2 s/);
});

test("analyze is disabled without a valid file and during the request", () => {
  assert.equal(canAnalyze(initialAnalysisState), false);
  const rejected = analysisReducer(initialAnalysisState, { type: "select", file: mp4("x.avi") });
  assert.equal(rejected.phase, "rejected");
  assert.equal(canAnalyze(rejected), false);

  const ready = analysisReducer(initialAnalysisState, { type: "select", file: mp4() });
  assert.equal(canAnalyze(ready), true);
  const tooLong = analysisReducer(ready, { type: "duration", id: idOf(ready), seconds: 45 });
  assert.equal(canAnalyze(tooLong), false);

  const processing = analysisReducer(ready, { type: "start", id: idOf(ready) });
  assert.equal(processing.phase, "processing");
  assert.equal(canAnalyze(processing), false);
  assert.equal(analysisReducer(processing, { type: "start", id: idOf(ready) }), processing);
  // Durante a chamada, trocar ou remover o arquivo é ignorado.
  assert.equal(analysisReducer(processing, { type: "select", file: mp4("b.mp4") }), processing);
  assert.equal(analysisReducer(processing, { type: "clear" }), processing);
});

test("a new selection drops the previous result and late responses are ignored", () => {
  const first = analysisReducer(initialAnalysisState, { type: "select", file: mp4("a.mp4") });
  const running = analysisReducer(first, { type: "start", id: idOf(first) });
  const done = analysisReducer(running, { type: "succeed", id: idOf(first), outcome });
  assert.equal(done.phase, "done");

  const second = analysisReducer(done, { type: "select", file: mp4("b.mp4") });
  assert.equal(second.phase, "ready");
  assert.ok(!("outcome" in second));
  assert.notEqual(idOf(second), idOf(first));

  const late = analysisReducer(second, { type: "succeed", id: idOf(first), outcome });
  assert.equal(late, second);
  const staleDuration = analysisReducer(second, { type: "duration", id: idOf(first), seconds: 99 });
  assert.equal(staleDuration, second);
});

test("reset keeps file and duration but drops the result", () => {
  const ready = analysisReducer(initialAnalysisState, { type: "select", file: mp4() });
  const timed = analysisReducer(ready, { type: "duration", id: idOf(ready), seconds: 12 });
  const done = analysisReducer(analysisReducer(timed, { type: "start", id: idOf(ready) }),
    { type: "succeed", id: idOf(ready), outcome });
  const reset = analysisReducer(done, { type: "reset" });
  assert.equal(reset.phase, "ready");
  assert.ok(reset.phase === "ready" && reset.duration === 12 && reset.file === (done as { file: File }).file);
  assert.notEqual(idOf(reset), idOf(done));
  assert.equal(canAnalyze(reset), true);
  assert.equal(analysisReducer(ready, { type: "reset" }), ready);
});

test("a failed request can be retried with the same file", () => {
  const ready = analysisReducer(initialAnalysisState, { type: "select", file: mp4() });
  const running = analysisReducer(ready, { type: "start", id: idOf(ready) });
  const failed = analysisReducer(running, { type: "fail", id: idOf(ready), error: "offline" });
  assert.equal(failed.phase, "failed");
  assert.equal(canAnalyze(failed), true);
  assert.equal(analysisReducer(failed, { type: "start", id: idOf(ready) }).phase, "processing");
});

test("preview URLs are revoked on swap and on removal", () => {
  const created: string[] = [];
  const revoked: string[] = [];
  let n = 0;
  const previews = createPreviewUrls(() => { const url = `blob:${++n}`; created.push(url); return url; },
    (url) => revoked.push(url));
  assert.equal(previews.show(mp4("a.mp4")), "blob:1");
  assert.equal(previews.show(mp4("b.mp4")), "blob:2");
  assert.deepEqual(revoked, ["blob:1"]);
  assert.equal(previews.show(null), null);
  previews.dispose();
  assert.deepEqual(revoked, ["blob:1", "blob:2"]);
  assert.equal(created.length, 2);
});

test("API error codes become a title and a next step", () => {
  const known = describeApiError("[VIDEO_TOO_LONG] Duração acima do limite.");
  assert.equal(known.code, "VIDEO_TOO_LONG");
  assert.match(known.hint, /30 segundos/);
  const unknown = describeApiError("Falha sem código.");
  assert.equal(unknown.code, null);
  assert.match(unknown.hint, /Tente de novo/);
  assert.doesNotMatch(JSON.stringify(unknown), /Falha sem código/);
});

test("UNSUPPORTED_FORMAT keeps the format message, except for an unreadable .mp4/.mov", () => {
  const message = "[UNSUPPORTED_FORMAT] O arquivo precisa ser um vídeo MP4 ou MOV compatível.";
  for (const name of ["a.avi", "a.webm", "a.txt"]) {
    const error = describeApiError(message, name);
    assert.equal(error.title, "Este formato de vídeo não abre aqui");
    assert.match(error.hint, /MP4 ou MOV/);
  }
  assert.equal(describeApiError(message).title, "Este formato de vídeo não abre aqui");
  for (const name of ["a.mov", "A.MP4"]) {
    const error = describeApiError(message, name);
    assert.equal(error.code, "UNSUPPORTED_FORMAT");
    assert.equal(error.title, "Não conseguimos abrir o vídeo");
    assert.match(error.hint, /grave de novo pela câmera/);
  }
});

test("wait estimate scales with the video, bounds extremes, and allows unknown metadata", () => {
  assert.equal(estimateAnalysisSeconds(3), 10);
  assert.equal(estimateAnalysisSeconds(12), 25);
  assert.equal(estimateAnalysisSeconds(29), 60);
  assert.equal(estimateAnalysisSeconds(90), 60);
  assert.equal(estimateAnalysisSeconds(null), null);
  assert.equal(estimateAnalysisSeconds(Number.NaN), null);
  assert.equal(estimateAnalysisSeconds(0), null);
});
