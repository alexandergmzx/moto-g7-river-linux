// SPDX-License-Identifier: MIT
/* WhatsApp Web shows the chats and one chat side by side. This shows one of them at a time.
   It marks WhatsApp's panes with data-phone attributes, says on <html> which one is on top, and adds a Back button;
   view.css does the rest. The panes are found by the names WhatsApp gives them for its own use (#side, #main,
   data-testid), never by its generated class names. If one is missing, every mark goes and the normal page is back. */
"use strict";
(() => {
  const html = document.documentElement;
  const NAMES = { left: "drawer-left", middle: "drawer-middle", right: "drawer-right", full: "drawer-fullscreen" };
  const find = (id, from = document) => from.querySelector(`[data-testid="${id}"]`);
  const filled = drawer => !!drawer && !!drawer.querySelector("span > *");      // a closed drawer holds empty spans only
  let root = null, on = null;
  let conversation = null;                                      // the place of the chat, also while it is empty
  let hadChat = false, hadLeft = false, last = "list";          // what opened last lies on top
  let stayOnList = false;                                       // Back was pressed, but WhatsApp kept the chat open

  const childOf = (parent, node) => {
    while (node && node.parentElement !== parent) node = node.parentElement;
    return node;
  };
  const mark = (node, name) => { if (node && node.dataset.phone !== name) node.dataset.phone = name; };

  function panes() {
    // A page of the bar (calls, settings) has a list and a welcome panel of its own, in the drawers: not those
    const outside = what => [...document.querySelectorAll(what)].find(x => !x.closest('[data-testid^="drawer-"]'));
    const side = outside('[id="side"]');
    const top = side && side.closest(".two, .three");
    if (!top) return null;
    const list = childOf(top, side);
    const main = document.getElementById("main");
    const chat = childOf(top, main || outside('[data-testid="intro-panel"]')) || (conversation && conversation.parentElement === top ? conversation : null);
    conversation = chat;
    const rail = [...top.children].find(x => x.tagName === "HEADER");
    if (!list || chat === list || (main && !chat)) return null;
    const found = { top, list, main, chat, rail, header: main && main.querySelector("header") };
    for (const [name, id] of Object.entries(NAMES)) found[name] = find(id, top);
    return found;
  }

  function off() {
    openBox();
    for (const x of document.querySelectorAll("[data-phone]")) delete x.dataset.phone;
    delete html.dataset.phoneTop;
    button.remove();
    root = null;
  }

  function which(p) {
    const chat = !!p.main, left = filled(p.left);
    if (chat && !hadChat) { last = "chat"; stayOnList = false; }
    if (left && !hadLeft) last = "left";
    hadChat = chat; hadLeft = left;
    // The middle one is the empty right half of a wide screen while the left one is open, except when a photo is being sent
    if (filled(p.middle) && (!left || p.middle.querySelector('[data-testid^="media-"]'))) return "middle";
    if (filled(p.right)) return "right";
    if (left && (last === "left" || !chat || stayOnList)) return "left";
    if (filled(p.full)) return "full";
    return chat && !stayOnList ? "chat" : "list";
  }

  function update() {
    const p = panes();
    if (!p) off();
    else {
      if (root !== p.top) { root = p.top; mark(root, "root"); }
      for (let x = root.parentElement; x && x !== document.body; x = x.parentElement) mark(x, "around");
      const current = new Set([p.top, p.list, p.chat, p.rail, p.header, ...Object.keys(NAMES).map(name => p[name])]);
      for (const x of root.querySelectorAll("[data-phone]")) if (!current.has(x)) delete x.dataset.phone;
      for (const name of ["list", "chat", "rail", "header", ...Object.keys(NAMES)]) mark(p[name], name);
      const now = which(p);
      if (html.dataset.phoneTop !== now) html.dataset.phoneTop = now;
      placeBack(p, now);
    }
    if (on !== !!p) {
      on = !!p;
      browser.runtime.sendMessage({ phoneView: on }).catch(() => {});
    }
  }

  // --- Back
  const button = document.createElement("button");
  button.id = "phone-back";
  button.type = "button";
  button.setAttribute("aria-label", "Back");
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg"), line = document.createElementNS(NS, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  line.setAttribute("d", "M20 12H5M11 5l-7 7 7 7");
  svg.append(line);
  button.append(svg);

  function placeBack(p, now) {
    if (button.parentNode !== document.body) document.body.append(button);
    const header = now === "chat" && p.header;
    const box = header && header.getBoundingClientRect();
    let show = !!box && box.height > 0;
    if (show) {
      // Not over a picture, a menu or a question that covers the chat
      const seen = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      show = !seen || header.contains(seen) || button.contains(seen);
      const top = Math.round(box.top + (box.height - 48) / 2) + "px";
      if (button.style.top !== top) button.style.top = top;
    }
    if (button.hidden === show) button.hidden = !show;
  }

  const escape = () => {        // WhatsApp's own key for closing a chat
    const key = { key: "Escape", code: "Escape", keyCode: 27, which: 27, bubbles: true, cancelable: true };
    const at = document.getElementById("main") || document.body;
    at.dispatchEvent(new KeyboardEvent("keydown", key));
    at.dispatchEvent(new KeyboardEvent("keyup", key));
  };
  const covered = () => !!document.querySelector('[role="dialog"], [role="alertdialog"]');
  const wait = ms => new Promise(done => setTimeout(done, ms));
  let going = false;
  button.addEventListener("click", async event => {
    event.preventDefault();
    event.stopPropagation();
    if (going) return;
    going = true;
    if (document.activeElement) document.activeElement.blur();
    // The first one may only end a reply; a question that came up is never answered with it
    for (let i = 0; i < 2 && document.getElementById("main") && !covered(); i++) {
      escape();
      for (let t = 0; t < 6 && document.getElementById("main"); t++) await wait(50);
    }
    if (document.getElementById("main") && !covered()) stayOnList = true;
    going = false;
    update();
  });
  // The same chat again, after a Back that did not close it
  document.addEventListener("click", event => {
    if (stayOnList && event.target.closest && event.target.closest('#pane-side [role="row"], #pane-side [role="listitem"], [data-phone="left"] [role="listitem"]')) {
      stayOnList = false;
      last = "chat";
      soon();
    }
  }, true);

  // --- WhatsApp puts the cursor into the message box of each chat, and again whenever it is taken out; that brings the
  // phone's keyboard up. So the box of a chat that opens takes no text until the first touch below the messages.
  const seen = new WeakSet();
  let shut = null;
  function shutBox() {
    const box = document.querySelector('#main footer [contenteditable="true"]');
    if (!box || seen.has(box)) return;
    seen.add(box);
    shut = box;
    box.contentEditable = "false";
  }
  function openBox() {
    if (!shut) return;
    const box = shut;
    shut = null;
    if (document.activeElement === box) box.blur();      // the touch selects it anew, now with the keyboard
    box.contentEditable = "true";
  }
  document.addEventListener("pointerdown", event => {
    if (shut && event.target.closest && event.target.closest("#main footer")) openBox();
  }, true);

  // --- at most ten looks a second
  let timer = 0;
  function soon() {
    if (!timer) timer = setTimeout(() => { timer = 0; update(); }, 100);
  }
  // A chat that opens is seen at once: its cursor comes in the same moment
  new MutationObserver(() => {
    if (root) shutBox();
    if (!hadChat && document.getElementById("main")) { clearTimeout(timer); timer = 0; update(); } else soon();
  }).observe(html, { childList: true, subtree: true });
  addEventListener("resize", soon);
  update();
})();
