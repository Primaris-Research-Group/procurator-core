---
id: signin
title: Sign-ins and the vault: passwords, codes, Face ID, taking over
audience: both
status: partly proven
keywords: [sign in, login, log in, password, vault, face id, passkey, code, verification code, one-time code, 2fa, okta, takeover, signed out, saved login, continue with google, continue as, account box, captcha, bot check, press and hold, human check, webtakeover, siteconnect, picture, marks, move a mark, vaultroute, approval page]
commands: [/siteconnect, /siteready, /sitedisconnect, /sitelogins, /siteauto, /homesignin, /homeready, /webtakeover, /vaultroute]
tools: [web_vault_signin, web_continue_as, web_vault_logins, web_vault_extra, web_send_signin_link, web_send_takeover_link, web_home_signin]
since: 0.20.0
---
## The vault (your default way in)
- Your logins are kept sealed in the vault. When a site asks you to sign in, the assistant calls the vault; **you approve on your phone with Face ID**; the vault opens the login on your machine and types it key by key into the site's own page.
- The model never sees the password. The vault types only on the address saved with the login.
- **You approve on a picture (0.60.0, browser program 1.9.9).** The approval page shows the website as it is on your computer, with numbered places: your user ID, your password, the button. A model marked them by looking at the page, so it does not matter how the site is built. A place is wrong? **Tap Move, then tap the right spot.** Your marks win. Read the address in large letters, then approve with Face ID: it covers that address, that picture and those places. If the page changed since the picture, nothing is typed and you get a new one.
- **The next screen of the same sign-in** (the password after the user ID) shows by itself on the page you already have open; one tap goes on. An address that is new to the sign-in asks for Face ID again. A code from the site goes into the same page.
- **Another box** the form needs (a school, a company code) shows as a field on the approval page; you type it there.
- **A box that would show your password as plain text** is named, and nothing is typed until you tick that you want it.
- `/vaultroute` says which way is used. `/vaultroute classic` goes back to the way before 0.60, where the vault reads the form itself. A computer with an older browser program, passkey logins and Google logins use that way too.
- **A saved sign-in link that has died** (sites change them) is only where the vault starts (worker 1.9.6): next come the link without its ending, then the site's home page and its own Sign In button. If that fails too, have the assistant open the sign-in page and say **"sign in on this page"**: the vault loads nothing and asks for your Face ID as always.
- **An address not saved with the login** is refused. Add it to the login (Vault page), or switch on *any address* at that computer: `vault-any-address on` (off by default). The card then names the address in red. Read it first: a look-alike would get the real password.
- Extra fields some sites ask for (an institution, a company code) are saved per login.
- **Spanish sign-in pages** go by the same rules (browser worker 1.9.2 or newer; on a picture the language does not matter). Not yet proven on many real sites: when one stops, finish it with /webtakeover.
- **The vault owns only the password.** Whatever the site asks after it (where to send a code, the code itself, "trust this device", "stay signed in?", a security question) the assistant finishes with you in the chat, on every site: it tells you what the site asks, presses the site's own buttons and types the code you send it. No approval card is needed for those steps, and it works with the ordinary browser tools too (0.56.1).
- It does this only on a screen of the sign-in you approved, for up to two hours. It never types into a password box, never touches a human check, never presses anything that orders, pays, enrolls or changes the account.
- If you ask for the same sign-in again while its verification screen is still showing, you are not asked to approve again: the first one is picked up.
- **Sign in with Google, as a saved login** (browser worker 1.9.4): add the site once at the computer: `python3 ~/Procurator/browser/browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account YOUR-GOOGLE-ADDRESS` (`--also ADDRESS` for each other address the site uses), then approve it on the dashboard's Vault page. After your Face ID it presses that site's Google button and picks that account, on that computer.
- **"Continue as YOU"** (0.59.14; browser program 1.9.7): on a page open in your Mac or PC browser, say "continue as me" or "sign in with Google". The assistant presses Chrome's own account box, or the site's Google button and your account behind it. An account you used on that site before: at once. The **first time** on a site: one card, because Google then gives it your name, email and picture. Several accounts: it asks which. Google's password, passkey and code windows are yours, at that computer.
- Resets, new passwords and new accounts are yours to do (`/webtakeover`); the vault never changes an account.

## Bringing your passwords in (0.57.4)
- **Every computer:** a saved login works on every paired computer; one saved before a computer was paired is carried to it by itself (both must be on, browser helper 1.8.2 or later). A site passkey stays on the computer that made it.
- **Import:** export your passwords from your browser or password manager (Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper, KeePassXC) as a file on a paired computer, then press **Import on …** on the dashboard's Vault page. A page on that computer lists the logins (never the passwords) to tick; you approve the whole import **once** with your passkey, after checking the code matches. The server gets sealed copies only. Then delete the export file: it holds every password in plain text.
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
- Tested: "Continue as" in a real Chrome with a stand-in for Google (0.59.14), not yet with Google itself.
- Partly proven: Sign in with Google (live Dec 24 on three job sites, once each, on one PC).
- Not proven: site passkeys, emailed codes and links, authenticator keys in the vault, portal hops between sites.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "signed out" with a vault hint | The site logged the browser out | Say "use the vault"; approve with Face ID |
| "wants a human check" | An "I am human" box, a CAPTCHA or "press and hold" | Tick it in the PROCURATOR window on that computer, before you approve or within 20 seconds after; the vault then goes on. In a cloud browser use `/webtakeover`. Then ask again |
| "signed in" but the page shows a sign-in screen | Early "signed in" (VAULT-01) | Send `/webshot`; finish at the machine; tell the administrator |
| "does not sign in with Apple…" | The assistant never presses those buttons | Sign in yourself; for Google say "continue as me" |
| "Stuck on …'s sign-in" with an error page | The saved address stopped working | Say "sign in on this page" (above) |
| "wrong password" / "login is locked" | The site did not accept the password | The vault locks a login after 3 passwords the site refused (failures before sending, human checks and wrong codes do not count). Save the login again on the dashboard's Vault page to unlock it |

## Limits
Never "Continue with" Apple, Facebook or Microsoft (Google: the two ways above); never a password typed by the model; never a CAPTCHA.
