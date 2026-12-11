// Loads the bundled Pyodide (no CDN), mounts persistent storage, then starts the page.
(async () => {
  const msg = t => { const e = document.getElementById("bootmsg"); if (e) e.textContent = t; };
  try {
    try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); } catch (e) {}
    const { loadPyodide } = await import("./pyodide/pyodide.mjs");
    const py = await loadPyodide({ indexURL: "./pyodide/" });
    msg("Loading memory engine…");
    await py.loadPackage(["cryptography", "sqlite3", "hashlib", "openssl"]);
    py.FS.mkdirTree("/app");
    py.FS.mkdirTree("/data");
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
    await new Promise((res, rej) => py.FS.syncfs(true, e => e ? rej(e) : res()));
    const files = await (await fetch("py/files.json")).json();
    for (const f of files) py.FS.writeFile("/app/" + f, new Uint8Array(await (await fetch("py/" + f)).arrayBuffer()));
    py.runPython("import sys; sys.path.insert(0,'/app')\nimport android_main\nandroid_main.init('/data')");
    const handle = py.globals.get("android_main").handle;
    let pending = false;
    const flush = () => { if (pending) return; pending = true;
      setTimeout(() => { pending = false; py.FS.syncfs(false, () => {}); }, 150); };
    window.Android = { call(path, body) { const r = handle(path, body); flush(); return r; } };
    window.addEventListener("pagehide", () => py.FS.syncfs(false, () => {}));
    document.addEventListener("visibilitychange", () => { if (document.hidden) py.FS.syncfs(false, () => {}); });
    window.__ready = true;
    const s = document.createElement("script"); s.src = "app.js";
    s.onload = () => document.getElementById("boot").remove();
    document.body.appendChild(s);
  } catch (e) {
    msg("Could not start: " + (e && e.message ? e.message : e));
  }
})();
