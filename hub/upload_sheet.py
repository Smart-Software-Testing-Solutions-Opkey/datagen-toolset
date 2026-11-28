"""Build the 'Batch 1 Upload Sheet' artifact page from scratchpad/upload_sheet/state.json. A ready file is copied to files/ and
published beside the page; the page offers it through the downloads capability."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'generator'))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, hashlib, html, json, os, shutil, sys
SP = _KP.HUB.get("upload_sheet_dir", "")   # hub-only
ROOT = _KP.WORK
PROFILE = "https://qa1.perf-eks.opkeyone.com/studio/profile/a5aa18de-c49f-47ff-b3a2-4253f40862af/documents/all"


def mark_ready(n):
    st = json.load(open(f"{SP}/state.json"))
    for r in st["rows"]:
        if r["file_no"] == n:
            if not r.get("name"):                     # filled in once the file is written
                r["name"] = os.path.basename(glob.glob(os.path.join(ROOT, "docs", f"{n}_*"))[0])
            src = os.path.join(ROOT, "docs", r["name"])
            shutil.copy(src, os.path.join(SP, "files", r["name"]))
            r["size"] = os.path.getsize(src); r["sha256"] = hashlib.sha256(open(src, "rb").read()).hexdigest()
            r["status"] = "ready"; r["note"] = "key final, checks passed"
    json.dump(st, open(f"{SP}/state.json", "w"), indent=1)


def build():
    st = json.load(open(f"{SP}/state.json"))
    data = json.dumps(st).replace("<", "\\u003c")
    page = TEMPLATE.replace("__DATA__", data).replace("__PROFILE__", html.escape(PROFILE))
    open(f"{SP}/index.html", "w").write(page)
    return {r["name"] for r in st["rows"] if r["status"] == "ready" and r["name"]}


TEMPLATE = r'''<title>Batch 1 Upload Sheet</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* Layout: one working column - target card, then the ordered file list as a table (cards on phones) */
:root {
  --bg: #f6f7f5; --surface: #ffffff; --fg: #1d2420; --muted: #5d6862; --line: #dde2de;
  --accent: #1f6b52; --accent-fg: #ffffff; --ready: #1f6b52; --wait: #8a6a1c; --done: #4a5a8c;
  --ready-bg: #e3f1ea; --wait-bg: #f6eed9; --done-bg: #e6e9f4;
  --sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #121614; --surface: #1a201d; --fg: #e4e9e6; --muted: #9aa6a0; --line: #2c3531;
  --accent: #5cc29b; --accent-fg: #0d1210; --ready: #5cc29b; --wait: #d9b45a; --done: #9fb0e8;
  --ready-bg: #18322a; --wait-bg: #352c16; --done-bg: #20263a; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #121614; --surface: #1a201d; --fg: #e4e9e6; --muted: #9aa6a0; --line: #2c3531;
  --accent: #5cc29b; --accent-fg: #0d1210; --ready: #5cc29b; --wait: #d9b45a; --done: #9fb0e8;
  --ready-bg: #18322a; --wait-bg: #352c16; --done-bg: #20263a; color-scheme: dark }
body { background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 15px; line-height: 1.5; }
.wrap { max-width: 1080px; margin: 0 auto; padding-block: 28px 48px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); display: grid; gap: 22px; }
h1 { font-size: 1.6rem; font-weight: 600; margin: 0; text-wrap: balance; }
.sub { color: var(--muted); margin: 4px 0 0; max-width: 68ch; }
.target { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; display: grid; gap: 10px; }
.label { font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); font-weight: 600; }
.url { font-family: var(--mono); font-size: .85rem; word-break: break-all; }
.row-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.rules { margin: 0; padding-left: 1.1rem; color: var(--fg); display: grid; gap: 4px; max-width: 72ch; }
button, a.btn { font: inherit; font-size: .86rem; border-radius: 7px; padding: 6px 12px; cursor: pointer; border: 1px solid var(--line);
  background: var(--surface); color: var(--fg); text-decoration: none; }
button.primary { background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }
button:disabled { opacity: .45; cursor: not-allowed; }
button:focus-visible, a.btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tablebox { overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }
table { border-collapse: collapse; width: 100%; min-width: 760px; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: .72rem; letter-spacing: .07em; text-transform: uppercase; color: var(--muted); font-weight: 600; }
tr:last-child td { border-bottom: 0; }
td.num, td.size { font-variant-numeric: tabular-nums; white-space: nowrap; }
.fname { font-family: var(--mono); font-size: .8rem; word-break: break-all; }
.sha { font-family: var(--mono); font-size: .72rem; color: var(--muted); }
.pill { display: inline-block; font-size: .74rem; font-weight: 600; padding: 2px 9px; border-radius: 999px; white-space: nowrap; }
.pill.ready { color: var(--ready); background: var(--ready-bg); }
.pill.not_ready { color: var(--wait); background: var(--wait-bg); }
.pill.uploaded { color: var(--done); background: var(--done-bg); }
.note { color: var(--muted); font-size: .82rem; }
.foot { color: var(--muted); font-size: .82rem; }
.toast { min-height: 1.2em; font-size: .85rem; color: var(--muted); }
@media (max-width: 640px) { h1 { font-size: 1.35rem; } }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>

<div class="wrap">
  <header>
    <h1>Batch 1 Upload Sheet</h1>
    <p class="sub">Synthetic Core HR training documents for the prefill adapter. Upload each <b>ready</b> file, in order, to the Studio profile below. The sheet marks a file <b>uploaded</b> once it shows up in the RAG.</p>
  </header>

  <section class="target" aria-labelledby="t1">
    <div class="label" id="t1">Upload target (this profile only)</div>
    <div class="url" id="profile-url">__PROFILE__</div>
    <div class="row-actions">
      <a class="btn" href="__PROFILE__" target="_blank" rel="noopener">Open profile documents page</a>
      <button id="copy-url" type="button">Copy link</button>
      <span class="toast" id="toast" role="status"></span>
    </div>
    <ul class="rules">
      <li>Upload each file <b>as-is</b>: do not rename, convert or re-save it.</li>
      <li>Upload only files marked <b>ready</b>, one at a time, in the order shown.</li>
      <li>Never delete or replace a document that is already in the profile.</li>
      <li>Unzip, then upload each file as-is in the order of UPLOAD_ORDER.txt.</li>
    </ul>
  </section>

  <div class="row-actions">
    <button id="dl-all" type="button" class="primary" disabled>Download all ready files</button>
    <span class="toast" id="all-status" role="status"></span>
  </div>

  <div class="tablebox">
    <table>
      <thead><tr><th>#</th><th>File</th><th>Format</th><th>Size</th><th>Status</th><th>Download</th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>

  <p class="foot" id="foot"></p>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
<script id="state" type="application/json">__DATA__</script>
<script>
(function () {
  var st = JSON.parse(document.getElementById("state").textContent);
  var dl = null;
  var LABEL = { ready: "Ready", not_ready: "Not ready", uploaded: "Uploaded" };
  function kb(n) { return n == null ? "" : (n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.round(n / 1024) + " KB"); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function toast(t) { document.getElementById("toast").textContent = t; }
  function render() {
    var tb = document.getElementById("rows"); tb.textContent = "";
    st.rows.forEach(function (r) {
      var tr = document.createElement("tr");
      tr.appendChild(el("td", "num", String(r.order)));
      var f = el("td"); f.appendChild(el("div", "fname", r.name || ("File " + r.file_no + " (not written yet)")));
      f.appendChild(el("div", "note", r.genre));
      if (r.sha256) f.appendChild(el("div", "sha", "sha256 " + r.sha256));
      var v = el("div", "note", ""); v.id = "v-" + r.file_no; f.appendChild(v);
      tr.appendChild(f);
      tr.appendChild(el("td", null, r.format));
      tr.appendChild(el("td", "size", kb(r.size)));
      var s = el("td"); s.appendChild(el("span", "pill " + r.status, LABEL[r.status] || r.status));
      if (r.note) s.appendChild(el("div", "note", r.note)); tr.appendChild(s);
      var d = el("td"); var b = el("button", r.status === "ready" ? "primary" : null, "Download");
      b.type = "button"; b.id = "dl-" + r.file_no;
      b.disabled = !(r.status === "ready" && dl && r.name && r.asset);
      b.addEventListener("click", function () { save(r, b); });
      d.appendChild(b); tr.appendChild(d); tb.appendChild(tr);
    });
    var up = st.uploaded_before || [];
    document.getElementById("foot").textContent = "Already uploaded earlier: files " + up.join(", ") + ". Sheet updated " + st.updated + ".";
  }
  function hex(buf) { return Array.prototype.map.call(new Uint8Array(buf), function (x) { return ("0" + x.toString(16)).slice(-2); }).join(""); }
  function save(r, b) {
    if (!dl || !r.asset) return;
    b.disabled = true; toast("Fetching " + r.name + " and checking its sha256…");
    fetch(r.asset).then(function (res) {
      if (!res.ok) throw new Error("not found"); return res.arrayBuffer();
    }).then(function (buf) {
      return crypto.subtle.digest("SHA-256", buf).then(function (d) {
        if (hex(d) !== r.sha256) { var e = new Error("sha"); e.code = "sha_mismatch"; throw e; }
        document.getElementById("v-" + r.file_no).textContent = "sha verified";
        return dl.save({ filename: r.name, data: new Blob([buf], { type: r.mime || "application/octet-stream" }) });
      });
    }).then(function () { toast("Saved " + r.name + " (sha verified). Upload it as-is."); }).catch(function (e) {
      var c = e && e.code;
      toast(c === "sha_mismatch" ? "STOP: the fetched copy of " + r.name + " does not match its sha256. Do not upload it; tell the corpus owner." :
            c === "declined" ? "Download cancelled." : c === "rate_limited" ? "A save is already open. Try again in a moment." :
            "This file could not be saved here (" + (c || (e && e.message) || "error") + "). Try a desktop browser.");
    }).then(function () { b.disabled = false; });
  }
  document.getElementById("copy-url").addEventListener("click", function () {
    var t = document.getElementById("profile-url").textContent;
    try { navigator.clipboard.writeText(t).then(function () { toast("Link copied."); }, function () { sel(); }); } catch (e) { sel(); }
    function sel() { var r = document.createRange(); r.selectNodeContents(document.getElementById("profile-url")); var s = getSelection(); s.removeAllRanges(); s.addRange(r); toast("Link selected. Copy it with your keyboard."); }
  });
  function ready() { return st.rows.filter(function (r) { return r.status === "ready" && r.asset && r.name && r.sha256; }); }
  var busy = false;
  function allButton() {
    var b = document.getElementById("dl-all"), n = ready().length;
    b.textContent = "Download all ready files (" + n + ")";
    b.disabled = busy || !dl || !n || typeof JSZip === "undefined";
  }
  function allStatus(t) { document.getElementById("all-status").textContent = t; }
  function downloadAll() {
    var rows = ready(); if (!dl || !rows.length || busy) return;
    busy = true; allButton();
    var got = [], i = 0;
    function next() {
      if (i >= rows.length) return Promise.resolve();
      var r = rows[i++]; allStatus("checking " + i + " of " + rows.length + "…");
      return fetch(r.asset).then(function (res) { if (!res.ok) throw new Error("could not fetch " + r.name); return res.arrayBuffer(); })
        .then(function (buf) { return crypto.subtle.digest("SHA-256", buf).then(function (d) {
          if (hex(d) !== r.sha256) { var e = new Error(r.name); e.code = "sha_mismatch"; throw e; }
          got.push({ r: r, buf: buf }); return next(); }); });
    }
    next().then(function () {
      var z = new JSZip(), order = ["Upload order (sheet order). Upload each file as-is.", ""];
      got.forEach(function (g, k) { z.file(g.r.name, g.buf, { binary: true, compression: "STORE" }); order.push((k + 1) + ". " + g.r.name + "  sha256 " + g.r.sha256); });
      z.file("UPLOAD_ORDER.txt", order.join("\n") + "\n", { compression: "STORE" });
      return z.generateAsync({ type: "blob", compression: "STORE", mimeType: "application/zip" });
    }).then(function (blob) {
      allStatus("all " + got.length + " sha verified; saving…");
      return dl.save({ filename: "batch1_upload_files.zip", data: blob });
    }).then(function () { allStatus("all " + got.length + " sha verified; saved batch1_upload_files.zip. Unzip, then upload in UPLOAD_ORDER.txt order."); })
      .catch(function (e) {
        var c = e && e.code;
        allStatus(c === "sha_mismatch" ? "STOP: " + e.message + " does not match its sha256. Nothing was saved; do not upload; tell the corpus owner." :
                  c === "declined" ? "Download cancelled." : c === "rate_limited" ? "A save is already open. Try again in a moment." :
                  "Could not build the zip here (" + (c || (e && e.message) || "error") + "). Try a desktop browser, or use the per-file buttons.");
      }).then(function () { busy = false; allButton(); });
  }
  document.getElementById("dl-all").addEventListener("click", downloadAll);
  render(); allButton();
  if (window.claude && window.claude.use) { window.claude.use("downloads").then(function (d) { dl = d; render(); allButton(); }); }
})();
</script>
'''

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "ready":
        mark_ready(sys.argv[2])
    print(sorted(build()))
