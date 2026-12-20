"""The web page the phone opens after scanning the QR code. Kept inline so packaging stays simple.

Built for big batches: files the PC already has are skipped before uploading, only a short list of rows is
kept on screen and dropped uploads retry on their own. Files the PC shares show up in a "From your PC" grid.
On the secure (https) version of the page, iPhone Safari also allows "Save to Photos" and keeping the screen on.
"""

PHONE_PAGE = r"""<!doctype html>
<html lang="{{LANG}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#FFF3E0" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#17130F" media="(prefers-color-scheme: dark)">
<meta name="color-scheme" content="light dark">
<title>ShutterShuttle</title>
<link rel="icon" href="/logo.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="ShutterShuttle">
<style>
  :root { --bg:#FFF8EE; --card:#fff; --ink:#1F2937; --muted:#7C8190; --accent:#F59E0B; --accent-dark:#D97706;
          --deep:#EA580C; --ok:#16A34A; --bad:#DC2626; --track:#F6E7CF; --pink:#EC4899; }
  * { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  html { background:var(--bg); }
  body { margin:0 auto; max-width:560px; min-height:100vh; color:var(--ink);
         font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
         padding:22px 18px calc(30px + env(safe-area-inset-bottom));
         background:radial-gradient(120% 60% at 50% -10%, #FFE2B3 0%, rgba(255,226,179,0) 60%), var(--bg); }

  /* Header */
  header { display:flex; align-items:center; gap:14px; }
  .logo { width:56px; height:56px; border-radius:15px; box-shadow:0 6px 16px rgba(234,88,12,.25); animation:bob 3s ease-in-out infinite; }
  h1 { font-size:28px; margin:0; letter-spacing:-.6px; line-height:1.05; }
  .sub { color:var(--muted); margin:3px 0 0; font-size:15px; }
  .sub b { color:var(--ink); }
  @keyframes bob { 0%,100% { transform:translateY(0) rotate(-2deg); } 50% { transform:translateY(-5px) rotate(2deg); } }

  /* Big pick button */
  .pick { position:relative; overflow:hidden; display:flex; align-items:center; justify-content:center; gap:12px; margin-top:24px;
          padding:22px; border-radius:22px; background:linear-gradient(180deg,#FBBF24,var(--accent)); color:#1c1917;
          font-size:21px; font-weight:800; box-shadow:0 7px 0 var(--accent-dark), 0 14px 26px rgba(217,119,6,.28);
          cursor:pointer; user-select:none; -webkit-user-select:none; transition:transform .08s, box-shadow .08s; }
  .pick:active { transform:translateY(5px); box-shadow:0 2px 0 var(--accent-dark), 0 6px 12px rgba(217,119,6,.25); }
  .pick input { display:none; }
  .pick .cam { font-size:26px; display:inline-block; animation:wiggle 4s ease-in-out infinite; }
  .pick::after { content:""; position:absolute; inset:0; background:linear-gradient(100deg,transparent 30%,rgba(255,255,255,.55) 50%,transparent 70%);
                 transform:translateX(-120%); animation:shine 3.5s ease-in-out infinite; }
  .busy .pick { font-size:17px; padding:16px; }
  @keyframes wiggle { 0%,80%,100% { transform:rotate(0); } 84% { transform:rotate(-14deg); } 88% { transform:rotate(12deg); } 92% { transform:rotate(-8deg); } 96% { transform:rotate(4deg); } }
  @keyframes shine { 0%,60% { transform:translateX(-120%); } 100% { transform:translateX(120%); } }

  /* Hello card (before anything is picked) */
  .hello { margin-top:22px; display:grid; grid-template-columns:repeat(3,1fr); gap:10px; }
  .hello div { background:var(--card); border-radius:16px; padding:12px 8px; text-align:center; font-size:12.5px; color:var(--muted);
               box-shadow:0 1px 3px rgba(0,0,0,.06); }
  .hello b { display:block; font-size:22px; margin-bottom:4px; }
  .busy .hello, .done .hello { display:none; }

  /* Progress stage */
  .stage { display:none; margin-top:22px; background:var(--card); border-radius:22px; padding:18px 18px 16px;
           box-shadow:0 2px 10px rgba(0,0,0,.06); }
  .busy .stage, .done .stage, .checking .stage { display:block; }
  .headline { display:flex; justify-content:space-between; align-items:baseline; gap:10px; }
  .summary { font-weight:800; font-size:18px; }
  .pct { font-weight:900; font-size:30px; color:var(--deep); font-variant-numeric:tabular-nums; }
  .detail { color:var(--muted); font-size:13.5px; margin-top:2px; min-height:1.2em; }
  .track { position:relative; height:46px; margin:14px 4px 6px; }
  .rail { position:absolute; left:0; right:34px; top:50%; height:10px; margin-top:-5px; border-radius:5px; background:var(--track); overflow:hidden; }
  .rail > i { display:block; height:100%; width:0; border-radius:5px; transition:width .35s ease;
              background:repeating-linear-gradient(45deg,var(--accent) 0 10px,#FBBF24 10px 20px); background-size:28px 28px;
              animation:stripes .8s linear infinite; }
  .done .rail > i { animation:none; background:var(--ok); }
  @keyframes stripes { to { background-position:28px 0; } }
  .rider { position:absolute; top:50%; left:0; width:38px; height:38px; margin:-21px 0 0 -12px; transition:left .35s ease; }
  .rider img { width:100%; height:100%; border-radius:10px; box-shadow:0 4px 10px rgba(234,88,12,.3); animation:hop .6s ease-in-out infinite alternate; }
  .rider { transition:left .35s ease, opacity .4s ease, transform .4s ease; }
  .done .rider { opacity:0; transform:translateX(18px) scale(.3); }   /* the camera dives into the folder */
  .done .goal { animation:gulp .5s ease .2s; }
  @keyframes hop { from { transform:translateY(1px) rotate(-3deg); } to { transform:translateY(-4px) rotate(3deg); } }
  .goal { position:absolute; right:0; top:50%; margin-top:-17px; font-size:28px; line-height:34px; }
  .gulp { animation:gulp .35s ease; }
  @keyframes gulp { 50% { transform:scale(1.3) rotate(-6deg); } }
  .chips { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
  .chip { display:inline-flex; align-items:center; gap:6px; padding:6px 11px; border-radius:999px; font-size:13px; font-weight:700;
          background:#F0FDF4; color:var(--ok); font-variant-numeric:tabular-nums; }
  .chip.dup { background:#F3F4F6; color:var(--muted); }
  .chip.bad { background:#FEF2F2; color:var(--bad); }
  .chip[hidden] { display:none; }
  .pop { animation:pop .3s ease; }
  @keyframes pop { 50% { transform:scale(1.18); } }

  .retry { display:none; margin-top:14px; width:100%; padding:14px; border-radius:16px; border:2px solid var(--bad);
           background:var(--card); color:var(--bad); font-size:16px; font-weight:700; }

  /* Recent files */
  ul { list-style:none; padding:0; margin:16px 0 0; }
  li { display:flex; align-items:center; gap:12px; background:var(--card); border-radius:14px; padding:10px 12px; margin-bottom:8px;
       box-shadow:0 1px 2px rgba(0,0,0,.05); animation:slidein .3s ease; }
  @keyframes slidein { from { opacity:0; transform:translateY(-8px); } }
  .ico { width:34px; height:34px; flex:none; border-radius:10px; background:#FEF3C7; display:grid; place-items:center; font-size:18px; }
  li.ok .ico { background:#DCFCE7; } li.bad .ico { background:#FEE2E2; }
  .meta { flex:1; min-width:0; }
  .row { display:flex; justify-content:space-between; gap:10px; font-size:14px; }
  .name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-weight:600; }
  .state { color:var(--muted); white-space:nowrap; font-variant-numeric:tabular-nums; }
  .bar { height:5px; background:var(--track); border-radius:3px; margin-top:7px; overflow:hidden; }
  .bar > i { display:block; height:100%; width:0; background:var(--accent); transition:width .15s; }
  li.ok .bar > i { background:var(--ok); } li.ok .state { color:var(--ok); }
  li.bad .bar > i { background:var(--bad); } li.bad .state { color:var(--bad); }

  /* From your PC */
  .inbox { margin-top:22px; background:var(--card); border-radius:22px; padding:16px; box-shadow:0 2px 10px rgba(0,0,0,.06);
           border:2px solid #FBD38D; animation:dropin .5s cubic-bezier(.2,1.4,.4,1); }
  .inbox[hidden] { display:none; }
  @keyframes dropin { from { opacity:0; transform:translateY(-16px) scale(.96); } }
  .inhead { display:flex; align-items:center; justify-content:space-between; gap:10px; }
  .intitle { font-weight:800; font-size:17px; white-space:nowrap; }
  .insub { color:var(--muted); font-size:13px; margin-top:2px; }
  .saveall { flex:none; border:0; border-radius:14px; padding:10px 14px; font-size:15px; font-weight:800; color:#1c1917;
             background:linear-gradient(180deg,#FBBF24,var(--accent)); box-shadow:0 4px 0 var(--accent-dark); }
  .saveall:active { transform:translateY(3px); box-shadow:0 1px 0 var(--accent-dark); }
  .grid { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:14px; }
  .tile { position:relative; aspect-ratio:1; border-radius:14px; overflow:hidden; background:#FEF3C7; animation:popin .4s ease both; }
  @keyframes popin { from { opacity:0; transform:scale(.6) rotate(-6deg); } }
  .tile img, .tile video { width:100%; height:100%; object-fit:cover; display:block; pointer-events:none; }
  .tile .glyph { position:absolute; inset:0; display:grid; place-items:center; font-size:30px; }
  .tile .tag { position:absolute; left:6px; bottom:6px; background:rgba(0,0,0,.55); color:#fff; border-radius:8px; padding:2px 6px; font-size:11px; font-weight:700; }
  .tile .got { position:absolute; right:6px; top:6px; width:24px; height:24px; border-radius:50%; background:var(--ok); color:#fff;
               display:none; place-items:center; font-size:14px; font-weight:900; box-shadow:0 2px 6px rgba(0,0,0,.25); }
  .tile.saved .got { display:grid; animation:pop .3s ease; }
  .more { grid-column:1/-1; border:0; background:#FEF3C7; color:var(--accent-dark); border-radius:12px; padding:10px; font-weight:800; font-size:14px; }
  .intip { color:var(--muted); font-size:12.5px; margin:12px 0 0; text-align:center; line-height:1.45; }
  .viewer { position:fixed; inset:0; z-index:5; background:rgba(17,12,6,.92); display:flex; flex-direction:column; align-items:center;
            justify-content:center; gap:16px; padding:20px 16px calc(20px + env(safe-area-inset-bottom)); animation:fade .2s ease; }
  .viewer[hidden] { display:none; }
  @keyframes fade { from { opacity:0; } }
  .viewer .media { max-width:100%; max-height:68vh; border-radius:12px; animation:zoomin .3s cubic-bezier(.2,1.3,.4,1); }
  @keyframes zoomin { from { transform:scale(.85); opacity:0; } }
  .viewer .vname { color:#fff; font-weight:700; font-size:14px; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .viewer .vhint { color:#D6CFC4; font-size:13px; text-align:center; }
  .viewer .vbtns { display:flex; gap:10px; }
  .viewer button { border:0; border-radius:14px; padding:12px 20px; font-size:16px; font-weight:800; }
  .viewer .dl { background:linear-gradient(180deg,#FBBF24,var(--accent)); color:#1c1917; }
  .viewer .close { background:#3A3128; color:#fff; }

  .saveall.ready { font-size:13.5px; padding:10px 11px; background:linear-gradient(180deg,#4ADE80,var(--ok)); box-shadow:0 4px 0 #15803D; color:#fff; animation:glow 1.4s ease-in-out infinite; }
  .saveall:disabled { opacity:.75; }
  @keyframes glow { 50% { transform:scale(1.05); } }
  .cta { display:flex; align-items:center; gap:12px; margin-top:12px; padding:12px; border-radius:16px;
         background:linear-gradient(120deg,#FFF7ED,#FDF2F8); border:1.5px dashed #F9A8D4; }
  .cta[hidden] { display:none; }
  .cta div { flex:1; font-size:13px; color:var(--muted); line-height:1.35; }
  .cta b { display:block; color:var(--ink); font-size:14.5px; }
  .cta button { flex:none; border:0; border-radius:12px; padding:9px 13px; font-weight:800; font-size:14px; color:#fff; background:var(--pink); }
  .sheet { position:fixed; inset:0; z-index:6; background:rgba(17,12,6,.55); display:flex; align-items:flex-end; justify-content:center; animation:fade .2s ease; }
  .sheet[hidden] { display:none; }
  .sheet .card { width:100%; max-width:560px; background:var(--bg); border-radius:24px 24px 0 0; padding:22px 20px calc(22px + env(safe-area-inset-bottom));
                 animation:rise .35s cubic-bezier(.2,1.2,.4,1); }
  @keyframes rise { from { transform:translateY(100%); } }
  .sheet .big { font-size:40px; text-align:center; animation:bob 3s ease-in-out infinite; }
  .sheet h2 { margin:6px 0 8px; text-align:center; font-size:21px; }
  .sheet p { margin:0 0 10px; font-size:14.5px; line-height:1.45; color:#4B5060; }
  .sheet ol { margin:4px 0 12px; padding:0; list-style:none; counter-reset:step; }
  .sheet li { counter-increment:step; display:flex; align-items:center; gap:10px; background:var(--card); border-radius:12px; padding:10px 12px;
              margin-bottom:6px; font-size:15px; animation:slidein .3s ease both; }
  .sheet li:nth-child(2) { animation-delay:.08s; } .sheet li:nth-child(3) { animation-delay:.16s; }
  .sheet li::before { content:counter(step); width:24px; height:24px; flex:none; border-radius:50%; background:var(--accent); color:#1c1917;
                      display:grid; place-items:center; font-weight:900; font-size:13px; }
  .sheet .small { font-size:12.5px; color:var(--muted); text-align:center; }
  .sheet .go { width:100%; border:0; border-radius:16px; padding:15px; font-size:17px; font-weight:800; color:#1c1917;
               background:linear-gradient(180deg,#FBBF24,var(--accent)); box-shadow:0 5px 0 var(--accent-dark); }
  .sheet .later { width:100%; border:0; background:none; color:var(--muted); font-size:15px; padding:12px; margin-top:4px; }
  .mode { color:var(--muted); font-size:12.5px; text-align:center; margin-top:10px; }
  .mode[hidden] { display:none; }
  .mode a { color:var(--accent-dark); font-weight:700; text-decoration:none; }

  .sub .me { color:var(--accent-dark); font-weight:700; border-bottom:1.5px dashed #FBBF24; cursor:pointer; }
  .pin { position:relative; display:flex; gap:12px; align-items:center; margin-top:18px; padding:12px 40px 12px 14px; border-radius:16px;
         background:var(--card); box-shadow:0 1px 3px rgba(0,0,0,.06); font-size:13.5px; color:var(--muted); line-height:1.4; animation:dropin .5s ease; }
  .pin[hidden] { display:none; }
  .pin .pinico { font-size:26px; animation:wiggle 5s ease-in-out infinite; }
  .pin b { color:var(--ink); }
  .pin .x { position:absolute; right:6px; top:6px; border:0; background:none; font-size:18px; color:var(--muted); padding:6px; }
  .textbox { margin-top:14px; background:var(--card); border-radius:18px; box-shadow:0 1px 3px rgba(0,0,0,.06); overflow:hidden; }
  .textbox summary { list-style:none; padding:14px 16px; font-weight:800; font-size:15.5px; cursor:pointer; display:flex; align-items:center; gap:10px; }
  .textbox summary::-webkit-details-marker { display:none; }
  .textbox summary::after { content:"＋"; margin-left:auto; color:var(--accent-dark); transition:transform .25s; }
  .textbox[open] summary::after { transform:rotate(45deg); }
  .textbox .body { padding:0 14px 14px; animation:slidein .25s ease; }
  .textbox textarea { width:100%; min-height:84px; border:2px solid var(--track); border-radius:14px; padding:10px 12px; font:inherit; font-size:16px;
                      resize:vertical; outline:none; background:#FFFDF9; }
  .textbox textarea:focus { border-color:var(--accent); }
  .textbox button { margin-top:8px; width:100%; border:0; border-radius:14px; padding:12px; font-size:16px; font-weight:800; color:#fff;
                    background:linear-gradient(180deg,#60A5FA,#3B82F6); box-shadow:0 4px 0 #1D4ED8; }
  .textbox button:active { transform:translateY(3px); box-shadow:0 1px 0 #1D4ED8; }
  .texts { display:flex; flex-direction:column; gap:8px; margin-top:14px; }
  .note { background:#EFF6FF; border-radius:14px; padding:12px; animation:popin .4s ease both; }
  .note .t { font-size:15px; white-space:pre-wrap; word-break:break-word; display:-webkit-box; -webkit-line-clamp:5; -webkit-box-orient:vertical; overflow:hidden; }
  .note .acts { display:flex; gap:8px; margin-top:10px; }
  .note button, .note a { border:0; border-radius:10px; padding:8px 14px; font-weight:800; font-size:14px; background:#fff; color:#1D4ED8;
                          text-decoration:none; box-shadow:0 1px 2px rgba(0,0,0,.08); }

  .sharelink { display:flex; gap:12px; align-items:center; margin-top:14px; padding:12px 14px; border-radius:16px;
               background:var(--card); box-shadow:0 1px 3px rgba(0,0,0,.06); font-size:13.5px; color:var(--muted); line-height:1.4; }
  .sharelink .slico { font-size:26px; animation:bob 3.4s ease-in-out infinite; }
  .sharelink b { display:block; color:var(--ink); font-size:14.5px; }
  .sharelink .slbtns { display:flex; flex-direction:column; gap:6px; flex:none; }
  .sharelink button { border:0; border-radius:10px; padding:8px 12px; font-weight:800; font-size:13.5px; white-space:nowrap; }
  .sharelink .go { background:linear-gradient(180deg,#4ADE80,var(--ok)); color:#fff; box-shadow:0 3px 0 #15803D; }
  .sharelink .go:active { transform:translateY(2px); box-shadow:0 1px 0 #15803D; }
  .sharelink .cp { background:#FEF3C7; color:var(--accent-dark); }
  .lastsync { display:flex; gap:10px; align-items:center; margin:14px 0 12px; padding:10px 14px; border-radius:16px;
              background:var(--card); font-size:13.5px; color:var(--muted); line-height:1.4; animation:dropin .5s ease; }
  .lastsync[hidden] { display:none; }
  .lastsync b { color:var(--ink); }
  .lastsync .lsico { font-size:22px; }
  .shortcut .body { padding:0 16px 16px; font-size:13.5px; color:var(--muted); line-height:1.5; }
  .shortcut ol { margin:12px 0 0; padding:0; list-style:none; counter-reset:sc; }
  .shortcut li { counter-increment:sc; display:flex; align-items:flex-start; gap:10px; margin:0 0 10px; padding:0;
                 background:none; box-shadow:none; border-radius:0; animation:none; }
  .shortcut li::before { content:counter(sc); flex:none; width:22px; height:22px; margin-top:1px; border-radius:50%;
                         background:#F59E0B; color:#1C1917; font-weight:800; font-size:12px; display:grid; place-items:center; }
  .shortcut b { color:var(--ink); }
  .shortcut code { background:var(--track); color:var(--ink); border-radius:6px; padding:1px 5px; font-size:12.5px; white-space:nowrap; }
  .shortcut .cp { display:block; width:100%; margin:10px 0 4px; padding:11px; border:0; border-radius:12px; font-weight:800;
                  font-size:15px; background:#F59E0B; color:#1C1917; box-shadow:0 3px 0 #D97706; }
  .speedtip { color:var(--muted); font-size:12.5px; line-height:1.45; text-align:center; margin:14px 8px 4px; }
  .speedtip b { color:var(--ink); }
  .tip { color:var(--muted); font-size:13px; margin-top:24px; line-height:1.5; text-align:center; }
  #confetti { position:fixed; inset:0; pointer-events:none; width:100%; height:100%; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#17130F; --card:#231D17; --ink:#F3ECE2; --muted:#A39A8E; --track:#3A3027; --accent-dark:#F59E0B; }
    body { background:radial-gradient(120% 60% at 50% -10%, #3B2A12 0%, rgba(59,42,18,0) 60%), var(--bg); }
    .hello div, li, .stage, .inbox, .pin, .textbox, .sharelink { box-shadow:none; }
    .chip { background:#14361F; } .chip.dup { background:#2D251E; } .chip.bad { background:#3B1A1A; }
    .retry { background:var(--card); }
    .ico { background:#3A2E18; } li.ok .ico { background:#14361F; } li.bad .ico { background:#3B1A1A; }
    .inbox { border-color:#5E4B33; }
    .tile { background:#2D251E; } .more, .sharelink .cp { background:#2D251E; color:#FBBF24; }
    .cta { background:linear-gradient(120deg,#2A1F14,#2E1A26); border-color:#9D3D6B; }
    .sheet p { color:#C9C0B4; }
    .textbox textarea { background:#1B1612; color:var(--ink); }
    .note { background:#152238; } .note button, .note a { background:#1F3150; color:#93C5FD; box-shadow:none; }
    .sub .me { border-color:#B45309; }
  }
  @media (prefers-reduced-motion: reduce) { *, *::after { animation:none !important; transition:none !important; } }
</style>
</head>
<body>
  <header>
    <img src="/logo.png" alt="" class="logo">
    <div>
      <h1>ShutterShuttle</h1>
      <p class="sub">Connected to <b>{{PC_NAME}}</b> as <span class="me" id="me"></span></p>
    </div>
  </header>

  <section class="inbox" id="inbox" hidden>
    <div class="inhead">
      <div><div class="intitle">📥 From your PC</div><div class="insub" id="inSub"></div></div>
      <button class="saveall" id="saveAll">Save all</button>
    </div>
    <div class="texts" id="texts"></div>
    <div class="grid" id="grid"></div>
    <p class="intip" id="inTip">Tap a photo, then <b>tap and hold</b> it to <b>Save to Photos</b>.<br>Downloads go to the Files app.</p>
    <div class="cta" id="secureCta" hidden>
      <div><b>✨ One-tap Save to Photos</b>Switch to the secure page. It's a one-time setup.</div>
      <button id="ctaGo">Turn on</button>
    </div>
  </section>

  <div class="lastsync" id="lastSync" hidden>
    <span class="lsico">🕘</span>
    <span><b id="lsWhen"></b><br><span id="lsHow">Select everything since then, or even more: only the new ones are sent.</span></span>
  </div>

  <label class="pick"><span class="cam">📸</span><span id="pickText">Choose photos &amp; videos</span>
    <input id="files" type="file" multiple accept="image/*,video/*">
  </label>
  <p class="speedtip" id="speedTip" hidden>⚡ <b>Big batch?</b> In the photo picker, tap <b>Options</b> and pick <b>Current</b>. Your iPhone skips converting each photo, so sending starts sooner.</p>

  <details class="textbox shortcut" id="scBox" hidden>
    <summary>⚡ Send your whole library (Shortcut)</summary>
    <div class="body">
      <p>No selecting: one run of an Apple Shortcut sends up to 5,000 photos and videos you haven't sent yet, oldest first. Run it again until nothing's left. Set it up once, in about 3 minutes:</p>
      <button class="cp" id="scCopy">📋 Copy your Shortcut link</button>
      <ol>
        <li><span>Open <b>Shortcuts</b> → <b>+</b>. Add <b>Text</b> and paste your link.</span></li>
        <li><span>Add <b>Repeat</b> and set it to <b>25</b> times. Put the next steps inside it.</span></li>
        <li><span>Add <b>Get Contents of URL</b>. Tap the address, pick <b>Text</b>, then type <code>/since</code> right after it.</span></li>
        <li><span>Add <b>Get Dates from Input</b>.</span></li>
        <li><span>Add <b>Find Photos</b> → <b>Add Filter</b>: <b>Date Taken</b> · <b>is after</b> · <b>Dates</b>. Sort by <b>Date Taken</b>, <b>Oldest First</b>, turn on <b>Limit</b> and set <b>200</b>.</span></li>
        <li><span>Add <b>Repeat with Each</b>. Inside it, add <b>Get Contents of URL</b> with this address: <b>Text</b>, <code>/up?name=</code>, <b>Repeat Item</b> → <b>Name</b>, <code>.</code>, <b>Repeat Item</b> → <b>File Extension</b>, <code>&amp;taken=</code>, <b>Repeat Item</b> → <b>Date Taken</b> (tap it: <b>Custom</b> format <code>yyyy-MM-dd'T'HH:mm:ss</code>).</span></li>
        <li><span>On that step tap <b>Show More</b>: Method <b>POST</b>, Request Body <b>File</b> → <b>Repeat Item</b>.</span></li>
        <li><span>Name it <b>Send to PC</b>. Run it whenever ShutterShuttle is open on your PC.</span></li>
      </ol>
    </div>
  </details>

  <details class="textbox" id="textbox">
    <summary>💬 Send text or a link to your PC</summary>
    <div class="body">
      <textarea id="textIn" placeholder="Paste a link, an address, a note…"></textarea>
      <button id="textSend">Send to PC</button>
    </div>
  </details>

  <div class="pin" id="pin" hidden>
    <span class="pinico">📌</span>
    <span id="pinText">Add this page to your <b>Home Screen</b> so it's one tap away next time: tap <b>Share</b> → <b>Add to Home Screen</b>.</span>
    <button class="x" id="pinX" aria-label="Dismiss">✕</button>
  </div>

  <div class="sharelink" id="shareCard">
    <span class="slico">📲</span>
    <span><b>Not near the PC?</b>Text this link to yourself or someone else. It opens without scanning, on the same Wi-Fi as the PC.</span>
    <span class="slbtns"><button class="go" id="slText">💬 Text it</button><button class="cp" id="slCopy">📋 Copy link</button></span>
  </div>

  <div class="hello">
    <div><b>⚡</b>Full quality, no email</div>
    <div><b>🔁</b>Already sent? Skipped</div>
    <div><b>📥</b>Your PC can send to you too</div>
  </div>

  <section class="stage">
    <div class="headline"><div class="summary" id="summary"></div><div class="pct" id="pct"></div></div>
    <div class="detail" id="detail"></div>
    <div class="track">
      <div class="rail"><i id="fill"></i></div>
      <div class="rider" id="rider"><img src="/logo.png" alt=""></div>
      <div class="goal" id="goal">📁</div>
    </div>
    <div class="chips">
      <span class="chip" id="chipOk">✓ <span>0</span> sent</span>
      <span class="chip dup" id="chipDup" hidden>↺ <span>0</span> already there</span>
      <span class="chip bad" id="chipBad" hidden>✗ <span>0</span> failed</span>
    </div>
  </section>

  <button class="retry" id="retry">Retry failed</button>
  <ul id="list"></ul>

  <p class="tip">Keep this page open and your screen on until it says <b>Done</b>.<br>
     It's safe to re-send everything; photos already on your PC are skipped.</p>
  <p class="mode" id="modeLine" hidden></p>
  <div class="sheet" id="sheet" hidden>
    <div class="card">
      <div class="big">🔒</div>
      <h2>Switch to the secure page</h2>
      <p>Next, your iPhone will say <b>“This Connection Is Not Private”</b>. That's expected: the lock was made by your own PC, not a
         big company, so Safari doesn't recognise it. Everything stays encrypted and on your Wi-Fi.</p>
      <ol><li><span>Tap <b>Show Details</b></span></li><li><span>Tap <b>visit this website</b></span></li><li><span>Tap <b>Visit Website</b> to confirm</span></li></ol>
      <p class="small">You only do this once. After that, this page opens securely by itself.</p>
      <button class="go" id="sheetGo">Continue</button>
      <button class="later" id="sheetLater">Not now</button>
    </div>
  </div>
  <div class="viewer" id="viewer" hidden>
    <div class="vname" id="vName"></div>
    <div id="vMedia"></div>
    <div class="vhint" id="vHint"></div>
    <div class="vbtns"><button class="dl" id="vDl">⬇ Download</button><button class="close" id="vClose">Close</button></div>
  </div>
  <canvas id="confetti"></canvas>

<script>
const L = {{STRINGS}};                                            // this phone's language (empty = English)
const T = (s, v) => { let r = L[s] || s; if (v) for (const k in v) r = r.split("{" + k + "}").join(v[k]); return r; };
const params = new URLSearchParams(location.search), key = params.get("k") || "";
// ---- secure (https) mode: needed for "Save to Photos" and keeping the screen on ----
const TLS = "{{TLS}}" === "1";                                   // the PC can serve this page over https
const SECURE = location.protocol === "https:" && window.isSecureContext;
const UA = navigator.userAgent, ANDROID = /Android/i.test(UA);
const IOS = /iPhone|iPad|iPod/.test(UA) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(UA));
// Only iOS turns "share" into "Save to Photos". On Android, a plain download lands in the gallery, so we use that.
const CAN_SHARE = SECURE && IOS && !!navigator.canShare && (() => {
  try { return navigator.canShare({ files: [new File(["x"], "x.jpg", { type: "image/jpeg" })] }); } catch { return false; }
})();
const store = (area, k, v) => { try { return v === undefined ? area.getItem(k) : v === null ? area.removeItem(k) : area.setItem(k, v); } catch { return null; } };
const pageUrl = (scheme, basic) => { const u = new URL(location.href); u.protocol = scheme; u.searchParams.delete("basic"); if (basic) u.searchParams.set("basic", "1"); return u.href; };
// ---- who is this phone? A random id plus a name the PC shows next to everything it sends ----
const guessName = () => /iPad/.test(UA) ? "iPad" : /iPhone/.test(UA) ? "iPhone" : ANDROID ? T("Android phone") : T("Phone");
if (params.get("dev") && !store(localStorage, "ssDev")) {        // arrived from the basic page: keep the same identity
  store(localStorage, "ssDev", params.get("dev")); store(localStorage, "ssName", params.get("devname") || guessName());
}
if (params.has("dev")) { const u = new URL(location.href); u.searchParams.delete("dev"); u.searchParams.delete("devname"); history.replaceState(null, "", u.href); }
let devId = store(localStorage, "ssDev");
if (!devId) { devId = Math.random().toString(36).slice(2, 12); store(localStorage, "ssDev", devId); }
let devName = store(localStorage, "ssName") || guessName();
const devParams = () => ({ dev: devId, devname: devName });
function goSecure() {
  store(localStorage, "ssSecure", "1"); store(sessionStorage, "ssTried", "1");
  const u = new URL(pageUrl("https:")); u.searchParams.set("dev", devId); u.searchParams.set("devname", devName);
  location.href = u.href;
}
if (TLS && IOS && location.protocol === "http:") {
  if (params.get("basic") === "1") store(localStorage, "ssSecure", null);
  // Chose secure before on this phone? Go straight there (once per visit, so "Go Back" can't loop).
  else if (store(localStorage, "ssSecure") === "1" && !store(sessionStorage, "ssTried")) { store(sessionStorage, "ssTried", "1"); location.replace(pageUrl("https:")); }
}
// Up to 6 files at a time (the browser's limit per site), but only 3 big videos at once.
const MAX_PARALLEL = 6, MAX_BIG = 3, BIG = 20 * 1048576, MAX_TRIES = 4, KEEP_DONE_ROWS = 25, CHECK_CHUNK = 400;
const $ = id => document.getElementById(id);
if (IOS) { $("speedTip").hidden = false; $("scBox").hidden = false; }
// The Shortcut's own link: this phone's id and name are part of it, so the PC knows how far this phone has got.
const shortcutUrl = () => "http://" + location.host + "/sc/" + encodeURIComponent(key) + "/" + encodeURIComponent(devId) + "/" + encodeURIComponent(devName);
$("scCopy").onclick = () => copyText(shortcutUrl()).then(() => {
  const b = $("scCopy"); b.textContent = T("Copied ✓"); bump(b); setTimeout(() => { b.textContent = T("📋 Copy your Shortcut link"); }, 1500);
});
if (ANDROID) $("inTip").innerHTML = T("Tap a photo, then <b>⬇ Download</b>. Downloads show up in your gallery, in the <b>Download</b> folder.");
const input = $("files"), list = $("list"), summary = $("summary"), detail = $("detail"), pctEl = $("pct"),
      fill = $("fill"), rider = $("rider"), goal = $("goal"), retryBtn = $("retry"), pickText = $("pickText");
const chips = { ok: $("chipOk"), dup: $("chipDup"), bad: $("chipBad") };
const fresh = () => ({ count: 0, bytes: 0, sent: 0, up: 0, ok: 0, dup: 0, bad: 0, started: performance.now() });
let stats = fresh(), queue = [], running = 0, runningBig = 0, failed = [], doneRows = [], frame = 0, wakeLock = null, waking = false;
let shown = { ok: -1, dup: -1, bad: -1 }, celebrated = true, checking = false;

// ---- "new since last sync": remember when this phone last sent photos, so a big re-selection only sends what's new ----
const LANG = document.documentElement.lang || undefined;
function showLastSync() {
  let last = null;
  try { last = JSON.parse(store(localStorage, "ssLastSync") || "null"); } catch {}
  if (!last || !last.t) return;
  const when = new Date(last.t), today = new Date(), yest = new Date(Date.now() - 864e5);
  const time = when.toLocaleTimeString(LANG, { hour: "numeric", minute: "2-digit" });
  const day = when.toDateString() === today.toDateString() ? T("today at {time}", { time })
    : when.toDateString() === yest.toDateString() ? T("yesterday at {time}", { time })
    : when.toLocaleDateString(LANG, { weekday: "short", month: "short", day: "numeric" }) + " · " + time;
  $("lsWhen").textContent = T("Last sync: {when}", { when: day });
  $("lastSync").hidden = false;
}
function rememberSync() {
  if (stats.ok > 0) store(localStorage, "ssLastSync", JSON.stringify({ t: Date.now(), n: stats.ok }));
  showLastSync();
}

const num = n => n.toLocaleString();
const fmt = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(0) + " KB" : n < 1073741824 ? (n / 1048576).toFixed(1) + " MB" : (n / 1073741824).toFixed(2) + " GB";
const idle = () => running === 0 && queue.length === 0;
const icon = f => (f.type || "").startsWith("video") ? "🎬" : "🖼️";
const setMode = m => { document.body.className = m; };

input.addEventListener("click", () => {
  if (!idle()) return;
  setMode("checking");
  summary.textContent = T("Opening your photos…");
  detail.textContent = T("Big selections can take your phone a moment to prepare.");
  pctEl.textContent = "";
});
input.addEventListener("cancel", () => { if (idle()) { setMode(stats.count ? "done" : ""); render(); } });

input.addEventListener("change", async () => {
  const files = [...input.files];
  input.value = "";
  if (!files.length) { if (idle()) setMode(stats.count ? "done" : ""); return; }
  if (idle()) { stats = fresh(); shown = { ok: -1, dup: -1, bad: -1 }; doneRows.forEach(li => li.remove()); doneRows = []; }
  celebrated = false;
  checking = true;
  setMode("checking");
  summary.textContent = T("Checking {n} files…", { n: num(files.length) });
  detail.textContent = T("Seeing which ones your PC already has.");
  pctEl.textContent = "";
  const have = await alreadyOnPC(files);
  checking = false;
  files.forEach((file, i) => {
    stats.count++; stats.bytes += file.size;
    if (have.has(i)) { stats.dup++; stats.sent += file.size; }
    else queue.push({ file, tries: 0, li: null });
  });
  pump();
  render();
});

retryBtn.addEventListener("click", () => {
  const jobs = failed; failed = [];
  jobs.forEach(j => { stats.bad--; stats.sent -= j.file.size; j.tries = 0; j.li.className = ""; setRow(j.li, 0, T("waiting")); });
  celebrated = false;
  queue.push(...jobs);
  pump();
  render();
});

window.addEventListener("beforeunload", e => { if (!idle()) { e.preventDefault(); e.returnValue = ""; } });
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !idle()) keepAwake(); });

// Ask the PC which files it already has (same name and size) so they never get uploaded again.
async function alreadyOnPC(files) {
  const have = new Set();
  for (let start = 0; start < files.length; start += CHECK_CHUNK) {
    const part = files.slice(start, start + CHECK_CHUNK);
    try {
      const r = await fetch("/check?k=" + encodeURIComponent(key), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files: part.map(f => ({ name: f.name, size: f.size })) }),
      });
      if (r.ok) (await r.json()).have.forEach(i => have.add(start + i));
    } catch {}
  }
  return have;
}

function pump() {
  while (running < MAX_PARALLEL && queue.length) {
    // Next file that fits: small photos keep flowing while big videos take their slots.
    let i = runningBig < MAX_BIG ? 0 : queue.findIndex(j => j.file.size < BIG);
    if (i < 0) break;
    const job = queue.splice(i, 1)[0], big = job.file.size >= BIG;
    running++; if (big) runningBig++;
    send(job).then(() => { running--; if (big) runningBig--; pump(); });
  }
  if (idle()) { wakeLock?.release().catch(() => {}); wakeLock = null; }
  else keepAwake();
  render();
}

async function keepAwake() {
  if (wakeLock || waking || !navigator.wakeLock) return;
  waking = true;
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", () => { wakeLock = null; });
  } catch {}
  waking = false;
}

function addRow(file) {
  const li = document.createElement("li");
  li.innerHTML = '<div class="ico"></div><div class="meta"><div class="row"><span class="name"></span>' +
                 '<span class="state"></span></div><div class="bar"><i></i></div></div>';
  li.querySelector(".state").textContent = T("waiting");
  li.querySelector(".ico").textContent = icon(file);
  li.querySelector(".name").textContent = file.name;
  list.prepend(li);
  return li;
}
function setRow(li, pct, text) {
  li.querySelector(".bar > i").style.width = pct + "%";
  li.querySelector(".state").textContent = text;
}
function retire(li) {  // only the most recent finished rows stay on screen, so huge batches stay fast
  doneRows.push(li);
  while (doneRows.length > KEEP_DONE_ROWS) doneRows.shift().remove();
}
function bump(el) { el.classList.remove("pop"); void el.offsetWidth; el.classList.add("pop"); }

function render() {
  if (!frame) frame = requestAnimationFrame(() => { frame = 0; draw(); });
}
function draw() {
  if (checking) return;
  if (!stats.count) { setMode(""); return; }
  const busy = !idle();
  setMode(busy ? "busy" : "done");
  pickText.textContent = busy ? T("Add more photos") : T("Send more photos");
  const done = stats.ok + stats.dup + stats.bad;
  const pct = stats.bytes ? Math.min(100, 100 * stats.sent / stats.bytes) : 100;
  fill.style.width = pct + "%";
  rider.style.left = `calc((100% - 34px) * ${pct / 100})`;
  pctEl.textContent = Math.floor(pct) + "%";

  for (const k of ["ok", "dup", "bad"]) {
    if (stats[k] !== shown[k]) {
      if (k === "ok" && shown.ok >= 0 && stats.ok > shown.ok) { bump(goal); goal.classList.add("gulp"); setTimeout(() => goal.classList.remove("gulp"), 360); }
      shown[k] = stats[k];
      chips[k].querySelector("span").textContent = num(stats[k]);
      bump(chips[k]);
    }
    chips[k].hidden = k === "ok" ? !stats.ok && stats.dup > 0 : !stats[k];
  }
  retryBtn.style.display = !busy && failed.length ? "block" : "none";

  if (busy) {
    const newOnes = stats.count - stats.dup;
    summary.textContent = stats.dup
      ? T("Sending the {n} new ones · {done} / {n}", { n: num(newOnes), done: num(stats.ok + stats.bad) })
      : T("Sending {done} / {count}", { done: num(done), count: num(stats.count) });
    let text = T("{sent} of {total}", { sent: fmt(stats.sent), total: fmt(stats.bytes) });
    if (stats.dup) text = T("{n} already on your PC", { n: num(stats.dup) }) + " · " + text;
    const secs = (performance.now() - stats.started) / 1000, rate = stats.up / secs;
    if (secs > 4 && rate > 0) {
      const left = (stats.bytes - stats.sent) / rate;
      text += left < 60 ? T(" · under a minute left") : T(" · about {n} min left", { n: Math.round(left / 60) });
    }
    detail.textContent = text;
  } else {
    const allThere = !stats.ok && !stats.bad;
    summary.textContent = stats.bad ? T("Almost there!") : allThere ? T("Done! Already all there 👌") : T("Done! 🎉");
    detail.textContent = stats.bad ? T("Some didn't make it. Tap Retry failed.")
      : allThere ? T("Your PC already had every one of these.")
      : T("{size} landed safely on your PC", { size: fmt(stats.up) }) + (stats.dup ? T(" · {n} were already there", { n: num(stats.dup) }) : "");
    if (!celebrated) { celebrated = true; rememberSync(); if (!stats.bad) confetti(); }
  }
}

function send(job) {
  const { file } = job;
  if (!job.li) job.li = addRow(file);
  job.li.className = "";
  return new Promise(resolve => {
    let counted = 0;
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/upload?" + new URLSearchParams({ k: key, name: file.name, mtime: String(file.lastModified || 0), ...devParams() }));
    xhr.upload.onprogress = e => {
      if (!e.lengthComputable) return;
      stats.sent += e.loaded - counted; stats.up += e.loaded - counted; counted = e.loaded;
      const pct = Math.round(100 * e.loaded / e.total);
      setRow(job.li, pct, pct + "%");
      render();
    };
    const finish = (text, isDup) => {
      stats.sent += file.size - counted;
      isDup ? stats.dup++ : stats.ok++;
      job.li.className = "ok"; job.li.querySelector(".ico").textContent = isDup ? "↺" : "✅";
      setRow(job.li, 100, text);
      retire(job.li); render(); resolve();
    };
    const fail = (msg, retryable) => {
      stats.sent -= counted; stats.up -= counted;
      if (retryable && ++job.tries < MAX_TRIES) {  // Wi-Fi hiccup: wait a little and try again
        setRow(job.li, 0, T("retrying ({n})…", { n: job.tries }));
        render();
        setTimeout(() => { queue.unshift(job); resolve(); }, 1500 * job.tries);
        return;
      }
      stats.sent += file.size; stats.bad++; failed.push(job);
      job.li.className = "bad"; job.li.querySelector(".ico").textContent = "⚠️";
      setRow(job.li, 100, msg);
      render(); resolve();
    };
    xhr.onload = () => {
      let res = {};
      try { res = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status === 200) return finish(res.status === "duplicate" ? T("already on PC") : "✓ " + fmt(file.size), res.status === "duplicate");
      fail(res.error || T("failed ({status})", { status: xhr.status }), xhr.status >= 500 && xhr.status !== 507);
    };
    xhr.onerror = () => fail(T("connection lost"), true);
    xhr.ontimeout = () => fail(T("timed out"), true);
    setRow(job.li, 0, "0%");
    xhr.send(file);
  });
}

// ---- From your PC: files the desktop app shares show up here ------------------------------
const inbox = $("inbox"), grid = $("grid"), inSub = $("inSub"), viewer = $("viewer"), vMedia = $("vMedia");
const PAGE = 60;                         // tiles drawn at a time; "Show more" adds the next batch
let outItems = [], outTexts = [], notes = new Map(), tiles = new Map(), saved = new Set(), showing = PAGE, polling = true, viewing = null;
const fileUrl = (it, dl) => `/get/${encodeURIComponent(it.id)}?k=${encodeURIComponent(key)}` +
  (dl ? "&dl=1&" + new URLSearchParams(devParams()) : "");
const kindOf = it => it.type.startsWith("image/") ? "image" : it.type.startsWith("video/") ? "video" : "file";

async function pollOutbox() {
  if (!polling) return;
  if (document.visibilityState === "visible") {
    try {
      const r = await fetch("/outbox?k=" + encodeURIComponent(key), { cache: "no-store" });
      if (r.status === 403) polling = false;
      else if (r.ok) showOutbox((await r.json()).items);
    } catch {}
  }
  setTimeout(pollOutbox, 3000);
}

function showOutbox(all) {
  const before = outItems.length + outTexts.length;
  const items = all.filter(it => it.kind !== "text");
  outItems = items; outTexts = all.filter(it => it.kind === "text");
  showTexts(outTexts);
  inbox.hidden = !all.length;
  $("saveAll").hidden = !items.length;
  const bytes = items.reduce((n, it) => n + it.size, 0), bits = [];
  if (items.length) bits.push(T(items.length === 1 ? "{n} file" : "{n} files", { n: num(items.length) }) + " · " + fmt(bytes));
  if (outTexts.length) bits.push(T(outTexts.length === 1 ? "{n} note" : "{n} notes", { n: outTexts.length }));
  inSub.textContent = bits.join(" · ");
  if (all.length > before && before) bump(inSub);
  if (!items.length) { tiles.forEach(t => t.remove()); tiles.clear(); grid.querySelector(".more")?.remove(); return; }
  const ids = new Set(items.map(it => it.id));
  for (const [id, t] of tiles) if (!ids.has(id)) { t.remove(); tiles.delete(id); }
  items.slice(0, showing).forEach((it, i) => { if (!tiles.has(it.id)) addTile(it, i); });
  let more = grid.querySelector(".more");
  if (items.length > showing) {
    if (!more) { more = document.createElement("button"); more.className = "more"; more.onclick = () => { showing += PAGE; showOutbox(outItems); }; }
    more.textContent = T("Show {n} more", { n: num(Math.min(PAGE, items.length - showing)) });
    grid.append(more);
  } else if (more) more.remove();
}

// Text and links the PC sent
const isLink = t => /^https?:\/\/\S+$/i.test(t.trim());
function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const ta = document.createElement("textarea");          // works on the plain page too
  ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
  document.body.append(ta); ta.select(); ta.setSelectionRange(0, text.length);
  document.execCommand("copy"); ta.remove();
  return Promise.resolve();
}
function showTexts(list) {
  const ids = new Set(list.map(it => it.id));
  for (const [id, el] of notes) if (!ids.has(id)) { el.remove(); notes.delete(id); }
  for (const it of list) {
    if (notes.has(it.id)) continue;
    const el = document.createElement("div");
    el.className = "note";
    el.innerHTML = '<div class="t"></div><div class="acts"><button></button></div>';
    el.querySelector(".t").textContent = it.text;
    const btn = el.querySelector("button");
    btn.textContent = T("📋 Copy");
    btn.onclick = () => copyText(it.text).then(() => { btn.textContent = T("Copied ✓"); bump(btn); setTimeout(() => { btn.textContent = T("📋 Copy"); }, 1500); });
    if (isLink(it.text)) {
      const a = document.createElement("a");
      a.textContent = T("🔗 Open"); a.href = it.text.trim(); a.target = "_blank"; a.rel = "noopener";
      el.querySelector(".acts").append(a);
    }
    notes.set(it.id, el);
    $("texts").prepend(el);
  }
}

function addTile(it, i) {
  const t = document.createElement("div");
  t.className = "tile" + (saved.has(it.id) ? " saved" : "");
  t.style.animationDelay = Math.min(i % PAGE, 12) * 40 + "ms";
  const kind = kindOf(it);
  if (kind === "image") t.innerHTML = `<img loading="lazy" decoding="async" alt="">`, t.firstChild.src = fileUrl(it);
  else if (kind === "video") t.innerHTML = `<video muted playsinline preload="metadata"></video><span class="tag">🎬 ${fmt(it.size)}</span>`, t.firstChild.src = fileUrl(it) + "#t=0.1";
  else t.innerHTML = `<div class="glyph">📄</div><span class="tag"></span>`, t.querySelector(".tag").textContent = it.name;
  t.insertAdjacentHTML("beforeend", '<span class="got">✓</span>');
  t.onclick = () => openViewer(it);
  tiles.set(it.id, t);
  grid.insertBefore(t, grid.querySelector(".more"));
}

function markSaved(it) { saved.add(it.id); tiles.get(it.id)?.classList.add("saved"); }

// Files fetched into memory so the share sheet can open instantly on the next tap (iOS needs a fresh tap).
const fileCache = new Map(), fetching = new Map();
function getFile(it, onProgress) {
  if (fileCache.has(it.id)) return Promise.resolve(fileCache.get(it.id));
  if (fetching.has(it.id)) return fetching.get(it.id);
  const job = new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("GET", fileUrl(it)); xhr.responseType = "blob";
    xhr.onprogress = e => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => xhr.status === 200 ? resolve(new File([xhr.response], it.name, { type: it.type })) : reject(new Error("HTTP " + xhr.status));
    xhr.onerror = () => reject(new Error("connection lost"));
    xhr.send();
  }).then(f => { fileCache.set(it.id, f); fetching.delete(it.id); return f; },
          e => { fetching.delete(it.id); throw e; });
  fetching.set(it.id, job);
  return job;
}
// Hand files to the iOS share sheet ("Save Image" / "Save Video" puts them in Photos).
async function shareToPhotos(items) {
  const list = items.map(it => fileCache.get(it.id));
  if (!navigator.canShare({ files: list })) throw new Error(T("This phone can't share these files"));
  await navigator.share({ files: list });
  items.forEach(it => { markSaved(it); fileCache.delete(it.id); });
  fetch("/saved?" + new URLSearchParams({ k: key, ...devParams() }), { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: items.map(it => it.id) }) }).catch(() => {});
}
function download(it) {
  const a = document.createElement("a");
  a.href = fileUrl(it, true); a.download = it.name;
  document.body.append(a); a.click(); a.remove();
  markSaved(it);
}

function openViewer(it) {
  viewing = it;
  const kind = kindOf(it);
  $("vName").textContent = it.name;
  vMedia.innerHTML = "";
  const m = document.createElement(kind === "video" ? "video" : "img");
  m.className = "media";
  if (kind === "video") { m.controls = true; m.playsInline = true; }
  if (kind !== "file") { m.src = fileUrl(it); vMedia.append(m); }
  const dl = $("vDl");
  if (CAN_SHARE) {
    const what = T(kind === "video" ? "Save Video" : kind === "image" ? "Save Image" : "Save to Files");
    $("vHint").textContent = T("Tap Save, then choose “{what}”", { what });
    dl.textContent = T("Getting…"); dl.disabled = true;
    getFile(it, f => { if (viewing === it) dl.textContent = T("Getting… {pct}%", { pct: Math.round(f * 100) }); })
      .then(() => { if (viewing === it) { dl.disabled = false; dl.textContent = kind === "file" ? T("Save") : T("Save to Photos"); } },
            () => { if (viewing === it) { dl.disabled = false; dl.textContent = T("⬇ Download"); } });
  } else {
    $("vHint").textContent = ANDROID ? (kind === "file" ? fmt(it.size) : T("Tap ⬇ Download to save it to your gallery"))
      : kind === "image" ? T("Tap and hold the photo → Save to Photos")
      : kind === "video" ? T("Download it, then in Files tap Share → Save Video") : fmt(it.size);
    dl.textContent = T("⬇ Download"); dl.disabled = false;
  }
  viewer.hidden = false;
}
function closeViewer() { viewer.hidden = true; vMedia.innerHTML = ""; viewing = null; }
$("vClose").onclick = closeViewer;
viewer.addEventListener("click", e => { if (e.target === viewer) closeViewer(); });
$("vDl").onclick = async () => {
  const it = viewing;
  if (!it) return;
  if (!CAN_SHARE || !fileCache.has(it.id)) return download(it);
  try { await shareToPhotos([it]); if (viewing === it) { $("vDl").textContent = T("Saved ✓"); setTimeout(closeViewer, 700); } }
  catch (e) { if (e.name !== "AbortError") download(it); }
};

// Save all. Basic page: one download after another. Secure page: fetch a batch, then one tap saves the batch to Photos.
const BATCH_FILES = 20, BATCH_BYTES = 400 * 1048576;
let readyBatch = null;
const saveAllBtn = $("saveAll");
const unsaved = () => outItems.filter(it => !saved.has(it.id));
function resetSaveAll(text) {
  saveAllBtn.classList.remove("ready"); saveAllBtn.disabled = false; saveAllBtn.textContent = text;
}
saveAllBtn.onclick = async () => {
  if (!CAN_SHARE) return downloadAll();
  if (readyBatch) {                                   // second tap: open the share sheet
    const batch = readyBatch;
    try { await shareToPhotos(batch); }
    catch (e) {
      if (e.name === "AbortError") return;            // they closed the sheet; the batch stays ready
      readyBatch = null; resetSaveAll(T("Save all")); batch.forEach(download); return;
    }
    readyBatch = null;
    const left = unsaved().length;
    if (left) return resetSaveAll(T("Get next {n}", { n: Math.min(left, BATCH_FILES) }));
    resetSaveAll(T("All saved ✓")); confetti(); setTimeout(() => resetSaveAll(T("Save all")), 2500);
    return;
  }
  const batch = [];                                   // first tap: fetch the next batch
  let bytes = 0;
  for (const it of unsaved()) {
    if (batch.length && (batch.length >= BATCH_FILES || bytes + it.size > BATCH_BYTES)) break;
    batch.push(it); bytes += it.size;
  }
  if (!batch.length) return resetSaveAll(T("All saved ✓"));
  saveAllBtn.disabled = true;
  try {
    for (let i = 0; i < batch.length; i++) {
      saveAllBtn.textContent = T("Getting {i}/{n}…", { i: i + 1, n: batch.length });
      await getFile(batch[i]);
    }
  } catch { return resetSaveAll(T("Try again")); }
  readyBatch = batch;
  saveAllBtn.disabled = false; saveAllBtn.classList.add("ready");
  saveAllBtn.textContent = T("Save {n} to Photos", { n: batch.length });
};
async function downloadAll() {
  const todo = outItems.slice();
  saveAllBtn.disabled = true;
  for (let i = 0; i < todo.length; i++) {
    saveAllBtn.textContent = T("Saving {i}/{n}", { i: i + 1, n: todo.length });
    download(todo[i]);
    await new Promise(r => setTimeout(r, 900));   // one at a time, so the browser doesn't drop any
  }
  resetSaveAll(T("Saved ✓")); confetti();
  setTimeout(() => resetSaveAll(T("Save all")), 2500);
}

// Which mode are we in? Show the right hints and the way to switch.
const modeLine = $("modeLine"), sheet = $("sheet");
if (CAN_SHARE) $("inTip").innerHTML = T("Tap a photo → <b>Save to Photos</b>, or tap <b>Save all</b>.");
if (TLS && IOS && location.protocol === "http:") {
  $("secureCta").hidden = false;
  modeLine.hidden = false;
  modeLine.innerHTML = '<a href="#" id="toSecure"></a>';
  $("toSecure").textContent = T("🔒 Switch to the secure page");
  modeLine.append(T(" to save straight to Photos"));
  const ask = e => { e?.preventDefault(); sheet.hidden = false; };
  $("ctaGo").onclick = ask; $("toSecure").onclick = ask;
  $("sheetGo").onclick = goSecure;
  $("sheetLater").onclick = () => { sheet.hidden = true; };
  sheet.addEventListener("click", e => { if (e.target === sheet) sheet.hidden = true; });
} else if (location.protocol === "https:") {
  modeLine.hidden = false;
  modeLine.textContent = T("🔒 Secure page · ");
  const basic = document.createElement("a"); basic.id = "toBasic"; basic.textContent = T("use the basic page");
  modeLine.append(basic);
  $("toBasic").href = pageUrl("http:", true);
}
pollOutbox();
showLastSync();

// ---- send text or a link to the PC ----
$("textSend").onclick = async () => {
  const box = $("textIn"), btn = $("textSend"), text = box.value;
  if (!text.trim()) { box.focus(); return; }
  btn.disabled = true; btn.textContent = T("Sending…");
  try {
    const r = await fetch("/text?" + new URLSearchParams({ k: key, ...devParams() }), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || T("failed"));
    box.value = ""; btn.textContent = T("Sent ✓ It's on your PC's clipboard"); bump(btn);
  } catch (e) { btn.textContent = T("Didn't send: {error}", { error: e.message }); }
  setTimeout(() => { btn.disabled = false; btn.textContent = T("Send to PC"); }, 2200);
};

// ---- this phone's name (shown on the PC) ----
const meEl = $("me");
meEl.textContent = devName + " ✏️";
meEl.onclick = () => {
  const name = (prompt(T("Name this phone (your PC shows it next to what you send):"), devName) || "").trim().slice(0, 40);
  if (name) { devName = name; store(localStorage, "ssName", name); meEl.textContent = name + " ✏️"; bump(meEl); }
};

// ---- "Add to Home Screen" tip (the link stays the same between launches now) ----
const INSTALLED = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
if (!INSTALLED && !store(localStorage, "ssPinned")) {
  if (ANDROID) $("pinText").innerHTML = T("Add this page to your <b>Home screen</b> so it's one tap away next time: tap <b>⋮</b> → <b>Add to Home screen</b>.");
  $("pin").hidden = false;
}
$("pinX").onclick = () => { $("pin").hidden = true; store(localStorage, "ssPinned", "1"); };

// ---- share this page's link, so another phone (or this one, later) can open it without scanning ----
// Always the plain http address: it works on any phone, and phones that chose the secure page switch by themselves.
const shareUrl = () => "http://" + location.host + "/?k=" + encodeURIComponent(key);
const shareMsg = () => T("Open this on the same Wi-Fi as my PC to send photos with ShutterShuttle:");
$("slText").onclick = async () => {
  if (navigator.share) {
    try { await navigator.share({ title: "ShutterShuttle", text: shareMsg(), url: shareUrl() }); return; }
    catch (e) { if (e.name === "AbortError") return; }
  }
  const sep = IOS ? "&" : "?";   // iOS and Android spell sms: links differently
  location.href = "sms:" + sep + "body=" + encodeURIComponent(shareMsg() + " " + shareUrl());
};
$("slCopy").onclick = () => copyText(shareUrl()).then(() => {
  const b = $("slCopy"); b.textContent = T("Copied ✓"); bump(b); setTimeout(() => { b.textContent = T("📋 Copy link"); }, 1500);
});

// A little celebration when a batch finishes.
function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const cv = $("confetti"), ctx = cv.getContext("2d"), dpr = devicePixelRatio || 1;
  cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; ctx.scale(dpr, dpr);
  const colors = ["#F59E0B", "#EA580C", "#16A34A", "#3B82F6", "#EC4899", "#A855F7"];
  const bits = Array.from({ length: 140 }, () => ({
    x: innerWidth / 2 + (Math.random() - .5) * 80, y: innerHeight * .35,
    vx: (Math.random() - .5) * 14, vy: -Math.random() * 14 - 4, r: Math.random() * Math.PI, vr: (Math.random() - .5) * .4,
    w: 6 + Math.random() * 6, h: 4 + Math.random() * 6, c: colors[Math.floor(Math.random() * colors.length)],
  }));
  const t0 = performance.now();
  (function step(now) {
    const t = (now - t0) / 1000;
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, t - 1.6) / .8);
    for (const b of bits) {
      b.vy += .45; b.vx *= .99; b.x += b.vx; b.y += b.vy; b.r += b.vr;
      ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.r); ctx.fillStyle = b.c; ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h); ctx.restore();
    }
    if (t < 2.4) requestAnimationFrame(step); else ctx.clearRect(0, 0, innerWidth, innerHeight);
  })(t0);
}
</script>
</body>
</html>
"""
