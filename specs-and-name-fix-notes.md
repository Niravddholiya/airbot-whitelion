# AirBot: confirmed Q04 / Q08 / Q04 Pro specs, matte black metal finish, Whitelion name variants (26 Dec 2026)

## Panel specs (confirmed by Whitelion, from the AirQube 2026 deck, with the finish changed to metal)
- Q04, Q08 and Q04 Pro now come in a matte black metal finish (metal instead of glass). Everything else is as in the deck.
- Q04: matte black metal finish; 4 relays (16A) or custom scenes; two-way linkage, memory recall.
- Q08: matte black metal finish; 4 switches (16A) + 4 scenes; motion wake-up, haptic feedback; custom icons and names.
- Q04 Pro: matte black metal finish; integrated TFT smart display; 4 relays (10A) + 4 scenes; 4 dimming + 3 curtain groups.
- Z04 unchanged: 4-inch HD touch display, Zigbee, 4 relay + 8 virtual controls, 12 scenes, 4 dimming groups, 3 curtain groups, 1 AC, 10 A relays. No material is stated for Z04.

## Knowledge base
- 03 rewritten with the confirmed specs and re-enabled (it had been disabled).
- 30: "designed in glass" and "glass push-button panel" changed to matte black metal; confirmed panel specs added.
- 13 and 24: finish and confirmed comparison added. 01, 02 and 09: finish line added.
- Remaining "glass" mentions are unrelated: AirGlass series name, Quartz / AirTouch glass panels, hotel panel finishes, Q91 socket "premium black glass".
- The core identity marker keyword on doc 00 is unchanged (3 segments).

## Whitelion name variants
- stt/stt_proxy.py normalises voice transcripts: White Lion, White Line, Whitelioen, Whiteleon, White Lioen, White Leon, Whitelyon, White Lyon, Whitelin, White Lin and Hindi/Gujarati forms (व्हाइट लाइन, व्हाइट लायन, वाइट लाइन, વાઈટ લાઈન, વ્હાઈટ લાઈન, વ્હાઈટ લાયન, ...) become "Whitelion".
- web/app.js normalises typed and voice questions the same way before showing and sending them, and the search hint maps "Whitelion".
- The system prompt tells the bot to treat every close phonetic variant as Whitelion and answer naturally without commenting on spelling, and states the matte black metal finish and confirmed specs.

Backups: /root/airbot-backups/pre-specs-fix-20261226/ on the server.
