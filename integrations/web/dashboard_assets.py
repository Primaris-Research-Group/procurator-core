"""Inline CSS, JavaScript and SVG chart helpers for the PROCURATOR dashboard (Nov 6 2026).

Everything is served from the page itself or the box (0.56.2: the brand's fonts and mark, brand.py): no CDN, no third-party script. Charts are plain
SVG strings built server-side so the page works with scripts disabled (the script only refreshes
numbers and drives the packet upload and action buttons).
"""
import html
import math

import brand as B

CSS = '''img.live{width:100%;border-radius:8px;border:1px solid var(--line);min-height:60px;background:var(--chip)}

''' + B.TOKENS + '''
:root{--accent2:var(--key);--warn:var(--signal);--bad:var(--bad-fg)}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}body{margin:0;font:15px/1.45 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
header{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line)}
header .bar{display:flex;align-items:center;gap:10px;padding:10px 14px;max-width:1100px;margin:0 auto}
header h1{font-size:17px;margin:0;letter-spacing:.02em}header h1 span{color:var(--muted);font-weight:400;font-size:13px;margin-left:8px}
nav{display:flex;gap:2px;overflow-x:auto;max-width:1100px;margin:0 auto;padding:0 8px 0}nav a{padding:8px 11px;border-radius:9px 9px 0 0;color:var(--muted);white-space:nowrap;font-size:14px}
nav a.on{color:var(--fg);background:var(--bg);font-weight:600}nav a:hover{text-decoration:none;color:var(--fg)}
/* 0.56.0: 16-17 tabs no longer fit one row at desktop widths; Setup and Settings were hidden behind a sideways scroll with no
   sign of it. The strip wraps onto a second row instead. */
nav.strip{flex-wrap:wrap;overflow-x:visible;row-gap:2px}
main{max-width:1100px;margin:0 auto;padding:12px 12px 60px}
.grid{display:grid;gap:12px;grid-template-columns:1fr}@media(min-width:720px){.grid{grid-template-columns:1fr 1fr}.grid .wide{grid-column:1/-1}}
section.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;min-width:0}
section.card h2{font-size:14px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:0 0 8px;font-weight:600}
.big{font-size:26px;font-weight:700;line-height:1.1}.sub{color:var(--muted);font-size:13px}.row{display:flex;gap:14px;flex-wrap:wrap;align-items:baseline}
.kv{display:grid;grid-template-columns:auto 1fr;gap:3px 12px;font-size:14px}.kv b{font-weight:600;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em;padding:6px 6px 4px;border-bottom:1px solid var(--line)}
td{padding:7px 6px;border-bottom:1px solid var(--line);vertical-align:top;word-break:break-word}tr:last-child td{border-bottom:0}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.chip{display:inline-block;padding:1px 8px;border-radius:999px;background:var(--chip);font-size:12px;font-weight:600;color:var(--muted);white-space:nowrap}
.chip.active,.chip.done,.chip.online,.chip.completed,.chip.ready{background:#dff5ea;color:#0f6b46}.chip.paused,.chip.blocked,.chip.over_budget,.chip.uncertain,.chip.waiting_for_owner,.chip.waiting_for_approval,.chip.awaiting_owner{background:#fff1d6;color:#7a4a00}
ol.steps{margin:6px 0 10px;padding-left:22px}ol.steps li{margin:4px 0;color:var(--muted)}
.chip.needed{background:#fff1d1;color:#7a4b00}
.chip.attention{background:#fde3e1;color:#8c1d16}.chip.waiting{background:#eceef2;color:#4a5160}ol.setup-guide li{margin:.5rem 0}ol.setup-guide li.next{outline:2px solid #2f6fd6;outline-offset:4px;border-radius:6px}
.chip.failed,.chip.offline,.chip.cancelled,.chip.rejected,.chip.expired,.chip.bad{background:#fde3e1;color:#8c1d16}.chip.ok,.chip.passed,.chip.all_gates_passed,.chip.approve{background:#dff5ea;color:#0f6b46}.chip.warn,.chip.open_items,.chip.missing,.chip.timed_out,.chip.request_changes,.chip.waiting_owner{background:#fff1d6;color:#7a4a00}.chip.running,.chip.in_progress,.chip.claimed,.chip.preparing,.chip.testing,.chip.pushing,.chip.queued{background:#dde9fb;color:#114a8f}
button,.btn{font:inherit;font-size:14px;padding:8px 13px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}button.danger{border-color:var(--bad);color:var(--bad)}button:disabled{opacity:.5;cursor:default}
.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
input[type=text],input[type=number],input[type=date],select,textarea{font:inherit;padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--fg);max-width:100%}
label{display:block;font-size:13px;color:var(--muted);margin:8px 0 3px}form.inline{display:flex;gap:8px;flex-wrap:wrap;align-items:end}form.inline label{margin:0}
.bar-h{height:8px;border-radius:999px;background:var(--chip);overflow:hidden}.bar-h i{display:block;height:100%;background:var(--accent)}.bar-h i.warn{background:var(--warn)}.bar-h i.bad{background:var(--bad)}
.tg{font-family:var(--mono);font-size:13px;background:var(--chip);padding:3px 7px;border-radius:7px;user-select:all;white-space:nowrap}
.plog{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:6px 10px;font-size:13.5px}.pl{padding:4px 0;border-bottom:1px solid var(--line)}.pl:last-child{border-bottom:0}.pl .sub{display:inline-block;min-width:92px}
pre{font-family:var(--mono);font-size:12px;background:var(--chip);padding:10px;border-radius:10px;overflow:auto;max-height:360px;white-space:pre-wrap;word-break:break-word}
ul.plain{list-style:none;margin:0;padding:0}ul.plain li{padding:6px 0;border-bottom:1px solid var(--line)}ul.plain li:last-child{border-bottom:0}
.steps li{display:grid;grid-template-columns:auto 1fr;gap:8px;align-items:start}.steps .evid{font-size:12px;color:var(--muted)}
.msg{margin:8px 0;padding:9px 12px;border-radius:10px;font-size:14px}.msg.bad{background:#fde3e1;color:#8c1d16}.msg.warn{background:#fff1d6;color:#7a4a00}.msg.ok{background:#dff5ea;color:#0f6b46}
svg.chart{width:100%;height:auto;display:block}.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:4px}.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}
.empty{color:var(--muted);font-style:italic}.right{text-align:right}.small{font-size:13px}details summary{cursor:pointer;color:var(--accent)}
footer{color:var(--muted);font-size:12px;text-align:center;padding:16px}
.compose{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}@media (max-width:900px){.compose{grid-template-columns:1fr}}
.chat{display:flex;flex-direction:column;gap:8px;max-height:60vh;overflow:auto;margin-bottom:8px}
.chat .m{padding:8px 11px;border-radius:12px;max-width:92%;white-space:pre-wrap;font-size:14px}.chat .owner{align-self:flex-end;background:var(--accent);color:#fff}
.chat .assistant{align-self:flex-start;background:var(--chip)}.chat .m ul{margin:6px 0 0 18px;padding:0}
.gaps li.missing{color:#8c1d16}
/* 0.24.3 (B16): a wide table scrolls inside its card instead of widening the page (Usage was 826 px wide at 390). */
.grid{grid-template-columns:minmax(0,1fr)}@media(min-width:720px){.grid{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}
.grid>*,.card{min-width:0}.card{overflow-x:auto;-webkit-overflow-scrolling:touch}pre{max-width:100%;overflow-x:auto}
@media(max-width:600px){th,td{white-space:nowrap}}

/* 0.44.1 (dashboard frontend audit): contrast tokens, keyboard focus, a compact section menu, content that wraps instead of
   pushing cards sideways (only data tables, charts, logs and code scroll), and list rows for builds and passkeys. */
:root{--primary-bg:#0b63ce;--primary-fg:#fff}
button.primary,a.button{background:var(--primary-bg);border:1px solid var(--primary-bg);color:var(--primary-fg)}
a.button{display:inline-block;font-size:14px;line-height:1.45;padding:8px 13px;border-radius:10px;font-weight:600;text-decoration:none}a.button:hover{text-decoration:none;filter:brightness(1.08)}
button:focus-visible,a:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:-9999px;top:0;z-index:20}.skip:focus{left:8px;top:8px;background:var(--card);color:var(--fg);padding:8px 12px;border-radius:8px;border:1px solid var(--line)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.signout{margin-left:auto}h2.inline{margin:0}main:focus{outline:none}
details.menu{display:none}
/* narrower screens get the grouped menu */
@media (max-width:999px){
 nav.strip{display:none}
 details.menu{display:block;max-width:1100px;margin:0 auto;padding:0 12px 10px}
 details.menu>summary{list-style:none;cursor:pointer;font-weight:600;padding:7px 12px;border:1px solid var(--line);border-radius:10px;display:inline-block;color:var(--fg);background:var(--bg)}
 details.menu>summary::-webkit-details-marker{display:none}
 details.menu nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:4px 12px;padding:10px 0 0;overflow:visible;margin:0}
 details.menu .grp h3{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:2px 0 4px}
 details.menu .grp a{display:block;padding:7px 8px;border-radius:8px;color:var(--fg);white-space:normal}
 details.menu .grp a.on{background:var(--bg);font-weight:600}
}
.tg{white-space:normal;overflow-wrap:anywhere}code.wrap,.kv span,.sub,td{overflow-wrap:anywhere}
.scroll-x{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%}
@media(max-width:600px){th,td{white-space:normal}td.num,th.num{white-space:nowrap}}
input,select,textarea{max-width:100%}
details.inline{display:inline}details.inline summary{display:inline;cursor:pointer}
ul.builds{list-style:none;margin:6px 0 0;padding:0}ul.builds li{padding:10px 0;border-bottom:1px solid var(--line)}ul.builds li:last-child{border-bottom:0}
ul.builds .chips{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px}ul.builds a.title{font-weight:600;font-size:15px;overflow-wrap:anywhere}ul.builds .id{font-family:var(--mono);font-size:12px}
ul.rows li{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center}ul.rows li>.sub{flex:1 1 180px}
.attention ul{margin:0;padding-left:18px}.attention li{margin:4px 0}
form.inline>div{min-width:0;flex:1 1 180px}form.inline>button{flex:0 0 auto}input.grow{width:100%}textarea.full{width:100%}#build textarea{width:100%}

/* 0.56.2 (aesthetic release): the landing page's brand. Montserrat for text, Geist Mono for labels and figures (served by the box,
   brand.py); the ink bar with the colour mark; at 1000 px and wider the sections are a sidebar in their groups. Colours are tokens
   (brand.TOKENS): the landing page's own dark look; a device can choose light in Settings (0.58.9). */
body{font:15px/1.5 var(--sans);-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}
a{color:var(--accent)}
.skip:focus{background:var(--btn-bg);color:var(--btn-fg);border:0;font-weight:600}
button:focus-visible,a:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
header{position:sticky;top:0;z-index:5;background:var(--bar);color:var(--bar-fg);border-bottom:1px solid var(--bar-line)}
header .bar{max-width:none;min-height:60px;padding:0 20px;gap:16px}
header .brand{display:flex;align-items:center;gap:11px;color:var(--bar-fg);text-decoration:none}
header .brand:hover{text-decoration:none}header .brand b{font-weight:600;font-size:15px;letter-spacing:.1em}
header .mark{display:block;flex:none}
header .when{font:12px/1 var(--mono);color:var(--bar-muted);letter-spacing:.02em}
header .signout{color:var(--bar-muted);font-size:13px;white-space:nowrap}header .signout:hover{color:#F1A429;text-decoration:none}
.shell{display:grid;grid-template-columns:236px minmax(0,1fr);min-height:calc(100vh - 61px);background:linear-gradient(90deg,var(--side) 0 235px,var(--line) 235px 236px,transparent 236px)}
nav.side{position:sticky;top:61px;align-self:start;display:block;height:calc(100vh - 61px);overflow-y:auto;max-width:none;margin:0;
 padding:20px 12px 28px;background:transparent}
nav.side .grp{margin:0 0 18px}
nav.side h3{font:500 11px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--label);margin:0 0 8px;padding:0 12px}
nav.side a{display:block;padding:8px 12px;margin:1px 0;border-radius:8px;color:var(--muted);font-size:14px;white-space:nowrap}
nav.side a:hover{background:var(--chip);color:var(--fg);text-decoration:none}
nav.side a.on{background:var(--chip);color:var(--fg);font-weight:600}
.col{min-width:0;display:flex;flex-direction:column}
main{max-width:1180px;width:100%;margin:0 auto;padding:24px 28px 56px}
main.narrow{max-width:640px}
footer{margin-top:auto;color:var(--label);font-size:12px;padding:18px 20px 24px}
@media (max-width:600px){header .when{display:none}}
@media (max-width:999px){
 .shell{display:block;background:none}
 nav.side{display:none}
 main{padding:16px 14px 48px}
 header .bar{min-height:56px;padding:0 14px}
 details.menu{padding:0 14px 12px}
 details.menu>summary{background:transparent;color:var(--bar-fg);border-color:#2B3245;border-radius:8px;font-weight:600}
 details.menu nav{background:transparent}
 details.menu .grp h3{font:500 11px/1 var(--mono);letter-spacing:.12em;color:#7C869B;margin:4px 0 6px}
 details.menu .grp a{color:#C5CBD8;border-radius:8px}
 details.menu .grp a:hover{background:#1A1F2C;color:#FFFFFF;text-decoration:none}
 details.menu .grp a.on{background:#1A1F2C;color:#FFFFFF}
}
.grid{gap:16px}
section.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px}
section.card h2{font:500 11px/1.3 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--label);margin:0 0 12px}
.big{font-size:30px;font-weight:600;letter-spacing:-.03em;line-height:1.1;font-variant-numeric:tabular-nums}
.sub{color:var(--muted)}.kv b{color:var(--label);font-weight:500}
.empty{font-style:normal;color:var(--muted)}
th{font:500 11px/1.3 var(--mono);letter-spacing:.08em;color:var(--label);border-bottom-color:var(--line2)}
td{border-bottom-color:var(--line)}td.num{font-variant-numeric:tabular-nums}
.chip{border-radius:4px;padding:2px 7px;font:500 11px/1.45 var(--mono);letter-spacing:.06em;text-transform:uppercase;background:var(--chip);color:var(--muted)}
.chip.active,.chip.done,.chip.online,.chip.completed,.chip.ready,.chip.ok,.chip.passed,.chip.all_gates_passed,.chip.approve{background:var(--ok-bg);color:var(--ok-fg)}
.chip.paused,.chip.blocked,.chip.over_budget,.chip.uncertain,.chip.waiting_for_owner,.chip.waiting_for_approval,.chip.awaiting_owner,.chip.needed,
.chip.warn,.chip.open_items,.chip.missing,.chip.timed_out,.chip.request_changes,.chip.waiting_owner{background:var(--warn-bg);color:var(--warn-fg)}
.chip.failed,.chip.offline,.chip.cancelled,.chip.rejected,.chip.expired,.chip.bad,.chip.attention{background:var(--bad-bg);color:var(--bad-fg)}
.chip.running,.chip.in_progress,.chip.claimed,.chip.preparing,.chip.testing,.chip.pushing,.chip.queued{background:transparent;color:var(--run-fg);box-shadow:inset 0 0 0 1px currentColor}
.msg{border-radius:8px}.msg.ok{background:var(--ok-bg);color:var(--ok-fg)}.msg.warn{background:var(--warn-bg);color:var(--warn-fg)}.msg.bad{background:var(--bad-bg);color:var(--bad-fg)}
.gaps li.missing{color:var(--bad-fg)}
button,.btn{font:500 14px/1.3 var(--sans);padding:9px 16px;border-radius:8px;border:1px solid var(--line2);background:transparent;color:var(--fg)}
button:hover,.btn:hover{border-color:var(--label)}
button.primary,a.button{background:var(--btn-bg);border:1px solid var(--btn-bg);color:var(--btn-fg);font-weight:600}
button.primary:hover,a.button:hover{background:var(--btn-hover);border-color:var(--btn-hover);filter:none}
a.button{border-radius:8px;padding:9px 16px}
button.danger{border-color:var(--bad-fg);color:var(--bad-fg)}
input[type=text],input[type=number],input[type=date],input[type=url],input[type=password],input[type=email],select,textarea{font:inherit;border:1px solid var(--line2);border-radius:8px;background:var(--bg);color:var(--fg)}
.tg,pre,code{font-family:var(--mono)}.tg{background:var(--chip);border-radius:5px}
.bar-h{height:6px;background:var(--chip)}.bar-h i{background:var(--key)}.bar-h i.warn{background:var(--signal)}.bar-h i.bad{background:var(--bad-fg)}
.chat .owner{background:#12699A;color:#FFFFFF}.chat .assistant{background:var(--chip)}
details summary{color:var(--accent)}
.plog,ul.plain li,ul.builds li{border-color:var(--line)}
/* chart series and gauges (dashboard_assets: stacked_bars, line_chart, donut) */
svg.chart{color:var(--muted)}
svg.chart .s1{fill:var(--s1)}svg.chart .s2{fill:var(--s2)}svg.chart .s3{fill:var(--s3)}svg.chart .s4{fill:var(--s4)}svg.chart .s5{fill:var(--s5)}svg.chart .s6{fill:var(--s6)}
svg.chart .l1{stroke:var(--s1)}svg.chart .l2{stroke:var(--s2)}svg.chart .l3{stroke:var(--s3)}svg.chart .l4{stroke:var(--s4)}svg.chart .l5{stroke:var(--s5)}svg.chart .l6{stroke:var(--s6)}
.legend i.s1{background:var(--s1)}.legend i.s2{background:var(--s2)}.legend i.s3{background:var(--s3)}.legend i.s4{background:var(--s4)}.legend i.s5{background:var(--s5)}.legend i.s6{background:var(--s6)}
.legend{font-size:12px;color:var(--muted)}
svg.gauge .g-ok{stroke:var(--key)}svg.gauge .g-warn{stroke:var(--signal)}svg.gauge .g-bad{stroke:var(--bad-fg)}svg.gauge text{font-family:var(--mono)}

/* 0.58.9 (second aesthetic release): every page opens like a section of the landing page (a small amber label over a heading), every
   field and file button is ours, steps keep their numbers, cards never touch, and the pages without navigation (sign-in, passkeys)
   sit on the landing page's dotted ground. */
.pagehead{margin:4px 0 24px}
.kicker{font:500 12px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--signal);margin:0 0 12px}
.pagehead h1{font-size:34px;line-height:1.1;letter-spacing:-.03em;font-weight:600;margin:0}
section.card{border-radius:14px;padding:20px 22px}
section.card+section.card,.grid+.grid,.grid+section.card,section.card+.grid,main>section.card+div,main>div+section.card,.plog+section.card{margin-top:16px}.grid>*{margin-top:0!important}
section.card h3{font-size:17px;letter-spacing:-.01em;font-weight:600;margin:18px 0 8px}
section.card ol{list-style:decimal;margin:8px 0 12px;padding-left:24px}section.card ol>li{margin:6px 0;padding-left:4px}section.card ol>li::marker{color:var(--signal);font:500 13px var(--mono)}
ol.steps:not(.setup-guide)>li{display:list-item}
section.card ol.setup-guide{list-style:none;padding:0;margin:14px 0 0}
section.card ol.setup-guide>li{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;padding:12px 14px;margin:0;border:1px solid transparent;border-top-color:var(--line)}
section.card ol.setup-guide>li:first-child{border-top-color:transparent}ol.setup-guide>li>div{flex:1 1 100%}ol.setup-guide>li>b{color:var(--fg)}
section.card ol.setup-guide>li.next{border:1px solid var(--signal);border-radius:10px;outline:0;background:var(--bg)}
.chip.waiting{background:var(--chip);color:var(--muted)}
input:not([type]),input[type=text],input[type=number],input[type=date],input[type=time],input[type=url],input[type=tel],input[type=search],input[type=password],input[type=email],select,textarea{
 font:15px/1.4 var(--sans);min-height:42px;padding:9px 12px;border:1px solid var(--line2);border-radius:8px;background:var(--field);color:var(--fg)}
textarea{min-height:88px}
input::placeholder,textarea::placeholder{color:var(--label);opacity:1}
input:hover,select:hover,textarea:hover{border-color:var(--label)}
input[type=checkbox],input[type=radio]{accent-color:var(--btn-bg);width:17px;height:17px;min-height:0;vertical-align:-3px}
input[type=file]{font:14px var(--sans);color:var(--muted);max-width:100%}
input[type=file]::file-selector-button{font:500 14px var(--sans);margin-right:12px;padding:9px 16px;border-radius:8px;border:1px solid var(--line2);background:transparent;color:var(--fg);cursor:pointer}
input[type=file]::file-selector-button:hover{border-color:var(--label)}
button,.btn{min-height:40px}button.small,.btn.small{min-height:32px}
button.primary,a.button{border-radius:10px}
nav.side a.on{box-shadow:inset 2px 0 0 var(--signal)}
form.inline{gap:12px}form.inline>div{max-width:460px}form.inline>div:has(textarea){flex:1 1 100%!important;max-width:none}
form.inline>div>input:not([type=checkbox]):not([type=radio]):not([type=file]),form.inline>div>select{width:100%}
main>.msg{margin:0 0 16px}
/* the memory search: a form laid out as a .kv list; its fields get their own columns */
form.kv{grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;align-items:end}form.kv>label{margin:0}form.kv>label>input:not([type=checkbox]),form.kv>label>select{display:block;width:100%!important;margin-top:5px}form.kv>button{justify-self:start}
/* a word is never cut to a letter a line: a table that needs the room scrolls inside its card */
td{word-break:normal;overflow-wrap:break-word}button,.btn{overflow-wrap:normal}
#att-age{margin:0}.attention>ul{list-style:none;margin:0;padding:0}.attention>ul>li{padding:10px 0;border-bottom:1px solid var(--line)}.attention>ul>li:first-child{padding-top:0}.attention>ul>li:last-child{border-bottom:0;padding-bottom:0}
.looks{display:flex;flex-wrap:wrap;gap:8px}.looks button[aria-pressed=true]{border-color:var(--signal);color:var(--signal)}
body.plain{background-color:var(--bg);background-image:radial-gradient(var(--dots) 1px,transparent 1px);background-size:28px 28px}
body.plain header .bar{max-width:1200px;margin:0 auto;min-height:72px;padding:0 32px}body.plain header .brand b{font-size:16px}
body.plain main{max-width:600px;padding:clamp(24px,8vh,84px) 20px 60px}
body.plain section.card{padding:32px}
body.plain section.card>h1{font-size:30px;line-height:1.12;letter-spacing:-.03em;font-weight:600;margin:0 0 14px}
body.plain section.card input:not([type=checkbox]){display:block;width:100%;margin:0 0 14px;min-height:46px}
body.plain section.card label{display:block;font:500 11px/1 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--label);margin:18px 0 8px}
body.plain button.primary{min-height:48px;padding:0 22px;font-size:16px}
body.plain section.card .msg{margin:16px 0}
#qr{display:inline-block;margin:12px 0 0;border-radius:10px;overflow:hidden}
@media (max-width:600px){.kv{grid-template-columns:fit-content(40%) minmax(0,1fr)}form.kv{grid-template-columns:minmax(0,1fr)}form.inline>div{flex:1 1 100%!important;max-width:none}
 td{min-width:72px}td.num{white-space:normal}section.card{padding:18px 16px}}
@media (max-width:999px){.pagehead{margin:2px 0 18px}.pagehead h1{font-size:28px}body.plain section.card{padding:24px 20px}body.plain section.card>h1{font-size:26px}
 body.plain header .bar{min-height:60px;padding:0 20px}}
'''

