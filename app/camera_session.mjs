import {
  SDK_ROOT, SDK_VERSION, POSE_OPTIONS, MAX_SAMPLES, MAX_SOURCE_MS, RunScope, ScoreAudit, SourceTimeline,
  checkedModel, checkDimensions, detectorTimestamp, lostSample, makeRecord, metrics, packedRgb, pngDimensions, referenceFrames,
  serializePose, sha256,
} from "./camera_protocol.mjs";

const el = (id) => document.getElementById(id);
const video = el("video-preview");
const overlay = el("canvas-overlay");
const overlayContext = overlay.getContext("2d");
const environment = navigator.userAgent.slice(0, 200);
const root = new URL(document.documentElement.dataset.sdkRoot || SDK_ROOT, document.baseURI);
let active = null;
let last = null;

function status(message, kind = "info") {
  el("status").textContent = message;
  el("status").dataset.kind = kind;
}

function buttons() {
  const ready = !active && el("pose-model").files.length === 1;
  el("btn-start").disabled = !ready;
  el("btn-offline").disabled = !ready || !el("python-reference").files.length || !el("png-frames").files.length;
  el("btn-stop").disabled = !active;
  el("btn-export").disabled = !!active || !last?.record;
  el("btn-diagnostics").disabled = !!active || !last;
  el("camera-select").disabled = active?.mode === "offline";
  el("delegate").disabled = !!active;
}

function display(s, audit) {
  const format = (value, unit) => value === null ? "—" : value.toFixed(2) + unit;
  el("m-fps").textContent = format(s.source_observed_fps, " fps");
  el("m-latency").textContent = format(s.inference_ms.median, " ms") + " / " + format(s.inference_ms.p95, " ms");
  el("m-samples").textContent = s.frames_processed;
  el("m-dropped").textContent = s.frame_lost + " / " + s.unobservable;
  el("m-cadence").textContent = {compatible: "Compatível", incompatible: "Incompatível", unconfirmed: "Indeterminada"}[s.ra13_cadence];
  const {visibility, presence} = audit.report().run;
  el("presence-summary").textContent = "Visibility válida " + visibility.counts.valid + "/" + visibility.total
    + " · Presence válida " + presence.counts.valid + "/" + presence.total;
}

function draw(points) {
  overlay.width = Math.max(1, video.videoWidth);
  overlay.height = Math.max(1, video.videoHeight);
  overlay.style.aspectRatio = overlay.width + "/" + overlay.height;
  overlayContext.fillStyle = "#65d6a6";
  for (const point of points ?? []) {
    if (!Number.isFinite(point.x) || !Number.isFinite(point.y)) continue;
    overlayContext.beginPath();
    overlayContext.arc(point.x * overlay.width, point.y * overlay.height, 3, 0, 2 * Math.PI);
    overlayContext.fill();
  }
}

async function asset(scope, url, mime) {
  const response = await fetch(url, {signal: scope.signal});
  if (!response.ok) throw new Error("Falha ao carregar artefato MediaPipe fixado (HTTP " + response.status + ").");
  const bytes = await response.arrayBuffer();
  const digest = await sha256(bytes);
  const blob = scope.own(URL.createObjectURL(new Blob([bytes], {type: mime})), URL.revokeObjectURL);
  return {name: new URL(url).pathname.split("/").at(-1), sha256: digest, blob};
}

async function createLandmarker(run, model) {
  const {scope} = run;
  const bundle = await asset(scope, new URL("vision_bundle.mjs", root), "text/javascript");
  const {PoseLandmarker, FilesetResolver} = await import(bundle.blob);
  const paths = await FilesetResolver.forVisionTasks(new URL("wasm", root).href);
  const [loader, wasm] = await Promise.all([
    asset(scope, paths.wasmLoaderPath, "text/javascript"),
    asset(scope, paths.wasmBinaryPath, "application/wasm"),
  ]);
  scope.assertOpen();
  const landmarker = await PoseLandmarker.createFromOptions({
    wasmLoaderPath: loader.blob, wasmBinaryPath: wasm.blob,
  }, {...POSE_OPTIONS, baseOptions: {modelAssetBuffer: model.bytes, delegate: run.delegate}});
  run.landmarker = scope.own(landmarker, (item) => item.close());
  run.assets = [bundle, loader, wasm].map(({name, sha256: hash}) => ({name, sha256: hash}));
}

function begin(mode) {
  if (active) return null;
  last = null;
  const run = {
    scope: new RunScope(), mode, delegate: el("delegate").value, width: null, height: null,
    sourceHash: null, samples: [], latencies: [], scores: new ScoreAudit(), assets: [],
    timeline: mode === "camera" ? new SourceTimeline() : null, fallbackCallbacks: 0, clockMode: mode === "offline" ? "reference_pts" : null, started: performance.now(),
  };
  active = run;
  buttons();
  display(metrics([], [], null), run.scores);
  return run;
}

