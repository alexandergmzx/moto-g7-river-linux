#!/usr/bin/env node
// SPDX-License-Identifier: MIT
// The add-on "phone view" in a real Firefox ESR without a window, on a page built like WhatsApp Web (names, sizes and
// keys as read in its public scripts on 2026-12-27). Loaded the way the phone does it: packed into the profile.
//   FIREFOX=/path/to/firefox-esr node tests/river-apps/test_phone_view.mjs [FOLDER for pictures]
import { spawn, execFileSync } from "node:child_process";
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import assert from "node:assert/strict";

const repo = path.resolve(import.meta.dirname, "../..");
const firefox = process.env.FIREFOX;
if (!firefox) { console.log("SKIPPED: set FIREFOX to a Firefox ESR"); process.exit(0); }
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "phone-view-"));
const app = path.join(tmp, "app"), bin = path.join(tmp, "bin"), data = path.join(tmp, "data");
fs.cpSync(path.join(repo, "apps/river-whatsapp"), app, { recursive: true });
const manifest = path.join(app, "phone-view/manifest.json");
fs.writeFileSync(manifest, fs.readFileSync(manifest, "utf8").replace("https://web.whatsapp.com/*", "http://127.0.0.1/*"));

const PAGE = `<!doctype html><html><head><meta charset=utf-8><title>WhatsApp</title><style>
body{margin:0;font:15px sans-serif;--navbar-width:64px} #app,.wrap{height:100vh;position:relative}
.two,.three{display:flex;height:100%;min-width:748px;min-height:512px;position:relative;background:#fff}
.rail{flex:0 0 64px;width:64px;background:#eee;order:1} .over{position:absolute;left:64px;top:0;height:100%;display:flex;pointer-events:none;width:calc(100% - 64px);z-index:200;order:0}
.over>*{pointer-events:auto} [data-testid=drawer-left]{flex:0 0 45%;background:#def} [data-testid=drawer-left]:not(:has(span>*)),[data-testid=drawer-middle]:not(:has(span>*)){visibility:hidden}
[data-testid=drawer-middle]{flex:1;background:#fed}
.col{flex:0 0 45%;max-width:45%;order:2;border-right:1px solid #ccc} .conv{flex:1;order:3;position:relative;min-width:0;background:#efeae2}
.right{order:4;flex:0 0 0;background:#fde} .three .right{flex:0 0 30%}
#main,.drop{height:100%;display:flex;flex-direction:column} #main header{height:64px;background:#fff;display:flex;align-items:center;gap:10px;padding:0 16px}
#main .msgs{flex:1} #main footer{height:60px;background:#fff} [role=row]{display:block;height:72px;padding:20px;box-sizing:border-box}
[role=dialog]{position:fixed;inset:0;min-width:748px;background:#0008;z-index:1000}
</style></head><body><div id=app><div class=wrap><div data-testid=wa-web-main-screen></div></div></div><script>
const T={}; let opened=0, focuses=0, ignoreEscape=false;
const top_=document.querySelector('[data-testid=wa-web-main-screen]'); top_.style.height='100%';
function login(){top_.innerHTML='<div id=login style="width:600px">Scan the code</div>'}
function app(){top_.innerHTML='<div class=two><div class=over><div data-testid=drawer-left><span></span></div><div data-testid=drawer-middle><span></span></div></div>'+
 '<header class=rail data-testid=chatlist-header><button id=settings>S</button></header><div data-testid=drawer-fullscreen><span></span></div>'+
 '<div class=col><header data-testid=chatlist-header id=listhead>WhatsApp</header><div id=side><div id=pane-side role=grid><div role=row id=row1>Ana</div><div role=row id=row2>Bo</div></div></div></div>'+
 '<div class=conv><div data-testid=intro-panel>WhatsApp for computers</div></div><div data-testid=drawer-right class=right><span></span></div></div>';
 for(const r of document.querySelectorAll('[role=row]')) r.onclick=()=>chat(r.textContent)}
const conv=()=>document.querySelector('.conv');
function chat(n){opened++; conv().innerHTML='<div id=main><div class=drop data-testid=conversation-panel-file-drop-surface><header><b id=name>'+n+'</b><button id=call>Call</button></header><div class=msgs></div><footer><div contenteditable=true id=box style="width:200px;height:30px"></div></footer></div></div>'; const b=document.getElementById('box'), t=Date.now(); focuses=0; b.tabIndex=10;
 const again=()=>{if(b.isConnected&&Date.now()-t<3000){focuses++; b.focus()}}; b.addEventListener('blur',()=>setTimeout(again,5)); setTimeout(again,50)}
function noChat(){conv().innerHTML='<div data-testid=intro-panel>WhatsApp for computers</div>'}
const drawer=(d,x)=>{document.querySelector('[data-testid=drawer-'+d+'] span').innerHTML=x; if(d=='right'){const r=document.querySelector('.two,.three'); r.className=x?'three':'two'}};
function call(){const d=document.createElement('div'); d.dataset.testid='move_resize_component'; d.style='position:fixed;left:8px;bottom:8px;width:400px;height:120px;background:#123;z-index:600'; d.innerHTML='<button id=hang>Hang up</button>'; document.querySelector('.two,.three').append(d)}
const pressed=[], icon=t=>'<svg><title>'+t+'</title></svg>';
const key=(id,pic,names,off)=>'<button '+(names?'data-testid='+id+' ':'')+(off?'disabled ':'')+'data-id='+id+' onclick="pressed.push(this.dataset.id)">'+(names&&names!==2?'':icon(pic))+'x</button>';
function frame(inner){document.querySelector('[data-testid=move_resize_component]')?.remove(); call(); const d=document.querySelector('[data-testid=move_resize_component]'); d.innerHTML='<span data-testid=voip-call-participant-info-name>Zoe Q</span><div role=toolbar>'+inner+'</div>'}
function rings(names=1,off=0){frame(key('voip-reject-call-button','ic-call-end-filled',names)+key('voip-accept-call-button','ic-call-filled',names,off))}
function talks(names=1){frame(key('mute','ic-mic',names)+key('voip-end-call-button','ic-call-end-filled',names))}
function over(){document.querySelector('[data-testid=move_resize_component]')?.remove()}
let reply=false; const keys=[];
document.addEventListener('keydown',e=>{keys.push([e.key,e.which]); if(e.key!=='Escape'||ignoreEscape)return; if(reply){reply=false;return} noChat()});
login();
</script></body></html>`;

