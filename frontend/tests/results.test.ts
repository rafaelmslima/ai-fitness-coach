import assert from "node:assert/strict";
import test from "node:test";
import { buildResultView, UNAVAILABLE } from "../src/hooks/resultView.ts";
import { demoAnalysis } from "../src/mocks/analysis.ts";
import type { AnalysisOutcome, AnalysisResult } from "../src/types/api.ts";

const real = (result: AnalysisResult, httpStatus = 200): AnalysisOutcome => ({ result, mode: "real", httpStatus });

const success: AnalysisResult = {
  status: "success", exercise: "bicep_curls", repetitions: 12, confidence: 0.874,
  duration_seconds: 24.5, processed_frames: 735, warnings: [], message: "Análise concluída.",
};

test("success shows every available field", () => {
  const view = buildResultView(real(success));
  assert.equal(view.kind, "success");
  if (view.kind !== "success") return;
  assert.equal(view.demo, false);
  assert.equal(view.exerciseName, "Rosca bíceps");
  assert.deepEqual(view.repetitions, { available: true, value: "12", unit: "repetições" });
  const [confidence, duration, frames] = view.metrics;
  assert.equal(confidence.value, "87%");
  assert.equal(confidence.fraction, 0.874);
  assert.match(confidence.note, /Não avalia a execução/);
  assert.equal(duration.value, "24,5 s");
  assert.equal(frames.value, "735");
  assert.deepEqual(view.warnings, []);
});

test("null is unavailable, never zero", () => {
  const view = buildResultView(real({
    ...success, repetitions: null, confidence: null, duration_seconds: null, processed_frames: null,
    warnings: ["Enquadramento insuficiente."],
  }));
  assert.equal(view.kind, "success");
  if (view.kind !== "success") return;
  assert.equal(view.repetitions.available, false);
  assert.equal(view.repetitions.value, UNAVAILABLE);
  for (const metric of view.metrics) {
    assert.equal(metric.available, false);
    assert.equal(metric.value, UNAVAILABLE);
    assert.equal(metric.fraction, undefined);
  }
  assert.deepEqual(view.warnings, ["Enquadramento insuficiente."]);
});

test("observed zero stays zero and one repetition is singular", () => {
  const zero = buildResultView(real({ ...success, repetitions: 0, confidence: 0 }));
  assert.ok(zero.kind === "success");
  assert.equal(zero.repetitions.value, "0");
  assert.equal(zero.metrics[0].value, "0%");
  const one = buildResultView(real({ ...success, repetitions: 1 }));
  assert.ok(one.kind === "success");
  assert.equal(one.repetitions.unit, "repetição");
});

test("API errors get a title, a next step and retry only when it can help", () => {
  const base = { ...success, status: "error" as const, exercise: null, repetitions: null, confidence: null };
  const busy = buildResultView(real({ ...base, message: "[SERVICE_BUSY] Capacidade esgotada." }, 503));
  assert.ok(busy.kind === "error");
  assert.equal(busy.code, "SERVICE_BUSY");
  assert.equal(busy.httpStatus, 503);
  assert.equal(busy.retryable, true);

  const pose = buildResultView(real({ ...base, message: "[INSUFFICIENT_POSE] Pose não detectada." }, 422));
  assert.ok(pose.kind === "error");
  assert.equal(pose.retryable, false);
  assert.equal(pose.text, "Pose não detectada.");
  assert.match(pose.hint, /corpo inteiro/);
});

test("demo provenance comes from mode, not from the message", () => {
  for (const scenario of ["success", "error", "low_quality"] as const) {
    const view = buildResultView({ result: demoAnalysis(scenario), mode: "demo", httpStatus: 200 });
    assert.equal(view.demo, true);
  }
  const realWithDemoText = buildResultView(real({ ...success, message: "DEMONSTRAÇÃO no texto" }));
  assert.equal(realWithDemoText.demo, false);
});

test("FPS and inconclusive codes from the real engine get specific guidance", () => {
  const base = { ...success, status: "error" as const, exercise: null, repetitions: null, confidence: null };
  const fps = buildResultView(real({ ...base,
    message: "[UNSUPPORTED_FPS] Modelo exige 30 FPS CFR; entrada informa 25 FPS. Não foi reamostrada." }, 422));
  assert.ok(fps.kind === "error");
  assert.equal(fps.code, "UNSUPPORTED_FPS");
  assert.match(fps.hint, /30 FPS/);
  assert.equal(fps.retryable, false);
  for (const code of ["UNSUPPORTED_TIMING", "UNRELIABLE_TIMESTAMPS", "NO_ELIGIBLE_WINDOWS", "NO_STRICT_MAJORITY", "TIED_VOTES"]) {
    const view = buildResultView(real({ ...base, message: `[${code}] detalhe` }, 422));
    assert.ok(view.kind === "error");
    assert.doesNotMatch(view.title, /não foi concluída/, code);
    assert.equal(view.retryable, false);
  }
  const pose = buildResultView(real({ ...base, message: "[POSE_FAILURE] Falha do SDK." }, 500));
  assert.ok(pose.kind === "error" && pose.retryable);
});

test("warning code prefixes are hidden from the reader", () => {
  const view = buildResultView(real({ ...success,
    warnings: ["[WINDOWS_EXCLUDED] 2 janelas não receberam previsão.", "Sem código."] }));
  assert.ok(view.kind === "success");
  assert.deepEqual(view.warnings, ["2 janelas não receberam previsão.", "Sem código."]);
});
