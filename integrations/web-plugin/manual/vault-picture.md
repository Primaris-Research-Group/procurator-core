---
id: vault-picture
title: Approving a sign-in on a picture of the page
audience: both
status: tested
keywords: [approval page, picture, marks, move a mark, wrong place, vaultroute, vault picture, next screen, new picture, sign-in picture]
commands: [/vaultroute]
tools: [web_vault_signin]
since: 0.60.0
---
## What it does
The vault no longer searches a website for its sign-in form. Your computer opens the sign-in page and takes a picture. A model looks at it and marks three places: your user ID, your password, the button. You see the same picture on your phone with those places numbered, and you decide. So it does not matter how a website is built.

## How to use it
1. Ask for a sign-in as always. Open the link in Chrome or Safari.
2. **Read the address** in large letters. An address that is not saved with the login is named in red.
3. **Look at the numbered places.** One is wrong? Tap **Move**, then tap the right spot on the picture. Your marks win over the model's. **−** and **+** change the size.
4. **Approve with Face ID.** It covers that address, that picture and those places. Your computer checks all three itself, then clicks and types.
5. **The next screen shows by itself on the same page:** the password after the user ID, a code from the site, another box the form needs. One tap goes on. An address that is new to the sign-in asks for Face ID again.

- **No form on the saved page?** The model looks for it the way you would: closes a notice, presses Log in, picks the product or account the login is for, or starts from the website's front page. If only you know which one (auto or umbrella), the assistant asks you once and keeps your answer with the login.
- Anything else the site asks after the password (where to send a code, "trust this device") the assistant finishes with you in the chat, as before.
- **New picture** takes the page as it is now. **Decline** types nothing.
- `/vaultroute` says which way is used. `/vaultroute classic` goes back to the vault reading the form itself. `/vaultroute test` asks the model about ten made-up pages and says how many it marked right (about 5 cents; no website, no login).
- Passkey logins, Google logins, a computer with a browser program older than 1.9.9, and a server with no Anthropic key use the classic way.

## What it never does
- The model never sees your password, user ID or a code: every place typed into is covered on later pictures. It can only point.
- Nothing is typed when the page changed since the picture, or when the address is another website's.
- It never presses another company's sign-in ("with Google"), a purchase, "create account" or a human check.

## Status
- Tested: in real Chrome, one form built six ways (ordinary boxes, a closed component, a frame of another website, drawn on a canvas, with one hidden box, guarded boxes), a second screen, a code, a refused password; the phone page with a passkey.
- Not proven: on a real website, and how often the model marks a real page right the first time.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "I could not tell where to type" | The model did not find the form | Add the places yourself: tap **User ID**, then its spot; the same for the password and the button |
| "The page had changed since the picture" | A notice came up, or the form moved | Look at the new picture and approve that |
| "This box shows what is typed" | The marked box is not a password box | Move the mark. If it is right, tick that the password may be typed there |
| "I see nothing at this place" | The mark is on an empty part of the page | Move it |
| "belongs to another website" | The form is inside a frame of an address not saved with the login | If you trust it, add that address to the login in Vault |
| It stops at an "I am human" box | Only a person may pass it | Tick it in the PROCURATOR window on that computer, tap **New picture**, approve |

## Limits
Six later screens and 15 minutes for one sign-in; the password is typed at most twice. A list that opens only as a drawing may need your hand.
