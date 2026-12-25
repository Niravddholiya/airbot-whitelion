# AirBot context fix (26 Dec 2026)

## Problem
Nirav asked by voice in Gujarati: "AirQube ન કઈ રીતે હોયી છે અને કઈ રીતે પ્લાનિંગ કરી શકાય એક ઘરમાં અને શું કોસ્ટિંગ આવે" (after "White Line વીસે જણાઓ મને").
AirBot answered that AirQube improves the air quality of the home and mentioned air purification and humidification.

## Root cause
- The page appended "[Voice language: Gujarati]" to voice questions. Dify's economical (jieba keyword) index extracted the keyword "Voice" from that note, so retrieval returned voice-control chunks (voice control, AirCurtain features, integrations) instead of the "What is AirQube" content.
- jieba splits Hindi and Gujarati script into single characters, so questions written only in Hindi/Gujarati script (e.g. "एयरक्यूब क्या है?") produced no keywords and retrieved nothing.
- Even for "What is AirQube?", 50 chunks share the keyword "AirQube" and ties are returned in index order, so the definition chunk (01, segment 2) was outside the top results.
- The system prompt did not state what AirQube is, so with weak context the model guessed from the word "Air".

## Fix
- web/app.js: voice note renamed to "[Spoken reply: ...]"; every question gets a hidden "[Hint: wlcoreidentity, ...]" with English search terms mapped from English, Hindi, Gujarati and romanised words (including "White Line" -> Whitelion). Hidden notes are stripped from displayed questions, titles and answers.
- KB: new 00-airqube-whitelion-identity.md whose segments carry the keyword "wlcoreidentity", so the identity chunks are always retrieved. New 25-31: company overview, product portfolio (Posh, Quartz, AirTouch, AirGlass, AirLock, AirSensor, AirBlaster, AirCurtain, AirDriver, accessories, apps), AirHome Pro (whitelion.in/airhome-pro), brand philosophy (Company Brand Guide, Sales and Marketing Playbooks), Hotel Management System, AirQube 2026 series, Why choose Whitelion proof points.
- System prompt (dify-system-prompt-live.txt): full Whitelion scope, firm AirQube identity (never an air purifier), Whitelion brand philosophy as the lens for answers and ideas without quoting internal guides, no invented prices, ideas only from KB capabilities.
- Retrieval top_k raised from 4 to 6.
- 03-panels-q04-q08-q04pro-z04.md remains disabled.

Note: the "wlcoreidentity" keyword was added to the 00 segments through the Dify segment editor. If that document is re-saved or re-indexed, re-add the keyword "wlcoreidentity" to its segments.
