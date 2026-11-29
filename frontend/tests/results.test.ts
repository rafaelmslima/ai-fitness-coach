import assert from "node:assert/strict";
import test from "node:test";
import { buildResultView } from "../src/hooks/resultView.ts";
import { demoAnalysis } from "../src/mocks/analysis.ts";
import type { AnalysisOutcome, AnalysisResult } from "../src/types/api.ts";

const real = (result: AnalysisResult, httpStatus = 200): AnalysisOutcome => ({ result, mode: "real", httpStatus });

const success: AnalysisResult = {
  status: "success", exercise: "bicep_curls", repetitions: 12, confidence: 0.874,
  duration_seconds: 24.5, processed_frames: 735, warnings: [], message: "Análise concluída.",
};

test("success shows exercise and repetitions without technical fields or raw messages", () => {
  const view = buildResultView(real(success));
  assert.equal(view.kind, "success");
  if (view.kind !== "success") return;
  assert.equal(view.demo, false);
  assert.equal(view.exerciseName, "Rosca bíceps");
  assert.deepEqual(view.repetitions, { value: "12", unit: "repetições" });
  assert.deepEqual(view.tips, []);
  assert.doesNotMatch(JSON.stringify(view), /confidence|duração|frames|Análise concluída/);
});

test("null stays unavailable and gets a recording tip if the server does not supply one", () => {
  const view = buildResultView(real({
    ...success, repetitions: null, confidence: null, duration_seconds: null, processed_frames: null,
    warnings: ["[COUNTING_INCONCLUSIVE] Problema técnico.", "[TIP_VISIBILITY] Afaste um pouco o celular."],
  }));
  assert.equal(view.kind, "success");
  if (view.kind !== "success") return;
  assert.equal(view.repetitions, null);
  assert.equal(view.tips.length, 2);
  assert.match(view.tips[0], /Comece e termine na posição inicial/);
  assert.equal(view.tips[1], "Afaste um pouco o celular.");
});

test("a specific curl tip replaces the fallback for unavailable counts", () => {
  const view = buildResultView(real({
    ...success, repetitions: null,
    warnings: ["[TIP_CURL_SIDE_VIEW] Na rosca, grave de lado."],
  }));
  assert.ok(view.kind === "success");
  assert.equal(view.repetitions, null);
  assert.deepEqual(view.tips, ["Na rosca, grave de lado."]);
});

test("observed zero stays zero and one repetition is singular", () => {
  const zero = buildResultView(real({ ...success, repetitions: 0, confidence: 0 }));
  assert.ok(zero.kind === "success");
  assert.equal(zero.repetitions?.value, "0");
  const one = buildResultView(real({ ...success, repetitions: 1 }));
  assert.ok(one.kind === "success");
  assert.equal(one.repetitions?.unit, "repetição");
});

test("API errors get a title, a next step and retry only when it can help", () => {
  const base = { ...success, status: "error" as const, exercise: null, repetitions: null, confidence: null };
  const busy = buildResultView(real({ ...base, message: "[SERVICE_BUSY] Capacidade esgotada." }, 503));
  assert.ok(busy.kind === "error");
  assert.equal(busy.retryable, true);
  assert.match(busy.title, /outro vídeo/);

  const pose = buildResultView(real({ ...base, message: "[INSUFFICIENT_POSE] Pose não detectada." }, 422));
  assert.ok(pose.kind === "error");
  assert.equal(pose.retryable, false);
  assert.match(pose.hint, /corpo inteiro/);
  assert.doesNotMatch(JSON.stringify(pose), /Pose não detectada|INSUFFICIENT_POSE|422/);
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
    message: "[UNSUPPORTED_FPS] Vídeo abaixo do FPS mínimo medido." }, 422));
  assert.ok(fps.kind === "error");
  assert.match(fps.hint, /modo normal de vídeo/);
  assert.equal(fps.retryable, false);
  for (const code of ["UNSUPPORTED_TIMING", "UNRELIABLE_TIMESTAMPS", "NO_ELIGIBLE_WINDOWS", "NO_STRICT_MAJORITY", "TIED_VOTES"]) {
    const view = buildResultView(real({ ...base, message: `[${code}] detalhe` }, 422));
    assert.ok(view.kind === "error");
    assert.doesNotMatch(view.title, /não foi concluída/, code);
    assert.doesNotMatch(JSON.stringify(view), /FPS|PTS|CFR|timestamps|\bjanela|\bvotos?\b/i);
    assert.equal(view.retryable, false);
  }
  const pose = buildResultView(real({ ...base, message: "[POSE_FAILURE] Falha do SDK." }, 500));
  assert.ok(pose.kind === "error" && pose.retryable);
});

test("only the first three friendly tips are shown, with their prefixes removed", () => {
  const view = buildResultView(real({ ...success,
    warnings: [
      "[WINDOWS_EXCLUDED] 2 janelas não receberam previsão.",
      "[FPS_RESAMPLED] 30 FPS", "Sem código.",
      "[TIP_VISIBILITY] Afaste o celular.",
      "[INFO_RECORDING] Apoie o celular.",
      "[TIP_ONE_EXERCISE] Grave um exercício.",
      "[TIP_VIDEO_BOUNDARIES] Faça uma pausa no fim.",
    ] }));
  assert.ok(view.kind === "success");
  assert.deepEqual(view.tips, ["Afaste o celular.", "Apoie o celular.", "Grave um exercício."]);
});