let failed = 0, passed = 0, child;
const test = async (name, f) => {
  try { await f(); passed++; console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + String(e.message).split("\n").slice(0, 6).join(" ")); }
};
const server = http.createServer((q, a) => { a.setHeader("content-type", "text/html"); a.end(PAGE); });
await new Promise(r => server.listen(0, "127.0.0.1", r));
const url = `http://127.0.0.1:${server.address().port}/`;

// The phone's own launcher, with this Firefox in place of the phone's
fs.mkdirSync(bin);
const put = (n, t) => fs.writeFileSync(path.join(bin, n), t, { mode: 0o755 });
put("firefox-esr", `#!/bin/sh\n[ "$1" = --version ] && exec "$REAL" --version\nexec "$REAL" --headless --remote-debugging-port 0 "$@"\n`);
put("gnome-session-inhibit", '#!/bin/sh\nwhile [ "$1" != firefox-esr ]; do shift; done\nexec "$@"\n');
// In place of the call screen: writes down what the add-on says, and says what a file tells it
const heard = path.join(tmp, "heard"), order = path.join(tmp, "order");
put("screen", `#!/usr/bin/env python3
import json, os, struct, sys, threading, time
log = open(${JSON.stringify(heard)}, "a", buffering=1)
def orders():
    while True:
        try:
            text = open(${JSON.stringify(order)}).read()
            os.unlink(${JSON.stringify(order)})
            sys.stdout.buffer.write(struct.pack("=I", len(text)) + text.encode())
            sys.stdout.buffer.flush()
        except OSError:
            time.sleep(0.02)
threading.Thread(target=orders, daemon=True).start()
log.write('{"program": "starts"}\\n')
while len(head := sys.stdin.buffer.read(4)) == 4:
    log.write(sys.stdin.buffer.read(struct.unpack("=I", head)[0]).decode() + "\\n")
log.write('{"program": "ends"}\\n')
`);
const hosts = path.join(tmp, ".mozilla/native-messaging-hosts");
fs.mkdirSync(hosts, { recursive: true });
const entry = JSON.parse(fs.readFileSync(path.join(app, "local.river.whatsapp_call.json"), "utf8"));
assert.equal(entry.path, "@APPDIR@/call-screen");
fs.writeFileSync(path.join(hosts, entry.name + ".json"), JSON.stringify({ ...entry, path: path.join(bin, "screen") }));
const said = () => { try { return fs.readFileSync(heard, "utf8").trim().split("\n").filter(Boolean).map(x => JSON.parse(x)); } catch { return []; } };
const says = async (f, what, ms = 5000) => { for (const t = Date.now(); Date.now() - t < ms;) { const x = said().find(f); if (x) return x; await sleep(30); } throw new Error("never said: " + what + " " + JSON.stringify(said())); };
const tell = x => { fs.writeFileSync(order + ".new", JSON.stringify(x)); fs.renameSync(order + ".new", order); };
put("pactl", "#!/bin/sh\nexit 0\n");
const env = { ...process.env, PATH: bin + ":" + process.env.PATH, REAL: firefox, XDG_DATA_HOME: data, HOME: tmp, MOZ_HEADLESS_WIDTH: "1080", MOZ_HEADLESS_HEIGHT: "2060" };
delete env.DISPLAY; delete env.WAYLAND_DISPLAY; delete env.DBUS_SESSION_BUS_ADDRESS;
if (process.env.UPGRADE) {      // the profile knows the add-on's version 1.1 already, which could not start a program
  const old = path.join(tmp, "old"), m = path.join(old, "phone-view/manifest.json");
  fs.cpSync(app, old, { recursive: true });
  const { permissions, ...rest } = JSON.parse(fs.readFileSync(m, "utf8"));
  fs.writeFileSync(m, JSON.stringify({ ...rest, version: "1.1", background: { scripts: ["zoom.js"] } }));
  const first = spawn(path.join(old, "whatsapp"), [url], { env, stdio: "ignore", detached: true });
  await new Promise(r => setTimeout(r, 8000));
  process.kill(-first.pid, "SIGTERM");
  await new Promise(r => setTimeout(r, 2500));
  assert.match(fs.readFileSync(path.join(data, "river-whatsapp/extensions.json"), "utf8"), /"version":"1\.1"/);
  // ... and the microphone was allowed once, before our "permissions" allowed it always
  const here = url.slice(0, -1);
  for (const f of ["whatsapp", "permissions"]) fs.writeFileSync(path.join(app, f), fs.readFileSync(path.join(app, f), "utf8").replace("https://web.whatsapp.com", here));
  fs.appendFileSync(path.join(app, "user.js"), 'user_pref("media.navigator.streams.fake", true);\n');
  execFileSync("python3", ["-I", "-c", `import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db: db.execute("INSERT INTO moz_perms (origin, type, permission, expireType, expireTime, modificationTime) VALUES (?, 'microphone', 3, 0, 0, 1)", (sys.argv[2],))`,
    path.join(data, "river-whatsapp/permissions.sqlite"), here]);
}
child = spawn(path.join(app, "whatsapp"), [url], { env, stdio: ["ignore", "ignore", "pipe"], detached: true });
const stop = () => { try { process.kill(-child.pid, "SIGKILL"); } catch {} };
process.on("exit", () => { stop(); fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); });
const guard = setTimeout(() => { console.log("FAIL: took over 120 s"); process.exit(1); }, 120000);
const ws = await new Promise((ok, no) => {
  let text = "";
  child.stderr.on("data", d => { text += d; const m = text.match(/WebDriver BiDi listening on (ws:\S+)/); if (m) ok(new WebSocket(m[1] + "/session")); });
  child.on("exit", () => no(new Error("Firefox ended: " + text.slice(-400))));
});
await new Promise(r => ws.addEventListener("open", r));
let n = 0; const waiting = new Map();
ws.addEventListener("message", m => { const d = JSON.parse(m.data); const w = waiting.get(d.id); if (w) { waiting.delete(d.id); d.type === "success" ? w[0](d.result) : w[1](new Error(d.error + " " + d.message)); } });
const send = (method, params = {}) => new Promise((ok, no) => { waiting.set(++n, [ok, no]); ws.send(JSON.stringify({ id: n, method, params })); });
await send("session.new", { capabilities: {} });
let context;
const sleep = ms => new Promise(r => setTimeout(r, ms));
for (let i = 0; i < 50 && !context; i++) { context = (await send("browsingContext.getTree")).contexts.find(c => c.url === url)?.context; if (!context) await sleep(100); }
const run = async x => {
  const r = await send("script.evaluate", { expression: `JSON.stringify((()=>{${x}})())`, target: { context }, awaitPromise: true });
  if (r.type !== "success") throw new Error(r.exceptionDetails.text);
  return r.result.value === undefined ? undefined : JSON.parse(r.result.value);
};
const until = async (x, what, ms = 3000) => { for (const t = Date.now(); Date.now() - t < ms;) { if (await run("return " + x)) return; await sleep(50); } throw new Error("never: " + what); };
const box = s => run(`const e=document.querySelector(${JSON.stringify(s)}); if(!e) return null; const b=e.getBoundingClientRect(); return {x:b.x,y:b.y,w:b.width,h:b.height,shown:e.checkVisibility({visibilityProperty:true})&&b.width>0}`);
const tap = async s => {
  const b = await box(s); assert.ok(b && b.shown, s + " is not there to tap");
  const x = Math.round(b.x + b.w / 2), y = Math.round(b.y + b.h / 2);
  await send("input.performActions", { context, actions: [{ type: "pointer", id: "f", parameters: { pointerType: "touch" }, actions: [{ type: "pointerMove", x, y }, { type: "pointerDown", button: 0 }, { type: "pause", duration: 40 }, { type: "pointerUp", button: 0 }] }] });
};
const top = () => run("return document.documentElement.dataset.phoneTop||null");
const width = () => run("return innerWidth");
const picture = async name => { if (process.argv[2]) fs.writeFileSync(path.join(process.argv[2], name + ".png"), Buffer.from((await send("browsingContext.captureScreenshot", { context })).data, "base64")); };
const fresh = async () => { await run("ignoreEscape=false; reply=false; keys.length=0; app(); return 1"); await until("document.documentElement.dataset.phoneTop==='list'", "the list"); await until("innerWidth<600", "the large page"); };

