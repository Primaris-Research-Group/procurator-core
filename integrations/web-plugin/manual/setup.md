---
id: setup
title: Setup: what is set up on this server, and the next step
audience: both
status: tested
keywords: [setup, set up, install, installer, install manager, getting started, onboarding, what is missing, next step, doctor, check everything, add my pc, add my mac, add a computer, connect email, voicemail setup, import passwords, is everything set up, what do i still need]
commands: [/setup, /welcome]
tools: [procurator_manual]
since: 0.57.4
---
Setup is one ordered list. Each part says **done**, or gives its one next step. The same list is in three places:
- Dashboard › **Setup**, with a **Check everything** button that tests each part live (keys, HTTPS, Telegram, mail);
- **/setup** in Telegram (**/setup check** runs the live tests);
- on the server, **sudo procurator setup**, and **sudo procurator doctor** for the live tests and how to fix each failure.

The parts, in order:
1. **Server**: installed, with a web address and HTTPS.
2. **AI model key**: Anthropic key saved and accepted; a second provider is optional.
3. **Telegram, paired to you**: your bot answers only you.
4. **Your passkey**: on the phone you sign in with; recovery codes downloaded.
5. **About you**: your name, pronouns and time zone (send **/welcome**).
6. **A computer**: your Mac or PC, online, with the same browser worker as the server.
7. **Vault**: every computer paired, so sign-ins work on any of them.
8. **Your passwords in the vault** (optional): imported from Chrome, Apple Passwords or your password manager, on every paired computer.
9. **Email**: each mailbox connected and tested. A server whose provider blocks mail port 587 sends through Google sign-in instead.
10. **Google** (optional): Calendar, Tasks, the Drive files you pick, sending.
11. **Phone calls** (optional), then 12. **Voicemail** (optional): a Twilio number, then forwarding from your cell.
13. **Cloud browser**, 14. **Claude and ChatGPT** (optional).
15. **Household admin**: only on a household server.

States: done · to do · optional · **needs attention** (was set up, now failing or incomplete: for example a computer that is not vault-paired, logins not on every computer, an older browser worker) · waiting (needs an earlier part first).

Rules: the list only reads. Nothing on it grants anything; every step that adds or connects something happens on its own page, and anything that grants access needs your passkey. No key, password or code is ever shown in the list or sent in chat.

For the assistant: when the owner asks how to set something up, what is missing, or why a feature does not work yet, read this topic: it ends with this server's live setup list. Answer with the exact next step it gives. Never ask the owner to paste a key, password or code in chat.

## Status
Tested: the list, the dashboard page, /setup, `procurator setup` and `procurator doctor` were built and tested on a test server layout (0.57.4). Not yet proven on a new member's server.

## Troubleshooting
| You see | It means | Do this |
|---|---|---|
| A part says **needs attention** | It was set up, and something about it is now wrong or incomplete | Read its line: it names what and the next step. Then press **Check everything** |
| **Vault: not on PC** (or another computer) | That computer has a browser for the assistant but does not accept vault sign-ins | Pair the vault on that computer (its setup page, or `vault-pair` on it), then approve on your phone |
| **Email: port 587 is blocked** | Your server's provider blocks mail sending by password | Sign in with Google; mail is then sent over HTTPS |
| A check says **failed** with a fix line | The live test reached the service and it refused | Do the fix line, then **Check everything** again |
| /setup says the list could not be read | The web service did not answer | `sudo procurator doctor` on the server, or wait a minute and try again |