JS = r'''
(function(){
const csrf=document.querySelector('meta[name=csrf]')?.content||'';
const base='/assistant/dashboard';
const $=(s,r)=>(r||document).querySelector(s),$$=(s,r)=>[...(r||document).querySelectorAll(s)];
// 0.24.3 (B05): a check that answers ok:false with its findings (packet validation) is a RESULT, not a failure: pass
// {result:true} to get it back. Only transport errors and server errors throw.
async function api(path,method,body,opt){
 const r=await fetch(base+'/api'+path,{method:method||'GET',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Procurator-CSRF':csrf},body:body==null?undefined:JSON.stringify(body)});
 let j={};try{j=await r.json();}catch{}
 if(opt&&opt.result&&r.ok&&!j.error)return j;
 if(!r.ok||j.ok===false)throw new Error(j.error||(Array.isArray(j.errors)&&j.errors.length?j.errors.join(' '):'')||('Request failed ('+r.status+')'));
 return j;
}
function say(el,text,kind){if(!el)return;el.textContent=text;el.className='msg '+(kind||'');el.hidden=!text;}
// 0.44.1 (audit FE-06): a wide data table scrolls inside its own box; the card around it keeps the page width.
$$('section.card table').forEach(t=>{if(t.parentElement.classList.contains('scroll-x'))return;const w=document.createElement('div');w.className='scroll-x';t.before(w);w.appendChild(t);});
// Action buttons: data-post="/packets/bg/state" data-body='{"action":"pause"}' (confirm via data-confirm)
// 0.44.1 (audit FE-02): one request in flight per button or form; a second click, Enter or tap while it is sending does nothing.
// 0.56.1 (D10): a template can be copied from the page; a managed browser may refuse the .md download.
document.addEventListener('click',async e=>{const c=e.target.closest('button[data-copy]');if(!c)return;const src=document.getElementById(c.dataset.copy);if(!src)return;try{await navigator.clipboard.writeText(src.textContent);c.textContent='Copied';}catch{const r=document.createRange();r.selectNodeContents(src);const sel=getSelection();sel.removeAllRanges();sel.addRange(r);c.textContent='Selected: press Copy';}});
document.addEventListener('click',async e=>{
 const b=e.target.closest('button[data-post]');if(!b)return;
 if(b.dataset.busy)return;
 if(b.dataset.confirm&&!confirm(b.dataset.confirm))return;
 const out=$(b.dataset.msg||'#msg');b.dataset.busy='1';b.disabled=true;b.setAttribute('aria-busy','true');
 try{const j=await api(b.dataset.post,'POST',JSON.parse(b.dataset.body||'{}'));say(out,j.message||'Done.','ok');if(j.go&&/^https?:\/\//.test(j.go)){location.href=j.go;return;}if(b.dataset.reload!=='no')setTimeout(()=>location.reload(),600);else{b.disabled=false;}}
 catch(err){say(out,err.message,'bad');b.disabled=false;out&&out.focus&&out.focus();}
 finally{delete b.dataset.busy;b.removeAttribute('aria-busy');}
});
// 0.58.9: the colours of this device (Settings > Appearance). A cookie on this device only; the server puts the colours into the page.
document.addEventListener('click',e=>{const b=e.target.closest('button[data-look]');if(!b)return;const v=b.dataset.look;
 document.cookie='pc_look='+v+';Path=/;Max-Age='+(v==='dark'?0:31536000)+';Secure;SameSite=Lax';location.reload();});
// Settings forms: <form data-post="/packets/bg/settings"> with named inputs
document.addEventListener('submit',async e=>{
 const f=e.target.closest('form[data-post]');if(!f)return;e.preventDefault();
 if(f.dataset.busy)return;
 const body={};for(const [k,v] of new FormData(f))body[k]=v;
 const out=$(f.dataset.msg||'#msg'),ctl=[...f.querySelectorAll('button,input[type=submit]')];
 f.dataset.busy='1';f.setAttribute('aria-busy','true');ctl.forEach(c=>c.disabled=true);
 try{const j=await api(f.dataset.post,'POST',body);say(out,j.message||'Saved.','ok');if(f.dataset.reload!=='no')setTimeout(()=>location.reload(),600);}
 catch(err){say(out,err.message,'bad');out&&out.focus&&out.focus();}
 finally{delete f.dataset.busy;f.removeAttribute('aria-busy');ctl.forEach(c=>c.disabled=false);}
});
// 0.28.0 Library upload: the file's bytes go to /api/v1/library/upload with the choices in the query string.
const libSend=$('#lib-send');
if(libSend){libSend.addEventListener('click',async()=>{
 const f=$('#lib-file').files[0],out=$('#msg');if(!f){say(out,'Choose a file first.','bad');return;}
 if(f.size>25*1024*1024){say(out,'Uploads are limited to 25 MB.','bad');return;}
 const q=new URLSearchParams({name:f.name,collection:$('#lib-collection').value||'general',use_chat:$('#lib-chat').checked?'1':'0',use_packets:$('#lib-packets').checked?'1':'0',pinned:$('#lib-pin').checked?'1':'0'});
 libSend.disabled=true;say(out,'Uploading '+f.name+'…','');
 try{const r=await fetch(base+'/api/v1/library/upload?'+q,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/octet-stream','X-Procurator-CSRF':csrf},body:await f.arrayBuffer()});
  const j=await r.json();if(!j.ok)throw new Error(j.error||'Upload failed');say(out,j.message,'ok');setTimeout(()=>location.reload(),800);}
 catch(err){say(out,err.message,'bad');libSend.disabled=false;}
});}
// 0.33.0 Library: select several files, then delete or move them.
const libPicks=()=>$$('.lib-pick:checked').map(x=>x.value);
const libAll=$('#lib-all');if(libAll)libAll.addEventListener('click',()=>{const all=$$('.lib-pick');const on=all.some(x=>!x.checked);all.forEach(x=>{x.checked=on;});});
const libBulk=async(op,collection)=>{const out=$('#msg'),ids=libPicks();if(!ids.length){say(out,'Select at least one file.','bad');return;}
 try{const j=await api('/library/bulk','POST',{items:ids,op,collection});say(out,j.message,'ok');setTimeout(()=>location.reload(),600);}catch(err){say(out,err.message,'bad');}};
const libDel=$('#lib-del');if(libDel)libDel.addEventListener('click',()=>{if(libPicks().length&&confirm(libDel.dataset.confirm))libBulk('delete');else if(!libPicks().length)libBulk('delete');});
const libMove=$('#lib-move');if(libMove)libMove.addEventListener('click',()=>libBulk('collection',$('#lib-move-to').value));
// 0.28.0 Live: poll the latest frame of each browser card about once a second while the page is open (no page open = no frames).
const liveImgs=$$('img[data-live]');
const clock=()=>new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
// 0.44.1 (audit FE-10): one frame request at a time, nothing while the tab is hidden, a lost connection is said under the frame.
if(liveImgs.length){const tags={};let busy=false;setInterval(async()=>{if(busy||document.hidden)return;busy=true;try{for(const img of liveImgs){const t=img.dataset.live,note=$('[data-live-note="'+t+'"]');
 try{const r=await fetch(base+'/api/v1/live/'+encodeURIComponent(t)+'/frame',{credentials:'same-origin',headers:tags[t]?{'If-None-Match':tags[t]}:{}});
  if(r.status===401){if(note)note.textContent='Signed out at '+clock()+'. Sign in again to keep watching.';continue;}
  if(r.status===204||r.status===304)continue;
  if(!r.ok){if(note)note.textContent='No frame at '+clock()+' (server answered '+r.status+'); retrying.';continue;}
  if((r.headers.get('Content-Type')||'').startsWith('application/json')){const j=await r.json();img.removeAttribute('src');tags[t]=j.etag;if(note)note.textContent='Hidden here: '+(j.placeholder.domain||'')+' — '+(j.placeholder.reason||'');continue;}
  tags[t]=r.headers.get('ETag');const b=await r.blob();const u=URL.createObjectURL(b);const old=img.src;img.src=u;if(old&&old.startsWith('blob:'))URL.revokeObjectURL(old);if(note)note.textContent='Live · view only · '+clock();}
 catch{if(note)note.textContent='Connection lost at '+clock()+'; showing the last frame, retrying.';}}}finally{busy=false;}},1000);}
const live=$('#live');
if(live){let busy=false;setInterval(async()=>{if(busy||document.hidden)return;busy=true;const age=$('#live-age');
 try{const r=await fetch(base+'/api/live',{credentials:'same-origin'});if(r.status===401){if(age)age.textContent='Signed out at '+clock()+'.';return;}
  const j=await r.json();if((j.tasks||[]).join(',')!==live.dataset.tasks){location.reload();return;}if(age)age.textContent='Checked '+clock();}
 catch{if(age)age.textContent='Connection lost at '+clock()+'; retrying.';}finally{busy=false;}},10000);}
// Overview numbers refresh every 30 s (elements carry data-key="path.to.value")
function get(o,p){return p.split('.').reduce((a,k)=>a==null?a:a[k],o);}
let refreshing=false;
async function refresh(){if(refreshing||document.hidden)return;refreshing=true;const age=$('#att-age');
 try{const r=await fetch(base+'/api/overview',{credentials:'same-origin'});
  if(r.status===401){if(age)age.innerHTML='Signed out at '+clock()+'. <a href="'+base+'/signin">Sign in again</a>';return;}
  if(!r.ok)throw new Error(String(r.status));const j=await r.json();
  $$('[data-key]').forEach(el=>{const v=get(j,el.dataset.key);if(v!=null)el.textContent=el.dataset.fmt==='usd'?'$'+Number(v).toFixed(2):el.dataset.fmt==='k'?fmtK(v):String(v);});
  const att=$('#attention');if(att&&typeof j.attention_html==='string'){const d=document.createElement('div');d.innerHTML=j.attention_html;const n=d.firstElementChild;if(n)att.replaceWith(n);}
  if(age)age.textContent='Updated '+clock();}
 catch{if(age)age.textContent='Could not refresh at '+clock()+'; showing what was loaded before.';}
 finally{refreshing=false;}}
function fmtK(n){n=Number(n)||0;return n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e3?Math.round(n/1e3)+'k':String(n);}
if($('[data-key]')||$('#attention')){setInterval(refresh,30000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});}
// Packet upload: read files in the browser, validate, then save.
const up=$('#packet-files');
if(up){
 let packet={},token=null,seq=0;const list=$('#packet-list'),report=$('#packet-report'),save=$('#packet-save'),out=$('#packet-msg');
 up.addEventListener('change',async()=>{
  // 0.44.1 (audit FE-03): each selection has its own files and number; a slower reply for an older selection is dropped.
  const my=++seq,files={};packet={};token=null;list.textContent='';report.innerHTML='';save.disabled=true;$('#packet-activate-save').disabled=true;say(out,'');
  const picked=[...up.files].sort((a,b)=>a.name.localeCompare(b.name));
  if(!picked.length)return;if(picked.length>25){say(out,'Pick at most 25 files.','bad');return;}
  for(const f of picked){if(!/\.(md|txt)$/i.test(f.name)){say(out,f.name+' is not a .md or .txt file.','bad');return;}files[f.name]=await f.text();if(my!==seq)return;
   const li=document.createElement('li');li.textContent=f.name+' · '+(Math.round(files[f.name].length/100)/10)+'k characters';list.appendChild(li);}
  say(out,'Checking…','');
  try{
   const j=await api('/packets/validate','POST',{files},{result:true});if(my!==seq)return;packet=files;token=j.ok?(j.token||null):null;
   const p=j.packet||{};const rows=[];
   for(const e of j.errors||[])rows.push('<div class="msg bad">'+esc(e)+'</div>');
   for(const w of j.warnings||[])rows.push('<div class="msg warn">'+esc(w)+'</div>');
   if(p.kind){rows.push('<div class="kv"><b><label for="packet-mission">Mission</label></b><span><input id="packet-mission" type="text" maxlength="24" value="'+esc(p.mission||'')+'"></span><b>Title</b><span>'+esc(p.title||'')+'</span><b>Revision</b><span>'+esc(p.revision||'(date)')+'</span><b>Kind</b><span>'+esc(p.kind)+(p.kind_source==='stated'?'':' <span class="sub">(inferred)</span>')+'</span><b>Goal</b><span>'+esc(p.goal||'')+'</span><b>Done when</b><span>'+(p.done_when||[]).map(esc).join('<br>')+'</span><b>Cadence</b><span>'+p.cadence+' min · hours '+p.hours[0]+':00–'+p.hours[1]+':00</span><b>Budget</b><span>'+(p.budget_usd!=null?'$'+p.budget_usd:'none')+'</span><b>Model</b><span>'+esc(p.model||'main model')+'</span>'+(p.sites?.length?'<b>Sites</b><span>'+esc(p.sites.join(', '))+'</span>':'')+(p.repo?'<b>Repo</b><span>'+esc(p.repo)+' · '+esc(p.builder)+' · '+esc(p.agent||'default agent')+'</span>':'')+'</div>');
    if(p.steps?.length)rows.push('<h3 class="small">Steps</h3><ol class="small">'+p.steps.map(s=>'<li><span class="chip">'+esc(s.type)+'</span> '+esc(s.title)+'</li>').join('')+'</ol>');
    if(p.threads?.length)rows.push('<h3 class="small">Journals</h3>'+p.threads.map(t=>'<p class="small"><b>'+esc(t.thread)+'</b>: '+t.steps.map(esc).join(' → ')+'</p>').join(''));}
   report.innerHTML=rows.join('');
   say(out,j.ok?'Packet accepted. Choose Save or Save and activate.':'Fix the problems above and pick the files again.',j.ok?'ok':'bad');
   save.disabled=!j.ok;$('#packet-activate-save').disabled=!j.ok;
  }catch(err){if(my===seq)say(out,err.message,'bad');}
 });
 // Picking the same file again must check it again (the browser fires no change event for an identical choice).
 up.addEventListener('click',()=>{up.value='';});
 async function doSave(activate){
  save.disabled=true;$('#packet-activate-save').disabled=true;say(out,'Saving…','');
  try{const j=await api('/packets','POST',{files:packet,token,mission:($('#packet-mission')?.value||'').trim().toLowerCase()||null,activate});
   say(out,'Saved '+j.mission+' · '+j.revision+' · '+j.status+'.','ok');setTimeout(()=>location.href=base+'/packets/'+encodeURIComponent(j.mission),800);}
  catch(err){say(out,err.message,'bad');save.disabled=false;$('#packet-activate-save').disabled=false;}
 }
 save.addEventListener('click',()=>doSave(false));$('#packet-activate-save').addEventListener('click',()=>doSave(true));
}
// 0.24.0 Packet Composer: new session, conversation (the reply is computed in the background; this page polls), draft, preview, save.
const newBtn=$('#c-new');
if(newBtn)newBtn.addEventListener('click',async()=>{newBtn.disabled=true;say($('#c-msg'),'Starting…','');
 try{const j=await api('/compose','POST',{seed:($('#c-seed').value||'').trim()||null});location.href=base+'/compose/'+j.id;}catch(err){say($('#c-msg'),err.message,'bad');newBtn.disabled=false;}});
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-compose-from]');if(!b)return;b.disabled=true;
 try{const j=await api('/compose','POST',{from_mission:b.dataset.composeFrom});location.href=base+'/compose/'+j.id;}catch(err){say($('#msg'),err.message,'bad');b.disabled=false;}});
const comp=$('#compose');
if(comp){
 const id=comp.dataset.id,chat=$('#c-chat'),file=$('#c-file'),checks=$('#c-checks'),busy=$('#c-busy'),send=$('#c-send'),save=$('#c-save');
 let timer=null;
 function render(g){
  chat.innerHTML=g.messages.map(m=>'<div class="m '+(m.role==='owner'?'owner':'assistant')+'">'+esc(m.text)+(m.questions&&m.questions.length?'<ul>'+m.questions.map(q=>'<li>'+esc(q)+'</li>').join('')+'</ul>':'')+'</div>').join('');
  chat.scrollTop=chat.scrollHeight;
  file.textContent=(g.files&&g.files['00-start.md'])||'';
  const rows=[];for(const x of g.errors||[])rows.push('<div class="msg bad">'+esc(x)+'</div>');
  const gaps=(g.gaps||[]);if(gaps.length)rows.push('<ul class="small gaps">'+gaps.map(x=>'<li class="'+x.level+'">'+(x.level==='missing'?'Missing: ':'Note: ')+esc(x.text)+'</li>').join('')+'</ul>');
  for(const w of (g.warnings||[]).slice(0,4))rows.push('<div class="msg warn">'+esc(w)+'</div>');
  checks.innerHTML=rows.join('');
  // 0.24.3 (B03): the heading and Save follow the server: never "ready" while a question is open or a fact is a placeholder.
  const r=$('#c-ready');r.textContent=g.ready?'ready to save':(g.save_blocked?'in progress':'can be saved as a draft');
  save.disabled=!!g.save_blocked||!!(g.errors&&g.errors.length)||g.busy;send.disabled=g.busy;busy.hidden=!g.busy;
  const why=$('#c-why');if(why){why.textContent=g.save_blocked||'';why.hidden=!g.save_blocked||g.busy;}
  $('#c-cost').textContent='Model cost this session: $'+Number(g.cost_usd||0).toFixed(2)+' of $'+Number(g.cap_usd||0).toFixed(2)+(g.ready||g.save_blocked?'':' · notes beside the draft stay open after saving');
  const files=$('#c-files');if(files)files.innerHTML=(g.attachments||[]).map(f=>'<li>'+esc(f.name)+' <span class="sub">'+Math.round(f.chars/100)/10+'k characters</span> <button class="small" data-detach="'+esc(f.name)+'">Remove</button></li>').join('')||'<li class="empty">none</li>';
  const db=$('#c-diff-box');if(db){const has=g.diff!=null&&g.diff!=='';db.hidden=!has;if(has)$('#c-diff').textContent=g.changed?g.diff:'(no changes yet)';}
  if(g.from_mission){save.textContent=g.changed?'Save as the next revision':'No changes yet';if(!g.changed)save.disabled=true;}
  const sel=$('#c-model');if(sel&&document.activeElement!==sel)sel.value=g.model_choice||'default';
  const now=$('#c-model-now');if(now)now.textContent='now: '+(g.model_label||'')+(g.model_why?' ('+g.model_why+')':'');
  if(g.busy&&!timer)timer=setTimeout(poll,1500);
 }
 const msel=$('#c-model');if(msel)msel.addEventListener('change',async()=>{try{const j=await api('/compose/'+id+'/model','POST',{model:msel.value});say($('#msg'),j.message,'ok');poll();}catch(err){say($('#msg'),err.message,'bad');}});
 async function poll(){timer=null;try{render(await api('/compose/'+id));}catch(err){say($('#msg'),err.message,'bad');}}
 poll();
 $('#c-form').addEventListener('submit',async e=>{e.preventDefault();const t=$('#c-text').value.trim();if(!t)return;send.disabled=true;
  try{await api('/compose/'+id+'/message','POST',{text:t});$('#c-text').value='';poll();}catch(err){say($('#msg'),err.message,'bad');send.disabled=false;}});
 $('#c-text').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.metaKey||e.ctrlKey)){e.preventDefault();$('#c-form').requestSubmit();}});
 $('#c-preview').addEventListener('click',async()=>{const p=$('#c-plan');try{const j=await api('/compose/'+id+'/preview','POST',{});p.hidden=false;
  p.textContent=j.ok?(j.build_md?'BUILD.md the builder will get:\n\n'+j.build_md+'\n\n':'')+j.text+((j.approvals||[]).length?'\n\nWhat you will approve, step by step:\n'+j.approvals.map(x=>'• '+x).join('\n'):'\n\nNo step needs an approval (read-only work).'):'Fix first: '+(j.errors||[]).join(' ');}catch(err){say($('#msg'),err.message,'bad');}});
 const att=$('#c-attach');if(att)att.addEventListener('change',async()=>{for(const f of [...att.files]){if(!/\.(md|txt)$/i.test(f.name)){say($('#msg'),f.name+' is not a .md or .txt file.','bad');continue;}
  try{const j=await api('/compose/'+id+'/attach','POST',{name:f.name,text:await f.text()});say($('#msg'),j.message,'ok');}catch(err){say($('#msg'),err.message,'bad');}}att.value='';poll();});
 comp.addEventListener('click',async e=>{const b=e.target.closest('button[data-detach]');if(!b)return;e.preventDefault();
  try{const j=await api('/compose/'+id+'/attach','POST',{name:b.dataset.detach,remove:true});say($('#msg'),j.message,'ok');poll();}catch(err){say($('#msg'),err.message,'bad');}});
 save.addEventListener('click',async()=>{if(!confirm('Save this as a DRAFT packet? Nothing runs until you activate it on the packet page.'))return;save.disabled=true;
  try{const j=await api('/compose/'+id+'/save','POST',{});const h=j.build_handoff&&j.build_handoff.command;
   say($('#msg'),'Saved '+j.mission+' ('+j.revision+') as a draft.'+(h?' To build it, open the packet and choose Review build (you approve with your passkey), or send '+h+' in Telegram.':''),'ok');setTimeout(()=>location.href=base+'/packets/'+encodeURIComponent(j.mission)+(h?'?buildfrom=1':''),h?2500:800);}
  catch(err){say($('#msg'),err.message,'bad');save.disabled=false;}});
 $('#c-discard').addEventListener('click',async()=>{if(!confirm('Discard this session? The conversation and draft are deleted.'))return;
  try{await api('/compose/'+id+'/discard','POST',{});location.href=base+'/compose';}catch(err){say($('#msg'),err.message,'bad');}});
}
// 0.56.1 Export task logs (Activity): what the file will hold for the chosen range and sources, said before it is downloaded
// (rows, and whether the 400-day or the row cap cut it). The download itself is the form's plain GET.
const exf=$('#export-form');
if(exf){const note=$('#export-note');let tm=null;
 const look=async()=>{const picked=$$('input[name=sources]:checked',exf).map(x=>x.value),btns=$$('button',exf);
  btns.forEach(b=>b.disabled=!picked.length);
  const q=new URLSearchParams({from:$('#ex-from').value,to:$('#ex-to').value,sources:picked.join(',')||'none'});
  try{const j=await api('/export/tasks?'+q.toString());note.textContent=j.summary+(j.notes&&j.notes.length?' '+j.notes.join(' '):'');note.className=(j.cut||j.range_cut)?'msg warn':'sub';}
  catch(err){note.textContent=err.message;note.className='msg bad';}};
 exf.addEventListener('change',()=>{clearTimeout(tm);tm=setTimeout(look,300);});look();}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
})();
'''

