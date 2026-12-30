// SPDX-License-Identifier: MIT
/* A call in WhatsApp's page, told to the phone's own call screen (../call-screen, through link.js), and the press on
   WhatsApp's own button when a finger touched the button there. The buttons are found by the names WhatsApp gives them
   for its own use, or else by their pictures; never by their labels, which are translated. */
"use strict";
(() => {
  const named = id => [...document.querySelectorAll(`[data-testid="${id}"]`)].filter(x => x.checkVisibility());
  const pictured = (bar, ...icons) => [...bar.querySelectorAll('button, [role="button"]')].filter(x =>
    x.checkVisibility() && [...x.querySelectorAll("svg title")].some(t => icons.includes(t.textContent.trim())));
  const only = found => found.length === 1 ? found[0] : null;       // two of a kind: not sure which, so none

  function look() {
    let accept = only(named("voip-accept-call-button")), decline = only(named("voip-reject-call-button")), by = "name";
    let end = only(named("voip-end-call-button"));
    if (!accept && !end) {
      by = "picture";
      for (const bar of document.querySelectorAll('[data-testid="move_resize_component"], [role="application"] [role="toolbar"]')) {
        const no = only(pictured(bar, "ic-call-end-filled"));
        const yes = only(pictured(bar, "ic-call-filled"));      // a video call's camera could be a switch as well
        if (no && yes) { accept = yes; decline = no; break; }
        if (no) end = no;
      }
    }
    if (accept && decline) return { call: "ringing", accept, decline, by };
    return end ? { call: "active", end, by } : { call: "none" };
  }

  let port = null, told = "none", toldName = "", id = null, gone = 0;
  function tell(message) {
    if (!port) {
      port = browser.runtime.connect({ name: "call" });
      port.onMessage.addListener(press);
      port.onDisconnect.addListener(() => { port = null; });
    }
    port.postMessage(message);
  }

  function update() {
    const now = look();
    if (now.call === "none" && told !== "none") {       // WhatsApp may be redrawing it: gone only if it stays away
      if (!gone) gone = setTimeout(() => { gone = 0; if (look().call === "none") { told = "none"; tell({ call: "none", id }); } else update(); }, 700);
      return;
    }
    clearTimeout(gone);
    gone = 0;
    if (now.call === told && now.call !== "ringing") return;
    const who = named("voip-call-participant-info-name")[0], name = who ? who.textContent.trim().slice(0, 80) : "";
    if (now.call === told && (!name || name === toldName)) return;
    // A press counts for one call only. The name may come a moment after the buttons; another name is another call
    if (now.call === "ringing" && (now.call !== told || toldName)) id = crypto.randomUUID();
    told = now.call;
    toldName = name;
    tell({ call: told, id, by: now.by, name,
           video: !!document.querySelector('[data-testid="voip-container-incoming-video-call"]') });
  }

  let pressed = null;
  function press(message) {
    const now = look(), button = { accept: now.accept, decline: now.decline, end: now.end }[message.press];
    const what = message.press + message.id;
    const right = message.id === id && button && !button.disabled && pressed !== what;
    if (right) { pressed = what; button.click(); }
    else tell({ failed: String(message.press), id: message.id });
  }

  // at most ten looks a second, the first one at once
  let timer = 0, last = 0;
  new MutationObserver(() => {
    if (timer) return;
    const wait = last + 100 - Date.now();
    if (wait <= 0) { last = Date.now(); update(); }
    else timer = setTimeout(() => { timer = 0; last = Date.now(); update(); }, wait);
  }).observe(document.documentElement, { childList: true, subtree: true });
  update();
})();
