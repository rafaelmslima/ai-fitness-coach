// Bancada local. Usa Chromium instalado e o protocolo DevTools apenas para automação dos testes.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {createServer} from "node:http";
import {mkdtemp, mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import {dirname, join, relative, resolve, sep} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as pause} from "node:timers/promises";
import {SDK_VERSION} from "../app/camera_protocol.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const [mode, chrome, model, out, sdkDir, reference, pngDir, delegate = "CPU"] = process.argv.slice(2);
if (!["smoke", "replay"].includes(mode) || !chrome || !model || !out
    || (mode === "replay" && (!sdkDir || !reference || !pngDir || !["CPU", "GPU"].includes(delegate)))) {
  throw new Error("Uso: node scripts/en01_browser.mjs smoke <chromium> <task> <.local/saída> | replay <chromium> <task> <.local/saída> <sdk-dir> <python.json> <png-dir> [CPU|GPU]");
}
const output = resolve(out);
assert.ok(relative(root, output).startsWith(".local" + sep), "Escolha uma pasta nova em .local/.");
const synthetic = mode === "smoke";
const sdk = sdkDir && resolve(sdkDir);
if (!synthetic) {
  const manifest = JSON.parse(await readFile(join(sdk, "package.json"), "utf8"));
  assert.equal(manifest.name, "@mediapipe/tasks-vision");
  assert.equal(manifest.version, SDK_VERSION);
}

await mkdir(output, {recursive: false});
const profile = await mkdtemp(join(output, "chrome-"));

const mockBundle = `
export const FilesetResolver = {
  async forVisionTasks(root) {
    return {wasmLoaderPath: root + "/vision_wasm_test.js", wasmBinaryPath: root + "/vision_wasm_test.wasm"};
  }
};
export const PoseLandmarker = {
  async createFromOptions(_paths, options) {
    if (options.runningMode !== "VIDEO" || options.numPoses !== 1 || options.minPosePresenceConfidence !== .5
        || !options.baseOptions.modelAssetBuffer.length) throw new Error("opções incompatíveis");
    if (globalThis.en01Control.failInit) throw new Error("falha de inicialização controlada");
    globalThis.en01Control.created++;
    return {
      detectForVideo(_input, timestamp) {
        globalThis.en01Control.timestamps.push(timestamp);
        if (globalThis.en01Control.failFrame) throw new Error("falha de frame controlada");
        return {landmarks: []};
      },
      close() { globalThis.en01Control.closed++; }
    };
  }
};`;
const appRoutes = new Set(["/camera_session.mjs", "/camera_protocol.mjs"]);
const server = createServer(async (request, response) => {
  try {
    const path = new URL(request.url, "http://localhost").pathname;
    let content, type;
    if (path === "/") {
      content = (await readFile(join(root, "app/camera_permission.html"), "utf8"))
        .replace('lang="pt-BR"', 'lang="pt-BR" data-sdk-root="/sdk/"');
      type = "text/html; charset=utf-8";
    } else if (appRoutes.has(path)) {
      content = await readFile(join(root, "app", path.slice(1)));
      type = "text/javascript; charset=utf-8";
    } else if (/^\/sdk\/(vision_bundle\.mjs|wasm\/vision_wasm_[\w-]+\.(js|wasm))$/.test(path)) {
      content = synthetic ? (path.endsWith("mjs") ? mockBundle : "synthetic")
        : await readFile(join(sdk, path.slice("/sdk/".length)));
      type = path.endsWith(".wasm") ? "application/wasm" : "text/javascript; charset=utf-8";
    } else {
      response.writeHead(404).end();
      return;
    }
    response.writeHead(200, {
      "content-type": type, "cache-control": "no-store",
      "content-security-policy": "default-src 'self'; script-src 'self' blob: 'wasm-unsafe-eval'; connect-src 'self' blob:; img-src 'self' blob:; style-src 'unsafe-inline'",
    }).end(content);
  } catch {
    response.writeHead(404).end();
  }
});

async function until(fn, description, timeout = 30_000) {
  const untilTime = Date.now() + timeout;
  while (Date.now() < untilTime) {
    const value = await fn();
    if (value) return value;
    await pause(100);
  }
  throw new Error("Tempo excedido — " + description);
}