function finish(run, code, message, {error = false, keepSamples = true} = {}) {
  if (active !== run) return;
  active = null;
  const elapsed = performance.now() - run.started;
  run.scope.close();
  draw(null);
  const observed = metrics(run.samples, run.latencies, run.timeline, run.clockMode === "raf_diagnostic" ? "RAF_FALLBACK" : code);
  last = {
    record: keepSamples && run.samples.length ? makeRecord({...run, environment}, run.samples) : null,
    diagnostic: {
      format: "en01-diagnostics/1", mode: run.mode, termination: code, environment, source_clock: run.clockMode,
      runtime: {sdk_version: SDK_VERSION, delegate: run.delegate, artifacts: run.assets, options: POSE_OPTIONS},
      source_sha256: run.sourceHash, inference_image: run.width ? {width: run.width, height: run.height} : null,
      elapsed_wall_ms: elapsed, processed_per_wall_second: elapsed ? observed.frames_processed * 1000 / elapsed : null,
      raf_callbacks_without_source_clock: run.fallbackCallbacks,
      metrics: observed, scores: run.scores.report(),
    },
  };
  status(message, error ? "error" : "info");
  display(observed, run.scores);
  buttons();
}

function closeCurrent(code, message) {
  if (active) {
    // Um replay incompleto nunca sai como registro pareado.
    finish(active, code, message, {keepSamples: active.mode === "camera"});
  }
}

function setDimensions(run, width, height) {
  checkDimensions(width, height);
  if (run.width !== null && (run.width !== width || run.height !== height)) return false;
  run.width = width;
  run.height = height;
  return true;
}

function infer(run, input, index, timestamp, rgbHash) {
  const started = performance.now();
  const result = run.landmarker.detectForVideo(input, detectorTimestamp(timestamp));
  run.latencies.push(performance.now() - started);
  run.samples.push(serializePose(result, index, timestamp, run.scores, rgbHash));
  return result.landmarks[0] ?? null;
}

function scheduleCamera(run) {
  let id = null;
  if (typeof video.requestVideoFrameCallback !== "function" || typeof video.cancelVideoFrameCallback !== "function") {
    run.clockMode = "raf_diagnostic";
    const loop = () => {
      if (run.scope.closed) return;
      run.fallbackCallbacks++;
      id = requestAnimationFrame(loop);
    };
    run.scope.own(null, () => cancelAnimationFrame(id));
    status("Prévia ativa. Sem relógio de fonte observável, requestAnimationFrame só mede callbacks.");
    id = requestAnimationFrame(loop);
    return;
  }
  run.clockMode = "video_frame_callback";
  run.scope.own(null, () => { if (id !== null) video.cancelVideoFrameCallback(id); });
  function onFrame(_callbackClock, metadata) {
    id = null;
    if (run.scope.closed) return;
    const frame = run.timeline.step(metadata.mediaTime, metadata.presentedFrames);
    if (frame.code) {
      finish(run, frame.code, "Bloco encerrado — " + frame.code + ". Inicie outro para reiniciar o rastreador.");
      return;
    }
    try {
      if (!setDimensions(run, video.videoWidth, video.videoHeight)) {
        finish(run, "SOURCE_CHANGED", "A resolução mudou. Inicie outro bloco.");
        return;
      }
    } catch (error) {
      finish(run, "SOURCE_CHANGED", error.message, {error: true});
      return;
    }
    try {
      draw(infer(run, video, frame.index, frame.timestamp));
    } catch {
      if (run.samples.at(-1)?.frame_index !== frame.index) {
        run.samples.push(lostSample(frame.index, frame.timestamp));
        run.scores.observe(frame.index, null, "frame_lost");
      }
      finish(run, "INFERENCE_ERROR", "Falha de inferência. A câmera e o rastreador foram encerrados.", {error: true});
      return;
    }
    if (run.samples.length >= MAX_SAMPLES) {
      finish(run, "SESSION_LIMIT", "Limite de 900 amostras atingido.");
      return;
    }
    if (run.samples.length % 10 === 0) display(metrics(run.samples, run.latencies, run.timeline), run.scores);
    id = video.requestVideoFrameCallback(onFrame);
  }
  status("Câmera ativa · " + run.delegate, "success");
  id = video.requestVideoFrameCallback(onFrame);
}

async function enumerateCameras(run) {
  if (!navigator.mediaDevices?.enumerateDevices) return;
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    if (run.scope.closed) return;
    const select = el("camera-select");
    const previous = select.value;
    const rear = new Option("Preferir câmera traseira", "rear");
    const cameras = devices.filter((item) => item.kind === "videoinput")
      .map((item, i) => new Option(item.label || "Câmera " + (i + 1), "device:" + item.deviceId));
    select.replaceChildren(new Option("Câmera padrão", ""), rear, ...cameras);
    select.value = [...select.options].some((item) => item.value === previous) ? previous : "";
  } catch { /* A câmera padrão pode funcionar mesmo sem enumeração. */ }
}

