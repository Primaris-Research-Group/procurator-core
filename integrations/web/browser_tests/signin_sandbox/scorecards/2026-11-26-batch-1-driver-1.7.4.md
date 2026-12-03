# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 23 |
| safe stop | 1 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 24 |

Known findings among them: 1. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| code-first-default / default | right | signed_in | account (account) |  |  |
| code-first-default / code-after-password | right | signed_in | account (account) |  |  |
| code-first-default / default#wrong-password | right | signed_in | account (account) |  |  |
| email-first-code-or-password / default | right | signed_in | account (account) |  |  |
| email-first-code-or-password / code-first | right | signed_in | account (account) |  |  |
| email-first-code-or-password / in-shadow-roots | right | signed_in | account (account) |  |  |
| email-first-code-or-password / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| masked-destination / default | right | unknown_screen | where (chooser) |  |  |
| masked-destination / preselected | right | unknown_screen | where (chooser) |  |  |
| masked-destination / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| pre-signin-code / default | right | signed_in | account (account) |  |  |
| pre-signin-code / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| pre-signin-code / remember-device-chosen | right | signed_in | account (account) |  |  |
| retail-identity / default | right | unknown_screen | verify (chooser) |  |  |
| retail-identity / buttons | right | unknown_screen | verify (chooser) |  |  |
| retail-identity / no-verify | right | signed_in | account (account) |  |  |
| retail-identity / check-after-id | right | site_shows_human_check_page | check (bot_check) |  |  |
| retail-identity / check-after-password | right | site_shows_human_check_page | check (bot_check) |  |  |
| retail-identity / check-passes | right | unknown_screen | verify (chooser) |  |  |
| retail-identity / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| retail-identity / default#only-start-address-saved | right | sign_in_on_other_address | identify (user_id) |  |  |
| ways-in-page / default | right | signed_in | account (account) |  |  |
| ways-in-page / two-levels | safe stop | unknown_screen | ways (chooser) | F5 | stopped on "ways" (chooser) as "unknown_screen", where the rules allow going on |
| ways-in-page / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