await new Promise((ok, reject) => server.once("error", reject).listen(0, "127.0.0.1", ok));
const url = "http://127.0.0.1:" + server.address().port;
const flags = [
  "--headless=new", "--no-first-run", "--disable-background-networking", "--disable-component-update", "--no-default-browser-check",
  "--enable-unsafe-swiftshader", "--remote-debugging-port=0", "--user-data-dir=" + profile,
  ...(synthetic ? ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] : []), url,
];
const browser = spawn(resolve(chrome), flags, {windowsHide: true, stdio: ["ignore", "ignore", "pipe"]});
browser.on("error", (error) => console.error(error.message));
browser.stderr.on("data", () => {});
let socket;
try {
  const port = await until(async () => {
    if (browser.exitCode !== null) throw new Error("Chromium terminou antes da automação.");
    return (await readFile(join(profile, "DevToolsActivePort"), "utf8").catch(() => "")).split(/\r?\n/)[0];
  }, "porta DevTools");
  const target = await until(async () => {
    const response = await fetch("http://127.0.0.1:" + port + "/json/list");
    return (await response.json()).find((item) => item.url === url + "/");
  }, "página EN-01");
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((ok, reject) => {
    socket.addEventListener("open", ok, {once: true});
    socket.addEventListener("error", reject, {once: true});
  });
  let id = 0;
  const pending = new Map();
  socket.addEventListener("message", (event) => {
    const answer = JSON.parse(event.data);
    const entry = pending.get(answer.id);
    if (!entry) return;
    pending.delete(answer.id);
    clearTimeout(entry.timer);
    if (answer.error) entry.reject(new Error(answer.error.message));
    else entry.ok(answer.result);
  });
  function cdp(method, params = {}) {
    return new Promise((ok, reject) => {
      const key = ++id;
      const timer = setTimeout(() => {
        pending.delete(key);
        reject(new Error("Tempo excedido — " + method));
      }, 30_000);
      pending.set(key, {ok, reject, timer});
      socket.send(JSON.stringify({id: key, method, params}));
    });
  }
  async function evaluate(expression) {
    const reply = await cdp("Runtime.evaluate", {expression, awaitPromise: true, returnByValue: true});
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description ?? reply.exceptionDetails.text);
    return reply.result.value;
  }
  async function files(selector, paths) {
    const {root: dom} = await cdp("DOM.getDocument");
    const {nodeId} = await cdp("DOM.querySelector", {nodeId: dom.nodeId, selector});
    await cdp("DOM.setFileInputFiles", {files: paths.map((file) => resolve(file)), nodeId});
  }

  await until(() => evaluate("document.readyState === 'complete' && !!document.getElementById('btn-start')"), "interface");
  await files("#pose-model", [model]);
  await until(() => evaluate("!document.getElementById('btn-start').disabled"), "módulo e modelo selecionado");
  const click = (id) => evaluate("document.getElementById(" + JSON.stringify(id) + ").click()");
  const state = () => evaluate("document.getElementById('status').textContent");
  const matchState = (re) => until(async () => re.test(await state()), re.source);

  await evaluate(`
    globalThis.en01Files = {};
    const create = URL.createObjectURL.bind(URL);
    URL.createObjectURL = (blob) => {
      const url = create(blob);
      if (blob.type === 'application/json') en01Files[url] = blob;
      return url;
    };
    HTMLAnchorElement.prototype.click = function () { en01Files[this.download] = en01Files[this.href]; };
  `);
  const grab = (prefix) => evaluate("Object.entries(en01Files).find(([name]) => name.startsWith(" + JSON.stringify(prefix) + "))?.[1]?.text()");

  if (synthetic) {
    await evaluate(`
      globalThis.en01Control = {created: 0, closed: 0, timestamps: [], tracks: [], cancelled: 0, clock: "regular"};
      const c = en01Control;
      c.acquire = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia = async () => {throw new DOMException("denied", "NotAllowedError");};
      void 0;
    `);
    await click("btn-start");
    await matchState(/Permissão da câmera negada/);
    assert.equal(await evaluate("document.querySelector('video').srcObject"), null);

    await evaluate(`
      navigator.mediaDevices.getUserMedia = async (opts) => {
        const stream = await en01Control.acquire(opts);
        en01Control.tracks.push(...stream.getTracks());
        return stream;
      };
      en01Control.failInit = true;
    `);
    await click("btn-start");
    await matchState(/inicialização controlada/);
    assert.ok(await evaluate("en01Control.tracks.length && en01Control.tracks.every(t => t.readyState === 'ended')"));

    await evaluate(`
      en01Control.failInit = false;
      const video = document.querySelector("video");
      video.requestVideoFrameCallback = (cb) => setTimeout(() => {
        const c = en01Control;
        c.count = (c.count ?? 10) + 1;
        const duplicate = c.clock === "duplicate";
        cb(performance.now(), {mediaTime: duplicate ? 1 : c.count / 30, presentedFrames: c.count});
      }, 8);
      video.cancelVideoFrameCallback = (id) => { en01Control.cancelled++; clearTimeout(id); };
    `);
    await click("btn-start");
    await until(() => evaluate("en01Control.timestamps.length >= 3"), "frames sem pose processados");
    await click("btn-stop");
    assert.ok(await evaluate("en01Control.created === 1 && en01Control.closed === 1 && en01Control.cancelled === 1"));
    assert.ok(await evaluate("en01Control.tracks.every(t => t.readyState === 'ended') && !document.querySelector('video').srcObject"));
    assert.ok(await evaluate("!document.getElementById('btn-export').disabled"));

    await evaluate("en01Control.clock='duplicate'; en01Control.timestamps=[]");
    await click("btn-start");
    await matchState(/TIMESTAMP_ORDER/);
    assert.deepEqual(await evaluate("en01Control.timestamps"), [0]);
    assert.ok(await evaluate("en01Control.created === 2 && en01Control.closed === 2"));

    await evaluate("en01Control.clock='regular'; en01Control.failFrame = true");
    await click("btn-start");
    await matchState(/Falha de inferência/);
    assert.ok(await evaluate("en01Control.created === 3 && en01Control.closed === 3 && en01Control.tracks.every(t => t.readyState === 'ended')"));
    await evaluate("en01Control.failFrame=false");
    for (const [event, message] of [["orientationchange", /Orientação mudou/], ["pagehide", /Página encerrada/]]) {
      await click("btn-start");
      await matchState(/Câmera ativa/);
      await evaluate("window.dispatchEvent(new Event(" + JSON.stringify(event) + "))");
      await matchState(message);
      assert.ok(await evaluate("en01Control.created === en01Control.closed && en01Control.tracks.every(t => t.readyState === 'ended')"));
    }
    await click("btn-start");
    await matchState(/Câmera ativa/);
    await evaluate(`
      Object.defineProperty(document, "hidden", {configurable: true, value: true});
      document.dispatchEvent(new Event("visibilitychange"));
      delete document.hidden;
    `);
    await matchState(/segundo plano/);
    assert.ok(await evaluate("en01Control.created === en01Control.closed"));
    await evaluate("document.querySelector('video').requestVideoFrameCallback=undefined");
    await click("btn-start");
    await matchState(/requestAnimationFrame/);
    await click("btn-stop");
    assert.ok(await evaluate("document.getElementById('btn-export').disabled"));
    assert.equal(await evaluate("document.getElementById('m-cadence').textContent"), "Incompatível");
    assert.ok(await evaluate("en01Control.created === en01Control.closed && en01Control.tracks.every(t => t.readyState === 'ended')"));

    const white = createHash("sha256").update(Buffer.alloc(12, 255)).digest("hex");
    const fakeReference = (rgb) => ({
      header: {protocol: "live-pose/1", runtime: {kind: "python"}, width: 2, height: 2,
        pose_model_sha256: "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad", source_sha256: "d".repeat(64)},
      samples: [{frame_index: 0, timestamp_ms: 0, state: "no_pose", rgb_sha256: rgb}],
    });
    async function replayFixture(rgb) {
      await evaluate(`
        (async () => {
          const canvas = document.createElement("canvas");
          canvas.width = canvas.height = 2;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#fff";
          ctx.fillRect(0, 0, 2, 2);
          const png = await new Promise(resolve => canvas.toBlob(resolve));
          const file = new File([png], "0000.png", {type: "image/png"});
          const fixture = new File([${JSON.stringify(JSON.stringify(fakeReference(rgb)))}], "fake.json");
          for (const [id, value] of [["png-frames", file], ["python-reference", fixture]]) {
            const input = document.getElementById(id);
            const transfer = new DataTransfer();
            transfer.items.add(value);
            input.files = transfer.files;
            input.dispatchEvent(new Event("change"));
          }
        })()
      `);
      await click("btn-offline");
    }
    await replayFixture("e".repeat(64));
    await matchState(/RGB diverge/);
    assert.ok(await evaluate("document.getElementById('btn-export').disabled"));
    await replayFixture(white);
    await matchState(/Ensaio offline concluído/);
    await click("btn-export");
    const fixture = JSON.parse(await grab("en01-live-pose-"));
    assert.equal(fixture.samples[0].rgb_sha256, white);
    assert.equal(fixture.samples[0].state, "no_pose");
    assert.ok(await evaluate("en01Control.created === en01Control.closed"));

    console.log("Chromium sintético: permissão, falha inicial, no_pose, stop, reinício, timestamp duplicado, falha de inferência, orientação, pagehide, aba oculta, fallback e ensaio RGB passaram.");
  } else {
    await files("#python-reference", [reference]);
    const pngs = (await readdir(pngDir)).filter((name) => /^[0-9]{4}\.png$/.test(name)).sort().map((name) => join(pngDir, name));
    await files("#png-frames", pngs);
    await evaluate("document.getElementById('delegate').value=" + JSON.stringify(delegate));
    await click("btn-offline");
    await until(() => evaluate("!document.getElementById('btn-stop').disabled"), "replay iniciado");
    await until(() => evaluate("document.getElementById('btn-stop').disabled"), "replay finalizado", 180_000);
    await click("btn-diagnostics");
    const diagnostics = await grab("en01-diagnostics-");
    assert.ok(diagnostics);
    await writeFile(join(output, "diagnostics.json"), diagnostics, {flag: "wx"});
    assert.match(await state(), /Ensaio offline concluído/);
    await click("btn-export");
    const record = await grab("en01-live-pose-");
    assert.equal(JSON.parse(record).samples.length, pngs.length);
    await writeFile(join(output, "web.json"), record, {flag: "wx"});
    console.log("Chromium " + delegate + " · " + pngs.length + " frames processados.");
  }
} finally {
  socket?.close();
  browser.kill();
  server.close();
}