// Really opened, with a made-up microphone: navigator.permissions says "granted" for "always ask" as well
if (process.env.UPGRADE) await test("the microphone opens without a question, also after it was once allowed for one time", async () => {
  await run("navigator.mediaDevices.getUserMedia({audio:true}).then(s => { s.getTracks().forEach(x => x.stop()); return 'open'; }, e => e.name).then(x => { document.documentElement.dataset.microphone = x; }); return 1");
  await until("document.documentElement.dataset.microphone", "an answer; Firefox asks", 6000);
  assert.equal(await run("return document.documentElement.dataset.microphone"), "open");
});

// The size of the phone's page: 1080 x 1840 real pixels, at the 1.4 of user.js
const chrome = await run("return [outerWidth-innerWidth, outerHeight-innerHeight]");
const windowId = (await send("browser.getClientWindows")).clientWindows[0].clientWindow;
await send("browser.setClientWindowState", { clientWindow: windowId, state: "normal", width: Math.round(1080 / 1.4) + chrome[0], height: Math.round(1840 / 1.4) + chrome[1] });
await sleep(300);
let wide;
await test("sign-in page: not touched, not enlarged", async () => { await sleep(800); wide = await width(); assert.equal(await top(), null); assert.ok(Math.abs(wide - 771) < 4, "width " + wide); assert.equal(await box("#phone-back"), null); });
await test("list: fills the screen beside the bar, larger", async () => {
  await fresh(); const w = await width(), l = await box(".col"), r = await box(".rail");
  assert.ok(Math.abs(wide / w - 1.4) < 0.03, `${wide} -> ${w}`); assert.ok(r.shown); assert.ok(Math.abs(l.x + l.w - w) < 2 && l.x === 64, JSON.stringify(l)); assert.ok(!(await box(".conv")).shown);
  assert.equal(await run("return document.documentElement.scrollWidth<=innerWidth"), true); assert.ok(!(await box("#phone-back")).shown); await picture("list"); });
