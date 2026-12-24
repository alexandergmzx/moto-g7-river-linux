"""Shared translation table and lookup for the spirit level."""

_T = {
    "title":    {"de": "Wasserwaage",          "en": "Spirit Level"},
    "level":    {"de": "eben",                 "en": "level"},
    "slight":   {"de": "leicht geneigt",       "en": "slightly tilted"},
    "tilted":   {"de": "geneigt",              "en": "tilted"},
    "cal_done": {"de": "Nullpunkt gesetzt",    "en": "Zero point set"},
    "s_ttl":    {"de": "Einstellungen",        "en": "Settings"},
    "s_appear": {"de": "Darstellung",          "en": "Appearance"},
    "s_theme":  {"de": "Design",               "en": "Theme"},
    "s_t_auto": {"de": "Automatisch",          "en": "Automatic"},
    "s_t_lt":   {"de": "Hell",                 "en": "Light"},
    "s_t_dk":   {"de": "Dunkel",               "en": "Dark"},
    "s_lang":   {"de": "Sprache",              "en": "Language"},
    "cal_tap":  {"de": "Bildschirm antippen – Nullpunkt setzen",
                 "en": "Tap screen to set zero point"},
    # spirit level calibration dialog
    "dlg_lvl_ttl":  {"de": "Wasserwaage kalibrieren", "en": "Calibrate Spirit Level"},
    "dlg_lvl_body": {"de": "Gerät in die Referenzlage bringen, dann den Bildschirm "
                           "antippen, um den Nullpunkt zu setzen.",
                     "en": "Place the device in the reference position, then tap "
                           "the screen to set the zero point."},
    # spirit level calibration done dialog
    "dlg_done_ttl":  {"de": "Kalibrierung abgeschlossen", "en": "Calibration Complete"},
    "dlg_done_body": {"de": "Der Nullpunkt wurde erfolgreich gesetzt.",
                      "en": "The zero point has been set successfully."},
    # py3-cairo is not installed
    "pkg_ttl":  {"de": "Das Paket py3-cairo fehlt", "en": "The package py3-cairo is missing"},
    "pkg_body": {"de": "Die Wasserwaage kann ohne dieses Paket nichts zeichnen. "
                         "Bitte installieren und die App neu öffnen.",
                 "en": "The spirit level cannot draw without it. Install the package, then open the app again."},
    # sensor messages
    "no_ttl":  {"de": "Kein Bewegungssensor", "en": "No motion sensor"},
    "no_body": {"de": "Der Beschleunigungssensor wurde nicht gefunden. Neue Suche alle 2 Sekunden.",
                "en": "The accelerometer was not found, so there is nothing to show. Looking again every 2 seconds."},
    "bad_ttl":  {"de": "Der Bewegungssensor antwortet nicht", "en": "The motion sensor does not answer"},
    "bad_body": {"de": "Neuer Versuch alle 2 Sekunden.", "en": "Trying again every 2 seconds."},
    "wait_ttl": {"de": "Warten auf den Bewegungssensor", "en": "Waiting for the motion sensor"},
    "cal_hold": {"de": "Stillhalten …", "en": "Keep the phone still …"},
    "cal_own":  {"de": "Eigener Nullpunkt aktiv", "en": "Measured from your own zero point"},
}


def _(key, lang):
    return _T.get(key, {}).get(lang, key)
