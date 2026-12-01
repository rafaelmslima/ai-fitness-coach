import assert from "node:assert/strict";
import test from "node:test";
import { applyFeedback, dropPending, liveView, setsView } from "../src/hooks/liveView.ts";
import type { LiveFeedbackMessage, LiveStateMessage } from "../src/services/liveClient.ts";

const base: LiveStateMessage = {
  type: "state", t: 1, state: "waiting", exercise: null, repetitions: null,
  current_set: null, rest_elapsed_s: null, sets: [], tip: null, measured_fps: null,
};
const st = (patch: Partial<LiveStateMessage>): LiveStateMessage => ({ ...base, ...patch });

test("waiting asks to position the device", () => {
  const v = liveView(st({}), "open");
  assert.equal(v.headline, "Posicione o aparelho");
  assert.equal(v.detail, "Fique de corpo inteiro no quadro");
  assert.equal(v.count, null);
});

test("active without exercise says it is recognizing", () => {
  assert.equal(liveView(st({ state: "active" }), "open").headline, "Reconhecendo o exercício…");
});

test("recognizing still shows the count, so the user sees the set being counted", () => {
  const v = liveView(st({ state: "active", repetitions: 2, current_set: { index: 1, elapsed_s: 12 } }), "open");
  assert.equal(v.headline, "Reconhecendo o exercício…");
  assert.equal(v.count, 2);
  assert.equal(v.detail, "Série 1 · 0:12");
});

test("recognizing with unavailable count shows no number", () => {
  const v = liveView(st({ state: "active", repetitions: null }), "open");
  assert.equal(v.count, null);
  assert.equal(v.detail, "Continue se movimentando");
});

test("active with squats shows name and count", () => {
  const v = liveView(st({ state: "active", exercise: "squats", repetitions: 7 }), "open");
  assert.equal(v.headline, "Agachamento");
  assert.equal(v.count, 7);
});

test("null repetitions is unavailable, not zero", () => {
  const v = liveView(st({ state: "active", exercise: "squats", repetitions: null }), "open");
  assert.equal(v.count, null);
  assert.equal(v.detail, "Contando…");
});

test("zero repetitions stays zero", () => {
  assert.equal(liveView(st({ state: "active", exercise: "squats", repetitions: 0 }), "open").count, 0);
});

test("rest shows elapsed time", () => {
  const v = liveView(st({ state: "rest", rest_elapsed_s: 32 }), "open");
  assert.equal(v.headline, "Descansando");
  assert.equal(v.detail, "0:32");
});

test("no_person is not rest", () => {
  const v = liveView(st({ state: "no_person" }), "open");
  assert.equal(v.headline, "Não estou te vendo");
  assert.equal(v.detail, "Fique de corpo inteiro na frente da câmera");
});

test("connection error and exercise names", () => {
  assert.equal(liveView(null, "error").headline, "A análise ao vivo está indisponível agora");
  assert.equal(liveView(st({ state: "active", exercise: "bicep_curls", repetitions: 1 }), "open").headline, "Rosca bíceps");
  assert.equal(liveView(st({ state: "active", exercise: "jumping_jacks", repetitions: 1 }), "open").headline, "Polichinelo");
});

test("sets are listed with friendly labels", () => {
  const v = liveView(st({
    state: "rest", rest_elapsed_s: 3,
    sets: [
      { index: 1, exercise: "squats", repetitions: 10, duration_s: 28.4 },
      { index: 2, exercise: "bicep_curls", repetitions: 1, duration_s: 5 },
      { index: 3, exercise: "jumping_jacks", repetitions: null, duration_s: 5 },
    ],
  }), "open");
  assert.deepEqual(v.sets, [
    { index: 1, label: "Série 1 · Agachamento", reps: "10 repetições" },
    { index: 2, label: "Série 2 · Rosca bíceps", reps: "1 repetição" },
    { index: 3, label: "Série 3 · Polichinelo", reps: "Contagem indisponível" },
  ]);
});

test("connecting and no state yet", () => {
  assert.equal(liveView(null, "connecting").headline, "Conectando…");
  assert.equal(liveView(null, "open").headline, "Posicione o aparelho");
});

