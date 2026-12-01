import assert from "node:assert/strict";
import test from "node:test";
import { createAnalysisClient } from "../src/services/api.ts";
import { isLlmFeedback, isLlmStatus } from "../src/types/api.ts";

const success = {
  experimental: true, status: "success", exercise: "bicep_curls", repetitions: 3, summary: "Boa execução.",
  points: [{ level: "ok", title: "Braço estica", detail: "Chegou a 176°." }, { level: "risk", title: "Tronco", detail: "Segure." }],
  provider: "openai", model: "gpt-4.1-mini", message: "Feedback experimental.",
};
const failure = { ...success, status: "error", summary: null, points: [], message: "[LLM_FAILED] x" };
const video = new File([new Uint8Array(4)], "a.mp4", { type: "video/mp4" });

function fakeFetch(status: number, body: unknown, seen: string[] = []): typeof fetch {
  return (async (url: string) => {
    seen.push(url);
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }) as unknown as typeof fetch;
}

test("LLM payloads follow the experimental contract", () => {
  assert.ok(isLlmFeedback(success));
  assert.ok(isLlmFeedback(failure));
  assert.ok(!isLlmFeedback({ ...success, experimental: false }));
  assert.ok(!isLlmFeedback({ ...success, points: [{ level: "perigo", title: "a", detail: "b" }] }));
  assert.ok(!isLlmFeedback({ ...success, points: [] }));
  assert.ok(!isLlmFeedback({ ...failure, summary: "x" }));
  assert.ok(isLlmStatus({ available: true, provider: "openai", model: "gpt-4o-mini", message: "ok" }));
  assert.ok(!isLlmStatus({ available: "yes", provider: null, model: null, message: "ok" }));
});

test("client calls /llm routes and rejects status/body mismatch", async () => {
  const seen: string[] = [];
  const client = createAnalysisClient({ baseUrl: "/api/v1", mode: "real" }, fakeFetch(200, success, seen));
  assert.equal((await client.llmFeedback(video)).result.summary, "Boa execução.");
  assert.deepEqual(seen, ["/api/v1/llm/feedback"]);
  const errored = createAnalysisClient({ baseUrl: "/api/v1", mode: "real" }, fakeFetch(503, failure));
  assert.equal((await errored.llmFeedback(video)).result.status, "error");
  const mismatch = createAnalysisClient({ baseUrl: "/api/v1", mode: "real" }, fakeFetch(200, failure));
  await assert.rejects(mismatch.llmFeedback(video));
});

test("demo mode never calls the LLM nor invents an answer", async () => {
  const seen: string[] = [];
  const client = createAnalysisClient({ baseUrl: "/api/v1", mode: "demo" }, fakeFetch(200, success, seen));
  assert.equal((await client.llmStatus()).available, false);
  await assert.rejects(client.llmFeedback(video));
  assert.deepEqual(seen, []);
});
