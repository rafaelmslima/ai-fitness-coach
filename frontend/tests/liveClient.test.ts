import assert from "node:assert/strict";
import test from "node:test";
import { connectLive, encodeFrame, liveUrl, parseServerMessage } from "../src/services/liveClient.ts";

test("encodeFrame prepends the capture time as float64 little-endian", () => {
  const jpeg = new Uint8Array([0xff, 0xd8, 1, 2, 3, 0xff, 0xd9]).buffer;
  const out = encodeFrame(1234.5, jpeg);
  assert.equal(out.byteLength, 8 + jpeg.byteLength);
  assert.equal(new DataView(out).getFloat64(0, true), 1234.5);
  assert.deepEqual([...new Uint8Array(out, 8)], [...new Uint8Array(jpeg)]);
});

test("parseServerMessage accepts the five message types", () => {
  const ready = parseServerMessage(JSON.stringify({ type: "ready", protocol: "live/1", max_side: 960, target_fps: 30, jpeg_quality: 0.6 }));
  assert.equal(ready?.type, "ready");
  assert.equal(parseServerMessage(JSON.stringify({ type: "pose", t: 1, landmarks: null }))?.type, "pose");
  assert.equal(parseServerMessage(JSON.stringify({
    type: "state", t: 1, state: "waiting", exercise: null, repetitions: null, current_set: null,
    rest_elapsed_s: null, sets: [], tip: null, measured_fps: null,
  }))?.type, "state");
  assert.equal(parseServerMessage(JSON.stringify({ type: "error", code: "BUSY", message: "x" }))?.type, "error");
  assert.equal(parseServerMessage(JSON.stringify({ type: "closed", sets: [] }))?.type, "closed");
});

test("parseServerMessage returns null for invalid JSON or unknown types", () => {
  assert.equal(parseServerMessage("{nope"), null);
  assert.equal(parseServerMessage(JSON.stringify({ type: "banana" })), null);
  assert.equal(parseServerMessage(JSON.stringify([1, 2])), null);
  assert.equal(parseServerMessage("null"), null);
});

test("liveUrl follows the page origin and scheme", () => {
  assert.equal(liveUrl({ protocol: "https:", host: "demo.example:8443" }), "wss://demo.example:8443/api/v1/live");
  assert.equal(liveUrl({ protocol: "http:", host: "localhost:5173" }), "ws://localhost:5173/api/v1/live");
});

class FakeSocket {
  static last: FakeSocket;
  readyState = 0;
  bufferedAmount = 0;
  binaryType = "";
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  url: string;
  constructor(url: string) { this.url = url; FakeSocket.last = this; }
  send(data: unknown) { this.sent.push(data); }
  close() { this.readyState = 3; this.onclose?.(); }
  open() { this.readyState = 1; this.onopen?.(); }
}

const blob = (n: number) => new Blob([new Uint8Array(n)]);

test("start is sent after open and frames are skipped under back-pressure", async () => {
  const events: string[] = [];
  const conn = connectLive("ws://x/api/v1/live", {
    onOpen: () => events.push("open"),
    onMessage: (m) => events.push(m.type),
    onClose: () => events.push("close"),
    onError: () => events.push("error"),
  }, FakeSocket as unknown as typeof WebSocket);
  const socket = FakeSocket.last;
  conn.start("user");
  assert.deepEqual(socket.sent, []);
  socket.open();
  assert.deepEqual(JSON.parse(socket.sent[0] as string), { type: "start", protocol: "live/1", facing: "user" });
  assert.equal(await conn.sendFrame(10, blob(20)), true);
  assert.equal(socket.sent.length, 2);
  socket.bufferedAmount = 2_000_001;
  assert.equal(await conn.sendFrame(20, blob(20)), false);
  assert.equal(socket.sent.length, 2);
  socket.onmessage?.({ data: JSON.stringify({ type: "closed", sets: [] }) });
  socket.onmessage?.({ data: "garbage" });
  assert.deepEqual(events, ["open", "closed"]);
  conn.stop();
  assert.deepEqual(JSON.parse(String(socket.sent.at(-1))), { type: "stop" });
});

test("finish sends stop and resolves with the closed message", async () => {
  const conn = connectLive("ws://x/api/v1/live", { onMessage: () => undefined, onClose: () => undefined, onError: () => undefined }, FakeSocket as unknown as typeof WebSocket);
  const socket = FakeSocket.last;
  socket.open();
  const pending = conn.finish(3000);
  assert.deepEqual(JSON.parse(String(socket.sent.at(-1))), { type: "stop" });
  const sets = [{ index: 1, exercise: "squats", repetitions: 5, duration_s: 9 }];
  socket.onmessage?.({ data: JSON.stringify({ type: "closed", sets }) });
  assert.deepEqual(await pending, { type: "closed", sets });
  assert.equal(socket.readyState, 3);
});

test("finish gives up after the timeout when the server never answers", async () => {
  const conn = connectLive("ws://x/api/v1/live", { onMessage: () => undefined, onClose: () => undefined, onError: () => undefined }, FakeSocket as unknown as typeof WebSocket);
  const socket = FakeSocket.last;
  socket.open();
  assert.equal(await conn.finish(30), null);
  assert.equal(socket.readyState, 3);
});
