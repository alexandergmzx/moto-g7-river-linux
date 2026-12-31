// SPDX-License-Identifier: MIT
// Read at every start by the WhatsApp profile only; see the script "whatsapp".
user_pref("general.useragent.override", "Mozilla/5.0 (X11; Linux x86_64; rv:@VERSION@.0) Gecko/20100101 Firefox/@VERSION@.0");
user_pref("layout.css.devPixelsPerPx", "1.4");             // the page is made for a wide window
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);    // userChrome.css: Firefox's own controls stay big
user_pref("media.autoplay.default", 0);                     // the ringtone of an incoming call
user_pref("media.block-autoplay-until-in-foreground", false);    // ... also when WhatsApp was opened with the screen dark
user_pref("toolkit.startup.max_resumed_crashes", -1);       // no question about a safe mode after crashes
user_pref("permissions.manager.defaultsUrl", "file://@HERE@/permissions");    // microphone and camera without a question, for WhatsApp's page only
user_pref("media.getusermedia.aec_enabled", true);          // echo, noise and level of the microphone
user_pref("media.getusermedia.noise_enabled", true);
user_pref("media.getusermedia.agc_enabled", true);
user_pref("browser.startup.homepage", "https://web.whatsapp.com/");
user_pref("browser.startup.page", 1);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("signon.rememberSignons", false);
user_pref("webgl.disabled", true);                         // the page's 3D graphics hang the whole window on River
user_pref("media.hardware-video-decoding.enabled", false);  // River's video decoder gives no picture: the other side of a video call stayed black
user_pref("xpinstall.signatures.required", false);         // our own add-on "phone view", in this profile only
user_pref("extensions.autoDisableScopes", 0);              // ... and it is on without a question
