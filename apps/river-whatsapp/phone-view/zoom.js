// SPDX-License-Identifier: MIT
// The page is enlarged only while one pane fills the screen. The sign-in page and WhatsApp's own wide view keep the size
// of user.js, in which they fit.
"use strict";
const LARGE = 1.4;
browser.runtime.onMessage.addListener((message, sender) => {
  if (sender.tab && typeof message.phoneView === "boolean")
    return browser.tabs.setZoom(sender.tab.id, message.phoneView ? LARGE : 1);
});
