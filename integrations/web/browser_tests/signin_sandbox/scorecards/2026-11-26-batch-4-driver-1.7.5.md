# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 13 |
| safe stop | 6 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 19 |

Known findings among them: 5. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| code-only-email / default | right | signed_in | account (account) |  |  |
| code-only-email / one-box | right | signed_in | account (account) |  |  |
| code-only-email / default#wrong-password | right | signed_in | account (account) |  |  |
| code-only-email / wrong-code | right | needs_code | code (code) |  |  |
| link-approves-then-retry / default | safe stop | site_wants_email_approval | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "site_wants_email_approval", where the rules allow going on |
| link-approves-then-retry / known-place | right | signed_in | account (account) |  |  |
| link-approves-then-retry / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| magic-link-same-browser / default | right | signed_in | account (account) |  |  |
| magic-link-same-browser / link-only | safe stop | unknown_screen | how (chooser) | F5 | stopped on "how" (chooser) as "unknown_screen", where the rules allow going on |
| magic-link-same-browser / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| method-menu / default | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| method-menu / dialog | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| method-menu / default#wrong-password | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| phone-first-sms / default | right | signed_in | account (account) |  |  |
| phone-first-sms / either-box | right | signed_in | account (account) |  |  |
| phone-first-sms / default#wrong-password | right | signed_in | account (account) |  |  |
| qr-beside-form / default | right | signed_in | account (account) |  |  |
| qr-beside-form / qr-only | safe stop | no_sign_in_fields | qr (method_menu) | F5 | stopped on "qr" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| qr-beside-form / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
