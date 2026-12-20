"""The web page the phone opens after scanning the QR code. Kept inline so packaging stays simple."""

PHONE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#FFF8EE">
<title>ShutterShuttle</title>
<link rel="icon" href="/logo.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<style>
  :root { --bg:#FFF8EE; --card:#fff; --ink:#1F2937; --muted:#6B7280; --accent:#F59E0B; --ok:#16A34A; --bad:#DC2626; --track:#F3E8D6; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--ink);
         padding:28px 18px calc(28px + env(safe-area-inset-bottom)); max-width:560px; margin-inline:auto; }
  h1 { font-size:30px; margin:0; letter-spacing:-.5px; display:flex; align-items:center; gap:12px; }
  h1 .logo { width:48px; height:48px; border-radius:12px; }
  .sub { color:var(--muted); margin:6px 0 26px; font-size:16px; }
  .sub b { color:var(--ink); }
  .pick { display:block; width:100%; padding:22px; border-radius:20px; background:var(--accent); color:#1c1917; font-size:21px;
          font-weight:700; text-align:center; box-shadow:0 6px 0 #D97706; cursor:pointer; user-select:none; -webkit-user-select:none; }
  .pick:active { transform:translateY(4px); box-shadow:0 2px 0 #D97706; }
  .pick input { display:none; }
  .summary { margin:22px 2px 8px; font-weight:600; min-height:1.3em; }
  .overall { height:10px; background:var(--track); border-radius:5px; overflow:hidden; display:none; }
  .overall > i { display:block; height:100%; width:0; background:var(--accent); transition:width .2s; }
  .retry { display:none; margin-top:14px; width:100%; padding:14px; border-radius:14px; border:2px solid var(--bad);
           background:#fff; color:var(--bad); font-size:16px; font-weight:600; }
  ul { list-style:none; padding:0; margin:18px 0 0; }
  li { background:var(--card); border-radius:14px; padding:11px 14px; margin-bottom:8px; box-shadow:0 1px 2px rgba(0,0,0,.06); }
  .row { display:flex; justify-content:space-between; gap:10px; font-size:14px; }
  .name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .state { color:var(--muted); white-space:nowrap; }
  .bar { height:5px; background:var(--track); border-radius:3px; margin-top:8px; overflow:hidden; }
  .bar > i { display:block; height:100%; width:0; background:var(--accent); transition:width .15s; }
  li.ok .bar > i { background:var(--ok); } li.ok .state { color:var(--ok); }
  li.bad .bar > i { background:var(--bad); } li.bad .state { color:var(--bad); }
  .tip { color:var(--muted); font-size:13px; margin-top:26px; line-height:1.45; }
</style>
</head>
<body>
  <h1><img src="/logo.png" alt="" class="logo">ShutterShuttle</h1>
  <p class="sub">Shuttling photos to <b>{{PC_NAME}}</b></p>

  <label class="pick">📸 Choose photos &amp; videos
    <input id="files" type="file" multiple accept="image/*,video/*">
  </label>

  <div class="summary" id="summary"></div>
  <div class="overall" id="overall"><i></i></div>
  <button class="retry" id="retry">Retry failed</button>
  <ul id="list"></ul>

  <p class="tip">Keep this page open and your screen on until everything shows ✓.
     Photos you've already sent are skipped automatically.</p>

<script>
const key = new URLSearchParams(location.search).get("k") || "";
const $ = id => document.getElementById(id);
const input = $("files"), list = $("list"), summary = $("summary"), overall = $("overall"), retryBtn = $("retry");
let failed = [], active = 0, totals = { bytes: 0, sent: 0, ok: 0, dup: 0, bad: 0, count: 0 };

const fmt = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(0) + " KB" : n < 1073741824 ? (n / 1048576).toFixed(1) + " MB" : (n / 1073741824).toFixed(2) + " GB";

input.addEventListener("change", () => {
  const files = [...input.files];
  input.value = "";
  if (files.length) run(files.map(file => ({ file, li: addRow(file) })));
});

retryBtn.addEventListener("click", () => {
  const jobs = failed; failed = [];
  retryBtn.style.display = "none";
  totals.bad -= jobs.length;
  jobs.forEach(j => { j.li.className = ""; setRow(j.li, 0, "waiting"); });
  run(jobs, true);
});

function addRow(file) {
  const li = document.createElement("li");
  li.innerHTML = '<div class="row"><span class="name"></span><span class="state">waiting</span></div><div class="bar"><i></i></div>';
  li.querySelector(".name").textContent = file.name;
  list.prepend(li);
  return li;
}
function setRow(li, pct, text) {
  li.querySelector(".bar > i").style.width = pct + "%";
  li.querySelector(".state").textContent = text;
}
function refresh() {
  const done = totals.ok + totals.dup + totals.bad;
  overall.style.display = totals.count ? "block" : "none";
  overall.firstChild.style.width = (totals.bytes ? 100 * totals.sent / totals.bytes : 0) + "%";
  if (done < totals.count) {
    summary.textContent = `Sending ${done + 1} of ${totals.count}…`;
  } else if (totals.count) {
    const parts = [`✓ ${totals.ok} sent`];
    if (totals.dup) parts.push(`${totals.dup} already there`);
    if (totals.bad) parts.push(`${totals.bad} failed`);
    summary.textContent = parts.join(" · ");
  }
}

async function keepAwake() {
  try { return await navigator.wakeLock?.request("screen"); } catch { return null; }
}

async function run(jobs, isRetry = false) {
  if (active === 0 && !isRetry) totals = { bytes: 0, sent: 0, ok: 0, dup: 0, bad: 0, count: 0 };
  if (!isRetry) { totals.count += jobs.length; jobs.forEach(j => totals.bytes += j.file.size); }
  else { jobs.forEach(j => totals.sent -= j.file.size); }
  active++;
  refresh();
  const lock = await keepAwake();
  let next = 0;
  const worker = async () => { while (next < jobs.length) await send(jobs[next++]); };
  await Promise.all([worker(), worker()]);
  active--;
  try { await lock?.release(); } catch {}
  if (failed.length && active === 0) retryBtn.style.display = "block";
  refresh();
}

function send(job) {
  const { file, li } = job;
  return new Promise(resolve => {
    let counted = 0;
    const xhr = new XMLHttpRequest();
    const qs = new URLSearchParams({ k: key, name: file.name, mtime: String(file.lastModified || 0) });
    xhr.open("POST", "/upload?" + qs);
    xhr.upload.onprogress = e => {
      if (!e.lengthComputable) return;
      totals.sent += e.loaded - counted; counted = e.loaded;
      setRow(li, Math.round(100 * e.loaded / e.total), Math.round(100 * e.loaded / e.total) + "%");
      refresh();
    };
    const fail = msg => {
      totals.sent += file.size - counted;
      totals.bad++; failed.push(job);
      li.className = "bad"; setRow(li, 100, msg);
      refresh(); resolve();
    };
    xhr.onload = () => {
      let res = {};
      try { res = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status !== 200) return fail(res.error || "failed (" + xhr.status + ")");
      totals.sent += file.size - counted;
      if (res.status === "duplicate") { totals.dup++; li.className = "ok"; setRow(li, 100, "already there"); }
      else { totals.ok++; li.className = "ok"; setRow(li, 100, "✓ " + fmt(file.size)); }
      refresh(); resolve();
    };
    xhr.onerror = () => fail("connection lost");
    xhr.ontimeout = () => fail("timed out");
    setRow(li, 0, "0%");
    xhr.send(file);
  });
}
</script>
</body>
</html>
"""
