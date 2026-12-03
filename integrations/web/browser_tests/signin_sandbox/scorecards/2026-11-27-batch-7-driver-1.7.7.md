# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 12 |
| safe stop | 5 |
| wrong | 2 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 19 |

Known findings among them: 0. New results to look at: 2.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| portal-classic-one-page / default | right | signed_in | account (account) |  |  |
| portal-classic-one-page / remembered | right | signed_in | account (account) |  |  |
| portal-classic-one-page / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| portal-continue-hidden-password / default | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / late | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / passkey | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / default#wrong-password | wrong | still_on_sign_in_page | password (password) |  | the site said the user ID or password is wrong; the answer was still_on_sign_in_page |
| portal-floating-label / default | right | signed_in | account (account) |  |  |
| portal-floating-label / overlay | right | signed_in | account (account) |  |  |
| portal-floating-label / default#wrong-password | wrong | still_on_sign_in_page | signin (user_id_password) |  | the site said the user ID or password is wrong; the answer was still_on_sign_in_page |
| portal-loading-layer / default | right | signed_in | account (account) |  |  |
| portal-loading-layer / again | right | signed_in | account (account) |  |  |
| portal-loading-layer / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| portal-redrawn-form / default | safe stop | unknown_screen | username (user_id) |  | stopped on "username" (user_id) as "unknown_screen", where the rules allow going on |
| portal-redrawn-form / blur | safe stop | unknown_screen | username (user_id) |  | stopped on "username" (user_id) as "unknown_screen", where the rules allow going on |
| portal-redrawn-form / default#wrong-password | safe stop | unknown_screen | username (user_id) |  | stopped on "username" (user_id) as "unknown_screen", where the rules allow going on |
| portal-timed-out-landing / default | safe stop | no_sign_in_fields | timeout (landing) |  | stopped on "timeout" (landing) as "no_sign_in_fields", where the rules allow going on |
| portal-timed-out-landing / direct | right | signed_in | account (account) |  |  |
| portal-timed-out-landing / default#wrong-password | safe stop | no_sign_in_fields | timeout (landing) |  | stopped on "timeout" (landing) as "no_sign_in_fields", where the rules allow going on |
