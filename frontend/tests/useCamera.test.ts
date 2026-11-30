import assert from "node:assert/strict";
import test from "node:test";
import { CAMERA_MESSAGES, openCamera, stopStream } from "../src/hooks/useCamera.ts";

const track = () => ({ stopped: false, stop() { this.stopped = true; } });
const streamOf = (...tracks: ReturnType<typeof track>[]) => ({ getTracks: () => tracks }) as unknown as MediaStream;

test("insecure context never calls getUserMedia", async () => {
  let called = false;
  const r = await openCamera("user", {
    isSecureContext: false,
    mediaDevices: { getUserMedia: async () => { called = true; return streamOf(); } } as unknown as MediaDevices,
  });
  assert.deepEqual(r, { stream: null, error: "insecure" });
  assert.equal(called, false);
  assert.equal(CAMERA_MESSAGES.insecure, "A câmera precisa de conexão segura. Abra pelo link https do modo demonstração.");
});

const failing = (name: string) => ({
  isSecureContext: true,
  mediaDevices: { getUserMedia: async () => { throw new DOMException("x", name); } } as unknown as MediaDevices,
});

test("permission denied and missing camera are distinguished", async () => {
  assert.equal((await openCamera("user", failing("NotAllowedError"))).error, "denied");
  assert.equal((await openCamera("user", failing("NotFoundError"))).error, "no_camera");
  assert.equal((await openCamera("user", failing("AbortError"))).error, "unknown");
});

test("success asks for the requested facing mode and no audio", async () => {
  let constraints: MediaStreamConstraints | undefined;
  const s = streamOf();
  const r = await openCamera("environment", {
    isSecureContext: true,
    mediaDevices: { getUserMedia: async (c: MediaStreamConstraints) => { constraints = c; return s; } } as unknown as MediaDevices,
  });
  assert.equal(r.stream, s);
  assert.equal(r.error, null);
  assert.deepEqual((constraints?.video as MediaTrackConstraints).facingMode, { ideal: "environment" });
  assert.equal(constraints?.audio, false);
});

test("stopStream stops every track", () => {
  const a = track(), b = track();
  stopStream(streamOf(a, b));
  assert.equal(a.stopped && b.stopped, true);
  stopStream(null);
});
