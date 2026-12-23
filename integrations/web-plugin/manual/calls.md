---
id: calls
title: Phone calls: making them, listening in, reports
audience: both
status: proven
keywords: [phone, call, calling, call me, callme, llamame, orders by phone, voice order, by voice, spanish, bilingual, voicemail, missed call, dial, pharmacy, clinic, hold, phone menu, ivr, transcript, summary, listen, take over, callapprove, callreport]
commands: [/callapprove, /callreview, /callcancel, /callquiet, /callreport, /calltranscript, /calltest, /callme, /llamame, /callstatus, /callend, /voicemail]
tools: [phone_prepare_call, phone_review_call, phone_call_status, phone_read_call, phone_list_calls, phone_press_keys, phone_call_me]
since: 0.3.0
---
## What it does
The assistant calls a business for you, follows a brief you approved (what to ask, what it may say, what it must not agree to), and sends you a summary and transcript.

## How to use it
1. Ask: "Call the pharmacy and ask if my refill is ready", with the number or the business name.
2. You get the call card: number, purpose, what it may share. Approve with `/callapprove ID CODE` (10 minutes). `/callreview ID` shows it again; `/callcancel ID` drops it.
3. It works through phone menus (keypad presses) and waits on hold.
- **On the line:** the assistant listens first and speaks once someone answers (say "Hello?"). A phone's call screening gets one short sentence, never the message; it then waits for the person. Voicemail follows the rule on the call card. It finishes its last sentence before it hangs up.
4. After the call: the summary arrives by itself; `/callreport ID` and `/calltranscript ID` fetch them again. A report never redials.
- **Listen-in:** on listen-in calls `/callquiet` makes the assistant stop talking and only transcribe while you take over.
- `/callstatus ID` shows where a call stands; `/callend ID` hangs up.
- **Line test** (owner only): `/calltest` prepares a short private test call; it comes as a call card like any other.
- **Phone page (0.57.4):** Dashboard › Setup › Phone connects your own Twilio account (Account SID and Auth Token, checked with Twilio, kept on the server only), lists or buys the assistant's number (price shown, passkey approval) and chooses it. **Turn on calls** (needs your own cell number and an OpenAI key) checks everything, installs the phone service, restarts the assistant and points the number at the server, in about 5 minutes; if a step fails, everything goes back as it was. The same page turns calls off. The greeting is in your language. In the console: `sudo procurator calls on`. Its Voicemail card shows your carrier's forwarding code to type on your cell (Verizon, T-Mobile; others get general steps).
- **Orders by phone** (voice 0.10.0): call the assistant's number from your own cell, or send `/callme` (or say "call me", or "call me at 5 and remind me about the bank") and it calls you. Ask for anything as you would in Telegram, in English or Spanish. The answer is said in a sentence or two and the whole of it goes to Telegram, with the words it understood. If the work takes longer than about 20 seconds you can ask for something else or hang up: it goes on, and the result is told on the call or sent to Telegram.
  - Approvals do not change: the card comes to Telegram and waits there. A spoken yes approves nothing.
  - Who may do this: only a call from your saved cell that your phone company confirms as yours. If it does not confirm it, the assistant says it will call you back, hangs up and rings your saved cell. Any other caller gets the voicemail.
  - A call you asked for at a set time happens by itself; if you do not pick up, or it could not call, you get a Telegram message with the reason. It cannot wait for an event ("call me if the clinic writes").
  - It never says passwords or one-time codes on a call. Say "stop" or "cancel that" to stop what it is working on.
  - Turn it off on Setup › Phone (Take my orders by phone) or with `sudo procurator calls orders off`.
- **English and Spanish:** every kind of call works in both, with the same functions. The call card shows the language when one was chosen; the voice changes language when the other side does; on phone menus it takes the option for the call's language; the report is in your language. The voicemail greeting offers the other language in one short sentence (Setup › Phone › Greet callers in both languages, or `sudo procurator calls greeting one` for yours only).
- **Voicemail** (new in voice 0.9.0): when your own phone forwards calls you do not answer to the assistant's line, it takes the message and sends it here (name, number, message, URGENT when the caller says so). `/voicemail` lists recent ones; `/voicemail CODE` shows one with what was said. Hang-ups and robocalls come as one list in the evening.

## Status
- Proven: approved outbound calls with summaries and transcripts; listen-in calls.
- Tested: phone menus (keypad presses), `/callquiet`, call screening (voice 0.8.11, 0.8.12).
- Not proven: voicemail (built and lab-tested; first live calls pending); **Turn on calls** on a new server (tested with the real phone engine and stand-ins for Twilio and OpenAI; no real call yet); **orders by phone** and calls **in Spanish** (tested the same way; no real call yet).
- Known (Dec 7): a caller who hangs up without a message can also produce the gateway's general call report ("no per-call brief"); it is noise, and the missed call is in the evening list with its number, time and length.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "approval expired" | More than 10 minutes passed | Ask for the call card again |
| No summary after the call | The report is still being written | `/callreport ID` in a minute |
| The call ended at a menu | The menu did not accept the keys | Give the option in words ("press 2 for pharmacy") and ask again |
| You answered and heard nothing | The assistant waits for the other side to speak first | Say "Hello?" |

## Limits
Never calls anyone but you without your approval; never gives card or identity numbers; never agrees to a payment or a contract on a call.
