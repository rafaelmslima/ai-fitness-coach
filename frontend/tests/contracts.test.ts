import assert from "node:assert/strict";
import test from "node:test";
import { demoAnalysis } from "../src/mocks/analysis.ts";
import { createAnalysisClient, ApiTransportError } from "../src/services/api.ts";
import { isAnalysisResult } from "../src/types/api.ts";

test("demo labels all scenarios and never invents confidence, time or frames", () => {
  for (const scenario of ["success", "error", "low_quality"] as const) {
    const result = demoAnalysis(scenario);
    assert.ok(isAnalysisResult(result));
    assert.match(result.message, /DEMONSTRAÇÃO/);
    assert.equal(result.confidence, null);
    assert.equal(result.duration_seconds, null);
    assert.equal(result.processed_frames, null);
  }
  const first = demoAnalysis();
  first.warnings.push("local mutation");
  assert.equal(demoAnalysis().warnings.length, 1);
});

test("runtime validation rejects incomplete, nonfinite and inconsistent payloads", () => {
  const value = demoAnalysis();
  for (const changes of [{ confidence: NaN }, { repetitions: true }, { status: "error" },
    { exercise: null }, { message: " " }, { processed_frames: -1 }, { extra: 1 }]) {
    assert.equal(isAnalysisResult({ ...value, ...changes }), false);
  }
  const { confidence, ...incomplete } = value;
  assert.equal(isAnalysisResult(incomplete), false);
});

test("explicit demo mode performs no HTTP request", async () => {
  const client = createAnalysisClient({ baseUrl: "http://127.0.0.1:8000/api/v1", mode: "demo" },
    async () => { throw new Error("HTTP must not be called"); });
  const outcome = await client.analyze(new File(["test"], "demo.mp4"));
  assert.equal(outcome.mode, "demo");
});

test("real client sends multipart and keeps expected HTTP error and mode", async () => {
  const http: typeof fetch = async (url, init) => {
    assert.equal(url, "http://127.0.0.1:8000/api/v1/analyze");
    assert.ok(init?.body instanceof FormData);
    assert.ok(init.body.get("file") instanceof File);
    assert.equal(init.headers, undefined);
    return new Response(JSON.stringify(demoAnalysis("error")), {
      status: 503, headers: { "X-Analysis-Mode": "real", "Content-Type": "application/json" },
    });
  };
  const client = createAnalysisClient({ baseUrl: "http://127.0.0.1:8000/api/v1/", mode: "real" }, http);
  const outcome = await client.analyze(new File(["test"], "example.mp4"));
  assert.equal(outcome.httpStatus, 503);
  assert.equal(outcome.result.status, "error");
});

test("network failures never fall back to demo", async () => {
  const client = createAnalysisClient({ baseUrl: "http://127.0.0.1:8000/api/v1", mode: "real" },
    async () => { throw new Error("offline"); });
  await assert.rejects(client.analyze(new File(["test"], "example.mp4")), ApiTransportError);
});

test("a relative base URL keeps same-origin requests for the single-port demo", async () => {
  let called = "";
  const client = createAnalysisClient({ baseUrl: "/api/v1", mode: "real" }, async (url) => {
    called = String(url);
    return new Response(JSON.stringify(demoAnalysis("error")), {
      status: 422, headers: { "X-Analysis-Mode": "real", "Content-Type": "application/json" },
    });
  });
  await client.analyze(new File(["test"], "example.mp4"));
  assert.equal(called, "/api/v1/analyze");
  assert.throws(() => createAnalysisClient({ baseUrl: "//evil.example/api", mode: "real" }));
});