# 0.56.2: series colours are CSS classes (s1..s6 for fills, l1..l6 for lines), so light and dark each get their own validated
# steps (brand.TOKENS --s1..--s6). The order is fixed; a seventh series repeats from the start, as the palette did before.
SERIES = 6


def _s(k):
    return k % SERIES + 1


def esc(v):
    return html.escape(str(v if v is not None else ''), quote=True)


def fmt_k(n):
    n = n or 0
    if n >= 1e6:
        return '%.2fM' % (n / 1e6)
    if n >= 1e3:
        return '%dk' % round(n / 1e3)
    return str(int(n))


def fmt_bytes(n):
    if n is None:
        return '—'
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return ('%.0f %s' if unit in ('B', 'KB') else '%.1f %s') % (n, unit)
        n /= 1024.0


def fmt_usd(v):
    return '$%.2f' % (v or 0)


def chip(status, tone=''):
    s = str(status or '').lower().replace(' ', '_')
    return '<span class="chip %s%s">%s</span>' % (esc(s), (' ' + esc(tone)) if tone else '', esc(s.replace('_', ' ')))


def bar(fraction, warn=0.8):
    f = max(0.0, min(1.0, fraction or 0))
    cls = 'bad' if f >= 1 else 'warn' if f >= warn else ''
    return '<div class="bar-h"><i class="%s" style="width:%.0f%%"></i></div>' % (cls, f * 100)