await test("chat: a tap on a row shows it alone, with Back over its header", async () => {
  await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await until("!document.querySelector('#phone-back').hidden", "Back");
  const w = await width(), c = await box("#main"), b = await box("#phone-back"), name = await box("#name"), call = await box("#call");
  assert.ok(c.x === 0 && Math.abs(c.w - w) < 2); assert.ok(!(await box(".rail")).shown && !(await box("#side")).shown); assert.ok(b.w >= 48 && b.y >= 0 && b.y + b.h <= 64); assert.ok(name.x >= b.x + b.w - 1); assert.ok(call.shown); await picture("chat"); });
// WhatsApp selects the box and selects it again whenever it is let go: no fight over it, it just takes no text yet
await test("keyboard: stays away when a chat opens, a tap on the box brings it", async () => {
  const typing = "document.activeElement.isContentEditable";
  await sleep(400); assert.equal(await run("return " + typing), false); assert.ok(await run("return focuses") <= 2, "selected " + await run("return focuses") + " times");
  await tap("#box"); await sleep(200); assert.equal(await run("return " + typing + " && document.activeElement.id"), "box");
  await send("input.performActions", { context, actions: [{ type: "key", id: "k", actions: [{ type: "keyDown", value: "h" }, { type: "keyUp", value: "h" }] }] });
  assert.equal(await run("return document.getElementById('box').textContent"), "h"); await run("keys.length=0; return 1"); });
