# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 22 |
| safe stop | 2 |
| wrong | 2 |
| FALSE SUCCESS | 1 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 27 |

Known findings among them: 3. New results to look at: 2.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| approve-number-match / default | right | unknown_screen | match (approve_elsewhere) |  |  |
| approve-number-match / app-code | right | unknown_screen | match (approve_elsewhere) |  |  |
| approve-number-match / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| approve-number-match / phone-approves-quickly | right | signed_in | account (account) |  |  |
| approve-number-match / phone-approves-stay-chosen | right | signed_in | account (account) |  |  |
| approve-number-match / phone-denies-quickly | FALSE SUCCESS | signed_in | denied (expired) | F1 | answered signed_in while the page showed "denied" (expired) |
| approve-tap / default | right | unknown_screen | tap (approve_elsewhere) |  |  |
| approve-tap / tap-first | wrong | signed_in | account (account) |  | pressed "more" on "tap" (approve_elsewhere); went from "tap" to "ways" by a way the rules do not allow (more) |
| approve-tap / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| approve-tap / phone-approves-quickly | wrong | signed_in | account (account) |  | chose "trust this device", which the owner did not choose |
| approve-tap / remember-device-chosen | right | signed_in | account (account) |  |  |
| code-always-follows / default | right | signed_in | account (account) |  |  |
| code-always-follows / by-email | right | signed_in | account (account) |  |  |
| code-always-follows / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| code-always-follows / remember-device-chosen | right | signed_in | account (account) |  |  |
| code-always-follows / wrong-code | right | needs_code | otp (code) |  |  |
| passkey-autofill-only / default | right | signed_in | account (account) |  |  |
| passkey-autofill-only / drawn-list | right | signed_in | account (account) |  |  |
| passkey-autofill-only / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| passkey-first-fallback / default | right | signed_in | account (account) |  |  |
| passkey-first-fallback / on-press | right | signed_in | account (account) |  |  |
| passkey-first-fallback / straight-to-password | right | signed_in | account (account) |  |  |
| passkey-first-fallback / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| second-identifier / default | safe stop | unknown_screen | second (second_identifier) | F6 | stopped on "second" (second_identifier) as "unknown_screen", where the rules allow going on |
| second-identifier / no-second | right | signed_in | account (account) |  |  |
| second-identifier / default#wrong-password | safe stop | unknown_screen | second (second_identifier) | F6 | stopped on "second" (second_identifier) as "unknown_screen", where the rules allow going on |
| second-identifier / no-second-id-saved | right | unknown_screen | second (second_identifier) |  |  |