def stacked_bars(days, series, width=600, height=160, fmt=fmt_k):
    """days: ['2026-11-01', …]; series: [(label, [v per day])]. Returns an SVG string with a legend."""
    if not days:
        return '<p class="empty">Nothing recorded yet.</p>'
    totals = [sum((s[1][i] or 0) for s in series) for i in range(len(days))]
    top = max(totals) or 1
    pad_l, pad_b, pad_t = 6, 22, 14
    n = len(days)
    slot = (width - pad_l * 2) / n
    bw = max(4, slot * 0.66)
    out = ['<svg class="chart" viewBox="0 0 %d %d" role="img" aria-label="daily totals">' % (width, height)]
    scale = (height - pad_b - pad_t) / top
    for i, day in enumerate(days):
        x = pad_l + slot * i + (slot - bw) / 2
        y = height - pad_b
        for k, (label, values) in enumerate(series):
            v = values[i] or 0
            if v <= 0:
                continue
            h = v * scale
            y -= h
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.5" class="s%d"><title>%s %s: %s</title></rect>' % (x, y, bw, max(0.5, h - 1), _s(k), esc(day), esc(label), esc(fmt(v))))
        if totals[i] and n <= 16:
            out.append('<text x="%.1f" y="%.1f" font-size="9" text-anchor="middle" fill="currentColor" opacity=".7">%s</text>' % (x + bw / 2, y - 3, esc(fmt(totals[i]))))
        if n <= 16 or i % max(1, n // 8) == 0:
            out.append('<text x="%.1f" y="%d" font-size="9" text-anchor="middle" fill="currentColor" opacity=".6">%s</text>' % (x + bw / 2, height - 7, esc(day[5:])))
    out.append('</svg>')
    legend = ''.join('<span><i class="s%d"></i>%s</span>' % (_s(k), esc(label)) for k, (label, vals) in enumerate(series) if any(vals))
    return ''.join(out) + ('<div class="legend">%s</div>' % legend if legend else '')


def line_chart(points, keys, width=600, height=130, labels=None, maxima=None, fmt=None):
    """points: [{t, k1, k2…}] oldest first; keys: ['cpu', …]. Each key is scaled by maxima[key] (or its own max)."""
    if not points:
        return '<p class="empty">No samples yet.</p>'
    pad = 6
    n = len(points)
    out = ['<svg class="chart" viewBox="0 0 %d %d" role="img">' % (width, height)]
    for y in (0.25, 0.5, 0.75):
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="currentColor" opacity=".12"/>' % (pad, width - pad, height * y, height * y))
    for k, key in enumerate(keys):
        vals = [p.get(key) for p in points]
        top = (maxima or {}).get(key) or max((v for v in vals if v is not None), default=0) or 1
        pts = []
        for i, v in enumerate(vals):
            if v is None:
                continue
            x = pad + (width - 2 * pad) * (i / max(1, n - 1))
            y = height - pad - (height - 2 * pad) * min(1.0, v / top)
            pts.append('%.1f,%.1f' % (x, y))
        if pts:
            out.append('<polyline fill="none" class="l%d" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="%s"/>' % (_s(k), ' '.join(pts)))
    out.append('</svg>')
    if labels:
        out.append('<div class="legend">%s</div>' % ''.join('<span><i class="s%d"></i>%s</span>' % (_s(k), esc(l)) for k, l in enumerate(labels)))
    return ''.join(out)


def donut(fraction, label, size=64):
    f = max(0.0, min(1.0, fraction or 0))
    r = size / 2 - 6
    c = 2 * math.pi * r
    tone = 'g-bad' if f >= 0.9 else 'g-warn' if f >= 0.75 else 'g-ok'
    return ('<svg class="gauge" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s"><circle cx="%d" cy="%d" r="%.1f" fill="none" stroke="currentColor" opacity=".12" stroke-width="8"/>'
            '<circle cx="%d" cy="%d" r="%.1f" fill="none" class="%s" stroke-width="8" stroke-dasharray="%.1f %.1f" transform="rotate(-90 %d %d)" stroke-linecap="round"/>'
            '<text x="50%%" y="54%%" text-anchor="middle" font-size="13" font-weight="600" fill="currentColor">%d%%</text></svg>'
            % (size, size, size, size, esc(label), size // 2, size // 2, r, size // 2, size // 2, r, tone, c * f, c, size // 2, size // 2, round(f * 100)))