await test("keyboard: stays away in the next chat too", async () => {
  await run("chat('Dora'); return 1"); await sleep(400); assert.equal(await run("return document.activeElement.isContentEditable"), false); });
await test("Back: the list again, and the chat is closed in WhatsApp", async () => {
  await tap("#phone-back"); await until("document.documentElement.dataset.phoneTop==='list'", "the list"); assert.equal(await run("return !!document.getElementById('main')"), false);
  assert.deepEqual(await run("return keys[0]"), ["Escape", 27]); assert.ok(!(await box("#phone-back")).shown); });
await test("Back while a reply is begun: the second Escape closes the chat", async () => {
  await tap("#row2"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await run("reply=true; return 1"); await until("!document.querySelector('#phone-back').hidden", "Back"); await tap("#phone-back"); await until("document.documentElement.dataset.phoneTop==='list' && !document.getElementById('main')", "the list"); });
await test("Back although WhatsApp ignores the key, and the same chat again", async () => {
  await fresh(); await run("ignoreEscape=true; return 1"); await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await until("!document.querySelector('#phone-back').hidden", "Back"); await tap("#phone-back"); await until("document.documentElement.dataset.phoneTop==='list'", "the list");
  await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat again"); });
await test("call window: under the header, all of it on the screen, chat and list", async () => {
  await fresh(); await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await run("call(); return 1"); await sleep(250);
  const w = await width(), c = await box("[data-testid=move_resize_component]"), b = await box("#phone-back");
  assert.ok(c.shown && c.x === 8 && Math.abs(c.w - (w - 16)) < 2 && c.y === 72 && c.h === 120, JSON.stringify(c)); assert.ok(b.shown && b.y + b.h <= c.y); assert.ok((await box("#hang")).shown); await picture("call");
  await tap("#phone-back"); await until("document.documentElement.dataset.phoneTop==='list'", "the list"); assert.ok((await box("[data-testid=move_resize_component]")).shown); });
await test("settings: over the list; a chat opened from there lies on top", async () => {
  await fresh(); await run("drawer('left','<div role=listitem id=arch>Archived</div>'); return 1"); await until("document.documentElement.dataset.phoneTop==='left'", "the drawer");
  const w = await width(), l = await box("[data-testid=drawer-left]"); assert.ok(l.shown && l.x === 64 && Math.abs(l.x + l.w - w) < 2, JSON.stringify(l)); assert.ok((await box(".rail")).shown); await picture("settings");
  await run("chat('Cleo'); return 1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); assert.ok(!(await box("[data-testid=drawer-left]")).shown); });
await test("a page of the bar: shown, although WhatsApp's welcome panel and a second list sit in the drawers", async () => {
  await fresh(); await run("conv().innerHTML=''; drawer('middle','<section data-testid=intro-panel>WhatsApp</section>'); drawer('left','<div id=side><div role=listitem id=calls>Calls</div></div>'); return 1"); await until("document.documentElement.dataset.phoneTop==='left'", "the page"); await sleep(250);
  const w = await width(), l = await box("[data-testid=drawer-left]"); assert.ok(l.shown && l.x === 64 && Math.abs(l.x + l.w - w) < 2, JSON.stringify(l)); assert.ok(!(await box("[data-testid=drawer-middle]")).shown);
  assert.equal(await run("return document.elementFromPoint(300,300).closest('[data-testid=drawer-left]')!==null"), true);
  assert.deepEqual(await run("return [...document.querySelectorAll('[data-phone=list]')].map(x=>x.className)"), ["col"]);
  await run("drawer('left',''); drawer('middle',''); noChat(); return 1"); await until("document.documentElement.dataset.phoneTop==='list'", "the list"); assert.ok(!(await box(".conv")).shown); });
await test("contact page: the whole screen, no Back of ours; closing it shows the chat", async () => {
  await fresh(); await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await run("drawer('right','<header><button id=x>x</button></header>'); return 1"); await until("document.documentElement.dataset.phoneTop==='right'", "the page");
  const w = await width(), r = await box("[data-testid=drawer-right]"); assert.ok(r.shown && r.x === 0 && Math.abs(r.w - w) < 2, JSON.stringify(r)); assert.ok(!(await box("#phone-back")).shown); await run("drawer('right',''); return 1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); });
await test("photo before sending: the whole screen", async () => {
  await fresh(); await tap("#row1"); await until("document.documentElement.dataset.phoneTop==='chat'", "the chat"); await run("drawer('middle','<div data-testid=media-editor>photo</div>'); return 1"); await until("document.documentElement.dataset.phoneTop==='middle'", "the photo");
  const w = await width(), m = await box("[data-testid=drawer-middle]"); assert.ok(m.shown && m.x === 0 && Math.abs(m.w - w) < 2, JSON.stringify(m)); });
await test("question: fits, Back is out of the way and does not answer it", async () => {
  await fresh(); await tap("#row1"); await until("!document.querySelector('#phone-back').hidden", "Back"); await run("const d=document.createElement('div'); d.setAttribute('role','dialog'); d.id='ask'; document.body.append(d); return 1"); await until("document.querySelector('#phone-back').hidden", "Back away");
  assert.ok((await box("#ask")).w <= (await width()) + 1); await run("document.getElementById('ask').remove(); return 1"); await until("!document.querySelector('#phone-back').hidden", "Back again"); });
await test("WhatsApp changes its names: the normal wide page, its normal size", async () => {
  await fresh(); await run("document.querySelector('.two').className='xyz'; document.querySelector('.xyz').append(document.createElement('i')); return 1"); await until("!document.documentElement.dataset.phoneTop", "off"); await until("innerWidth>700", "the normal size");
  assert.equal(await run("return document.querySelectorAll('[data-phone]').length"), 0); assert.ok((await box(".conv")).shown && (await box("#side")).shown); assert.equal(await box("#phone-back"), null); });
await test("signed out: off again", async () => { await fresh(); await run("login(); return 1"); await until("!document.documentElement.dataset.phoneTop && innerWidth>700", "off"); });
// --- calls
const presses = () => run("return pressed");
const begin = async (names = 1) => { fs.rmSync(heard, { force: true }); await fresh(); await run(`pressed.length=0; rings(${names}); return 1`); return says(x => x.call === "ringing", "ringing"); };
const finish = async () => { await run("over(); return 1"); await says(x => x.call === "none", "none"); await says(x => x.program === "ends", "the end", 8000); };
await test("call: rings on the call screen, with the name; Answer presses WhatsApp's own button once", async () => {
  const c = await begin(); assert.equal(c.name, "Zoe Q"); assert.equal(c.by, "name"); assert.equal(c.video, false); assert.ok(c.id.length > 30);
  await sleep(500); assert.deepEqual(await presses(), [], "pressed by itself");
  tell({ press: "accept", id: c.id }); await until("pressed.length", "the press", 7000); assert.deepEqual(await presses(), ["voip-accept-call-button"]);
  tell({ press: "accept", id: c.id }); await says(x => x.failed === "accept", "the second press refused"); assert.deepEqual(await presses(), ["voip-accept-call-button"]);
  await run("talks(); return 1"); const a = await says(x => x.call === "active", "active"); assert.equal(a.id, c.id);
  tell({ press: "end", id: c.id }); await until("pressed.length===2", "hanging up"); assert.equal((await presses())[1], "voip-end-call-button"); await finish(); });
await test("call: Decline, and WhatsApp redrawing the window is no end", async () => {
  const c = await begin(); await run("over(); setTimeout(rings, 200); return 1"); await sleep(1200); assert.ok(!said().some(x => x.call === "none")); assert.equal(said().filter(x => x.call === "ringing").length, 1);
  tell({ press: "decline", id: c.id }); await until("pressed.length", "the press"); assert.deepEqual(await presses(), ["voip-reject-call-button"]); await finish(); });
await test("call: a press for an earlier call does nothing", async () => {
  const old = await begin(); await finish(); const c = await begin(); assert.notEqual(old.id, c.id);
  tell({ press: "accept", id: old.id }); await says(x => x.failed, "refused", 7000); assert.deepEqual(await presses(), []); await finish(); });
await test("call: WhatsApp's names are gone, the pictures do", async () => {
  const c = await begin(0); assert.equal(c.by, "picture"); await run("talks(0); return 1"); await says(x => x.call === "active", "active"); await finish(); });
await test("call: the name comes later, and another caller is another call", async () => {
  fs.rmSync(heard, { force: true }); await fresh(); await run("rings(); document.querySelector('[data-testid=voip-call-participant-info-name]').textContent=''; return 1");
  const a = await says(x => x.call === "ringing" && x.name === "", "ringing without a name");
  await run("document.querySelector('[data-testid=voip-call-participant-info-name]').textContent='Yan'; return 1"); assert.equal((await says(x => x.name === "Yan", "the name")).id, a.id);
  await run("over(); rings(); return 1"); assert.notEqual((await says(x => x.name === "Zoe Q", "the next caller")).id, a.id); await finish(); });
await test("call: the page twice says it is over, then the next one rings: its screen stays", async () => {
  await begin(); await run("over(); return 1"); await says(x => x.call === "none", "none"); await sleep(1300);
  await run("rings(); return 1"); await sleep(400); await run("over(); return 1"); await sleep(1000); await run("rings(); return 1"); await sleep(4000);
  assert.ok(!said().some(x => x.program === "ends"), "ended while it rang"); await finish(); });
await test("call: two Answer buttons: not ours to choose", async () => {
  fs.rmSync(heard, { force: true }); await fresh(); await run("rings(); const b=document.querySelector('[data-testid=voip-accept-call-button]'); b.after(b.cloneNode(true)); b.closest('[role=toolbar]').append(b.cloneNode(true)); return 1"); await sleep(1500); assert.deepEqual(said(), []); await run("over(); return 1"); });
await test("call made here: stays in WhatsApp's window, no program is started", async () => {
  fs.rmSync(heard, { force: true }); await fresh(); await run("talks(); return 1"); await sleep(1500); assert.deepEqual(said(), []); await run("over(); return 1"); await sleep(900); });
await test("call: the page goes away while it rings, the call screen too", async () => {
  await begin(); await send("browsingContext.reload", { context, wait: "complete" }); await says(x => x.call === "none", "none"); await says(x => x.program === "ends", "the end", 8000); });
clearTimeout(guard);
console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
