---
id: signin
title: Sign-ins and the vault: passwords, codes, Face ID, taking over
audience: both
status: partly proven
keywords: [sign in, login, log in, password, vault, face id, passkey, code, verification code, one-time code, 2fa, okta, takeover, signed out, saved login, continue with google, captcha, bot check, press and hold, human check, webtakeover, siteconnect]
commands: [/siteconnect, /siteready, /sitedisconnect, /sitelogins, /siteauto, /homesignin, /homeready, /webtakeover]
tools: [web_vault_signin, web_vault_logins, web_vault_extra, web_send_signin_link, web_send_takeover_link, web_home_signin]
since: 0.20.0
---
## The vault (your default way in)
- Your logins are kept sealed in the vault. When a site asks you to sign in, the assistant calls the vault; **you approve on your phone with Face ID**; the vault opens the login on your machine and types it key by key into the site's own page.
- The model never sees the password. The vault types only on the address saved with the login.
- **A saved sign-in link that has died** (sites change them) is only where the vault starts: it tries the link without its ending, then the site's home page and its own Sign In button (0.59.7, worker 1.9.6).
- Extra fields some sites ask for (an institution, a company code) are saved per login.
- **Spanish sign-in pages** go by the same rules as English ones, with browser worker 1.9.2 or newer on that computer (dashboard > Machines shows "update"). Tested on copies of pages, not yet proven on many real sites: when one stops, finish it with /webtakeover.
- **The vault owns only the password.** Whatever the site asks after it (where to send a code, the code itself, "trust this device", "stay signed in?", a security question) the assistant finishes with you in the chat, on every site: it tells you what the site asks, presses the site's own buttons and types the code you send it. No approval card is needed for those steps, and it works with the ordinary browser tools too (0.56.1).
- It does this only on a screen that is still part of the sign-in you approved, for up to two hours after your approval. It never types into a password box, never touches a human check, never presses anything that orders, pays, enrolls or changes the account.
- If you ask for the same sign-in again while its verification screen is still showing, you are not asked to approve again: the first one is picked up.
- Resets, new passwords and new accounts are yours to do (`/webtakeover`); the vault never changes an account.

## Bringing your passwords in (0.57.4)
- **Every computer:** a saved login works on every paired computer. One saved before a computer was paired is carried to it by itself (the computer that has it seals it for the other; both must be on, browser helper 1.8.2 or later). Nothing to press. A site passkey stays on the computer that made it.
- **Import:** export your passwords from Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper or KeePassXC as a file on a paired computer, then press **Import on …** on the dashboard's Vault page (0.57.5; or run `python3 ~/Procurator/browser/browser_worker.py vault-import` on that computer). A page on that computer lists the logins (never the passwords) to tick; you approve the whole import **once** on the dashboard Vault page with your passkey, after checking the code matches. The computer seals every login for every paired computer; the server gets sealed copies only. Then delete the export file: it holds every password in plain text.
- Skipped on purpose: banks and payment sites, entries without an https address, app-only entries, entries without a password. A site already in the vault is not replaced unless you tick it. One login per site: a second account for the same site is listed and left unticked.
- Authenticator (one-time code) keys in an export are counted and **not** imported; passkeys are not in password exports.
- **A computer added later:** Vault › **Copy logins to another computer**. The computer that has them opens its copies and seals them for the new one, after your passkey. Both must be on.

## Other ways in
- **Saved site logins** you sign in to yourself: `/siteconnect NAME https://site/login`, then `/siteready`; list with `/sitelogins`, delete with `/sitedisconnect`.
- **Sign in at the machine:** `/homesignin SITE [mac|pc]`, then `/homeready SITE`.
- **Take over:** `/webtakeover ID` opens a private live view of a cloud browser for you to click in; for a Mac or PC browser it tells you to finish at that machine.

## Status
- Proven: vault password sign-in with Face ID (live Nov 25), including an institution field and an Okta texted code.
- Partly proven: choosing where a code is sent.
- Tested: the code sent in chat (0.54.2). VAULT-01 (a site reported "signed in" while it still asked to verify): 0.56.1 looks at the page itself and hands the screen to the assistant; tested with the Dec 2 screens, not yet proven live.
- Not proven: site passkeys, emailed codes and links, authenticator keys in the vault, portal hops between sites.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "signed out" with a vault hint | The site logged the browser out | Say "use the vault"; approve with Face ID |
| "wants a human check" | An "I am human" box, a CAPTCHA or "press and hold" | Tick it in the PROCURATOR window on that computer, before you approve or within 20 seconds after; the vault then goes on. In a cloud browser use `/webtakeover`. Then ask again |
| "signed in" but the page shows a sign-in screen | Early "signed in" (VAULT-01) | Send `/webshot`; finish at the machine; tell the administrator |
| "never signs in with Google, Apple…" | Social sign-in is refused | Use the vault or sign in yourself |
| "wrong password" / "login is locked" | The site did not accept the password | The vault locks a login after 3 passwords the site refused (failures before sending, human checks and wrong codes do not count). Save the login again on the dashboard's Vault page to unlock it |

## Limits
Never "Continue with Google", Apple, Facebook or Microsoft; never a password typed by the model; never a CAPTCHA.
