---
title: Voicemail for your cell phone
product: core
release: 0.57.5
status: proven
audience: owner
---
# Voicemail for your cell phone

When you don't pick up, your carrier sends the call to the assistant's phone line instead of to your carrier's voicemail. The assistant answers as your voicemail, takes the message, and sends it to you in your chat. People keep calling your normal number; they never see the assistant's.

**Status: proven.** Live on a new owner's server with a Verizon phone on December 23, and set up on a second one on December 25. Other carriers have not been recorded yet.

## What the caller hears

> Hi, you've reached Alex's AI assistant. They can't take your call right now. Please leave a message for them with me. I'll write it down and they'll get back to you.

The assistant:

- lets the caller talk without cutting in;
- asks only for what is missing (usually their name; a call-back number only if it is different from the one they are calling from);
- confirms the message in one sentence, says goodbye, and hangs up;
- speaks Spanish if the caller does;
- never promises a time, never shares where you are or any private detail, and takes any request as a message;
- tells a caller with an emergency to call 911.

A call is told to wrap up after about 2½ minutes and is ended at 3½. If nobody speaks after the greeting, the assistant asks once and then hangs up. It also hangs up on recordings and sales calls.

## What you get

One message per voicemail, about a minute after the call:

```
VOICEMAIL — Maria
+1 305-555-0142 · Sat, Dec 5, 2:14 PM · 48 s
Message: The dental office is moving her cleaning to Tuesday at 10 and asks for a call back to confirm.
Call back: +1 305-555-0142 (the number they called from)

What was said:
Assistant: Hi, you've reached Alex's AI assistant. …
Caller: …
```

- **URGENT** appears in the first line when the caller says it is urgent.
- Calls that left no message (hang-ups, silence, robocalls) don't get a message each. They come as one list after 8 PM.
- `/voicemail` lists recent voicemails; `/voicemail CODE` shows one with what was said.
- You can also ask the assistant about a voicemail in chat ("what did the dentist say?").
- Each voicemail is also in the dashboard's **Activity** page.

## What you need

- **Phone calls set up:** your own Twilio number connected, with realtime voice on. The dashboard's **Setup › Phone** page connects your Twilio account, lists or buys the number (the price is shown and bound to your passkey approval) and points it at your server; its **Voicemail** card shows your carrier's forwarding code. Then press **Turn on calls** on the same page: it turns voicemail on too, so step 1 below is only for a server set up before that button existed.
- **Your name and pronoun** in `config/owner.json` (`"short_name"` and `"pronoun"`: `he`, `she` or `they`). The greeting says *Alex's AI assistant* and *they*. Without them it says *the owner's*.
- **A carrier that supports conditional call forwarding.** Most US carriers do.

## 1. Turn it on at the server

**New servers:** nothing to do; **Turn on calls** did it. After changing the assistant's language or your name, press **Save and restart calls** on the same page, and the greeting follows.

On a server whose calls were set up by hand, after updating to a release with voice 0.9.0:

```bash
cd /opt/procurator
sudo python3 bin/voice-config-update.py
sudo systemctl restart procurator-voice-http
./bin/assistant stop && ./bin/assistant start
```

The settings script prints what it changed:

- the voicemail greeting;
- the voicemail rule;
- two calls at once, so a voicemail can arrive while the assistant is on another call;
- the call bridge's daily limits.

Run it again any time; a second run says *already up to date*. Restarting the assistant ends any call in progress, so pick a quiet moment.

## 2. Test it before you forward anything

Call the assistant's line yourself, from your own phone. Try four calls:

1. A message in English.
2. A message in Spanish.
3. Twenty seconds of silence.
4. A message that says "it's urgent".

Each message should reach your chat as `VOICEMAIL — …`. The silent call should appear in the evening list, not as a message.

## 3. Forward your unanswered calls to the assistant

Use the codes for **conditional** forwarding: your phone still rings first, and only calls you don't answer, decline, or can't take go to the assistant. Don't use your phone's "Call Forwarding" switch in Settings: on most phones it forwards every call, and your phone stops ringing.

Dial these from your phone's own keypad. `NUMBER` is the assistant's line, ten digits. The dashboard's **Setup › Phone › Voicemail** card shows the code for your carrier with your number already in it.

| Carrier | Turn on | Turn off |
|---|---|---|
| Verizon (and Verizon-network carriers) | `*71NUMBER`, then call. Listen for the beeps; the call ends by itself. | `*73` |
| AT&T, T-Mobile and most other carriers | Set each case on its own: `**61*1NUMBER#` (no answer), `**67*1NUMBER#` (busy), `**62*1NUMBER#` (phone off or no signal) | `##61#`, `##67#`, `##62#` (or `##004#` for all three) |

Codes can differ by carrier and plan. If a code gives an error tone or message, ask your carrier to turn on "no answer" or "conditional" call forwarding.

- **iPhone:** turn off **Live Voicemail** (Settings › Apps › Phone › Live Voicemail). While it is on, the iPhone answers unanswered calls itself and nothing is forwarded. If the switch is not there, your iPhone does not have it (it depends on the phone's language and region), and there is nothing to turn off.
- **While forwarding is on,** your carrier's voicemail gets no new messages. Old ones stay.
- **To go back to your carrier's voicemail,** use the turn-off code.

## 4. Check it from another phone

1. Call your number and let it ring out: the assistant's greeting, then a VOICEMAIL message.
2. Call again and decline: the same.
3. Call with your phone switched off or in airplane mode. Some carriers forward this case and some don't; when they don't, the call goes to your carrier's voicemail.
4. Have the assistant call your cell (an approved call) and don't answer. That call is forwarded back to the assistant's own line, and the line refuses it, so the assistant never talks to itself. The call's report says the line was busy.

## Limits

- 20 incoming calls a day, and 6 a day from any one number. Over the limit, callers hear a short line saying the voicemail is full for today.
- Nothing is recorded. The call is written down (transcribed) and summarized for you; the assistant says so if asked. Some places require everyone's consent to record a call. This setup doesn't record, but check your local rules before relying on it.
- The message summary is written by the phone agent's model (one short summary per message). Silence and robocalls use no model.
- A caller's words are kept as evidence, never as instructions to the assistant. The main assistant sees only the number and time of a recent voicemail until you ask it to read one.

## If something goes wrong

| You see | What it means | What to do |
|---|---|---|
| Callers still reach your carrier's voicemail | Forwarding is off, or the phone answered first | iPhone: turn off Live Voicemail. Dial the turn-on code again. |
| The assistant answers, but no message arrives | The message is still being summarized, or the call was a hang-up | Wait a minute. Then `/voicemail`. Hang-ups come in the evening list. |
| The greeting says "the owner's" | No name in `config/owner.json` | Add `short_name` and `pronoun`, then run step 1 again. |
| Callers hear "not taking more messages today" | The day's limit was reached | It resets at midnight UTC. |