test("setsView shows an unavailable count as text, never as zero", () => {
  const [row] = setsView([{ index: 1, exercise: "squats", repetitions: null, duration_s: 6 }]);
  assert.equal(row.reps, "Contagem indisponível");
  assert.ok(!row.reps.includes("0"));
});

test("exercise name only after the server repeats it for 2 s in the same set; count always passes", async () => {
  const { stabilizeExercise, initialStability } = await import("../src/hooks/liveView.ts");
  const active = (exercise: LiveStateMessage["exercise"], index = 1, repetitions: number | null = 3) =>
    st({ state: "active", exercise, repetitions, current_set: { index, elapsed_s: 1 } });
  let s = initialStability;
  const step = (message: LiveStateMessage, now: number) => {
    const out = stabilizeExercise(s, message, now);
    s = out.stability;
    return out.state;
  };
  const early = step(active("bicep_curls"), 0);
  assert.equal(early.exercise, null); // rosca piscando no começo: nome escondido
  assert.equal(early.repetitions, 3); // mas a contagem aparece
  assert.equal(step(active("squats"), 1000).exercise, null); // trocou: recomeça a espera
  assert.equal(step(active("squats"), 2000).exercise, null);
  const shown = step(active("squats"), 3000);
  assert.equal(shown.exercise, "squats");
  assert.equal(shown.repetitions, 3);
  assert.equal(step(active(null), 4000).exercise, null); // servidor sem decisão: Reconhecendo
  assert.equal(step(active("squats", 2), 5000).exercise, null); // série nova começa do zero
  assert.equal(step(st({ state: "rest", rest_elapsed_s: 1 }), 6000).state, "rest");
});

const fb = (patch: Partial<LiveFeedbackMessage>): LiveFeedbackMessage => ({ type: "feedback", set: 1, status: "pending", ...patch });
const POINTS = [{ level: "attention" as const, title: "Tronco", detail: "Mantenha o peito aberto." }];

test("feedback: pending, then success replaces it", () => {
  let map = applyFeedback({}, fb({}));
  assert.deepEqual(map, { 1: { status: "pending" } });
  map = applyFeedback(map, fb({ status: "success", summary: "Boa execução.", points: POINTS, model: "m" }));
  assert.deepEqual(map[1], { status: "success", summary: "Boa execução.", points: POINTS, model: "m" });
});

test("feedback: late pending never undoes a result", () => {
  const done = applyFeedback({}, fb({ status: "success", summary: "ok", points: POINTS }));
  assert.equal(applyFeedback(done, fb({}))[1].status, "success");
  const failed = applyFeedback({}, fb({ status: "error", message: "Falhou." }));
  assert.deepEqual(applyFeedback(failed, fb({}))[1], { status: "error", message: "Falhou." });
});

test("feedback: error keeps the server message or falls back to a friendly one", () => {
  assert.deepEqual(applyFeedback({}, fb({ status: "error", message: "Sem corpo." }))[1], { status: "error", message: "Sem corpo." });
  assert.equal((applyFeedback({}, fb({ status: "error" }))[1] as { message: string }).message,
    "Não foi possível avaliar esta série agora.");
});

test("feedback: malformed success becomes an error, never invented text", () => {
  assert.equal(applyFeedback({}, fb({ status: "success", summary: "", points: [] }))[1].status, "error");
  assert.equal(applyFeedback({}, fb({ status: "success", summary: "x" }))[1].status, "error");
});

test("feedback: sets are independent and bad input is ignored", () => {
  let map = applyFeedback({}, fb({ set: 1 }));
  map = applyFeedback(map, fb({ set: 2 }));
  map = applyFeedback(map, fb({ set: 1, status: "error", message: "x" }));
  assert.deepEqual(Object.keys(map), ["1", "2"]);
  assert.equal(map[2].status, "pending");
  const same = applyFeedback(map, { type: "feedback", set: 3, status: "weird" as never });
  assert.equal(same, map);
});

test("feedback: dropPending keeps results and clears waiting", () => {
  const map = applyFeedback(applyFeedback({}, fb({ set: 1, status: "success", summary: "ok", points: POINTS })), fb({ set: 2 }));
  assert.deepEqual(Object.keys(dropPending(map)), ["1"]);
  const settled = dropPending(map);
  assert.equal(dropPending(settled), settled);
});