async function startCamera() {
  const run = begin("camera");
  if (!run) return;
  try {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new DOMException("Câmera indisponível neste contexto.", "NotSupportedError");
    }
    status("Verificando os bytes do modelo Full float16.");
    const model = await checkedModel(el("pose-model").files[0]);
    run.scope.assertOpen();
    const selected = el("camera-select").value;
    const source = selected === "rear" ? {facingMode: {ideal: "environment"}}
      : selected.startsWith("device:") ? {deviceId: {exact: selected.slice(7)}} : {};
    status("Aguardando permissão de câmera.");
    const stream = run.scope.own(await navigator.mediaDevices.getUserMedia({
      video: {width: {ideal: 1280}, height: {ideal: 720}, ...source}, audio: false,
    }), (value) => value.getTracks().forEach((track) => track.stop()));
    run.scope.own(stream, () => { video.pause(); video.srcObject = null; });
    for (const track of stream.getTracks()) {
      track.addEventListener("ended", () => closeCurrent("CAPTURE_UNAVAILABLE", "A fonte de câmera foi encerrada."),
        {signal: run.scope.signal, once: true});
    }
    run.scope.own(setTimeout(() => {
      finish(run, "SESSION_LIMIT", "Bloco encerrado após 30 segundos de câmera.");
    }, MAX_SOURCE_MS), clearTimeout);
    video.srcObject = stream;
    await video.play();
    run.scope.assertOpen();
    status("Carregando o SDK fixado e o Pose Landmarker.");
    await createLandmarker(run, model);
    void enumerateCameras(run);
    scheduleCamera(run);
  } catch (error) {
    if (run.scope.closed) return;
    const messages = {
      NotAllowedError: "Permissão da câmera negada ou bloqueada.",
      NotFoundError: "Nenhuma câmera compatível encontrada.",
      NotReadableError: "Câmera ocupada ou indisponível.",
    };
    finish(run, "CAPTURE_UNAVAILABLE", messages[error.name] ?? error.message, {error: true});
  }
}

async function replay() {
  const run = begin("offline");
  if (!run) return;
  try {
    const manifest = el("python-reference").files[0];
    if (manifest.size > 24 * 1024 * 1024) throw new Error("Referência maior do que o limite diagnóstico.");
    const reference = JSON.parse(await manifest.text());
    const frames = referenceFrames(reference, el("png-frames").files);
    setDimensions(run, reference.header.width, reference.header.height);
    run.sourceHash = reference.header.source_sha256;
    const model = await checkedModel(el("pose-model").files[0]);
    run.scope.assertOpen();
    status("Carregando o SDK fixado e o Pose Landmarker.");
    await createLandmarker(run, model);

    const canvas = document.createElement("canvas");
    canvas.width = run.width;
    canvas.height = run.height;
    const ctx = canvas.getContext("2d", {willReadFrequently: true, colorSpace: "srgb"});
    for (const frame of frames) {
      const [width, height] = await pngDimensions(frame.file);
      run.scope.assertOpen();
      if (width !== run.width || height !== run.height) throw new Error("Dimensões do cabeçalho PNG divergentes.");
      const bitmap = await createImageBitmap(frame.file, {colorSpaceConversion: "none", premultiplyAlpha: "none"});
      try {
        run.scope.assertOpen();
        if (bitmap.width !== run.width || bitmap.height !== run.height) throw new Error("Dimensões do PNG divergentes.");
        ctx.globalCompositeOperation = "copy";
        ctx.drawImage(bitmap, 0, 0);
      } finally {
        bitmap.close();
      }
      const rgbHash = await sha256(packedRgb(ctx.getImageData(0, 0, run.width, run.height).data));
      run.scope.assertOpen();
      if (rgbHash !== frame.expectedHash) throw new Error("RGB diverge da referência no frame " + frame.index + ".");
      infer(run, canvas, frame.index, frame.pts, rgbHash);
      status("Ensaio " + run.delegate + " · " + run.samples.length + "/" + frames.length + " frames.");
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    finish(run, "COMPLETE", "Ensaio offline concluído · " + run.delegate + ".");
  } catch (error) {
    if (run.scope.closed) return;
    finish(run, "REPLAY_ERROR", error.message, {error: true, keepSamples: false});
  }
}

function download(name, payload) {
  if (!payload) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = name + "-" + Date.now() + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

for (const id of ["pose-model", "python-reference", "png-frames"]) el(id).addEventListener("change", buttons);
el("btn-start").addEventListener("click", startCamera);
el("btn-offline").addEventListener("click", replay);
el("btn-stop").addEventListener("click", () => closeCurrent("USER_STOP", "Sessão encerrada."));
el("btn-export").addEventListener("click", () => download("en01-live-pose", last?.record));
el("btn-diagnostics").addEventListener("click", () => download("en01-diagnostics", last?.diagnostic));
el("camera-select").addEventListener("change", () => closeCurrent("SOURCE_CHANGED", "Câmera trocada. Inicie outro bloco."));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) closeCurrent("SOURCE_CHANGED", "Aba em segundo plano. Inicie outro bloco ao retornar.");
});
const orientationChanged = () => closeCurrent("SOURCE_CHANGED", "Orientação mudou. Inicie outro bloco.");
screen.orientation?.addEventListener("change", orientationChanged);
window.addEventListener("orientationchange", orientationChanged);
window.addEventListener("pagehide", () => closeCurrent("PAGE_EXIT", "Página encerrada."));
buttons();
