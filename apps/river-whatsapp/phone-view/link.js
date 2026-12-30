// SPDX-License-Identifier: MIT
/* Between WhatsApp's page (call.js) and the phone's call screen (../call-screen). That program is started when a call
   rings and ended after the call; without it everything stays as before, in WhatsApp's window. */
"use strict";
(() => {
  const PROGRAM = "local.river.whatsapp_call";
  const FRONT_MS = 6000;
  let program = null, page = null, ending = 0;

  function end() {
    clearTimeout(ending);
    ending = 0;
    if (program) program.disconnect();
    program = page = null;
  }

  // Firefox gives the microphone only to the window in front, and WhatsApp declines a call that gets none for ten
  // seconds. So Answer waits until the call screen has brought WhatsApp to the front (behind itself).
  async function inFront(tab, behind) {
    for (let t = Date.now(), asked = t; Date.now() - t < FRONT_MS;) {
      const [w, now] = await Promise.all([browser.windows.get(tab.windowId), browser.tabs.get(tab.id)]);
      if (w.focused && now.active) return true;
      if (Date.now() - asked > 1000) { asked = Date.now(); behind(); }
      await new Promise(done => setTimeout(done, 100));
    }
    return false;
  }

  function start() {
    const mine = program = browser.runtime.connectNative(PROGRAM);
    mine.onDisconnect.addListener(() => { if (program === mine) program = null; });
    mine.onMessage.addListener(async message => {
      if (program !== mine || !page || !["accept", "decline", "end"].includes(message.press)) return;
      const to = page;
      if (message.press === "accept" && !await inFront(to.sender.tab, () => mine.postMessage({ behind: message.id })).catch(() => false)) {
        if (program === mine) mine.postMessage({ failed: "front", id: message.id });
      } else if (page === to) to.postMessage({ press: message.press, id: message.id });
    });
  }

  browser.runtime.onConnect.addListener(port => {
    if (port.name !== "call" || port.sender.id !== browser.runtime.id || port.sender.frameId !== 0 || !port.sender.tab) return;
    const say = message => {
      if (message.call === "ringing") {
        page = port;
        if (!program) start();
      }
      if (port !== page || !program) return;        // a call made here stays in WhatsApp's window
      clearTimeout(ending);
      ending = 0;
      program.postMessage(message);
      if (message.call === "none") ending = setTimeout(end, 3000);      // time to darken the screen
    };
    port.onMessage.addListener(say);
    port.onDisconnect.addListener(() => say({ call: "none" }));     // the page is gone, and the call with it
  });
})();
