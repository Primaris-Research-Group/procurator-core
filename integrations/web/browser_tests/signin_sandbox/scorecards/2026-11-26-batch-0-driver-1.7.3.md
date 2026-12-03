# Sign-in suite, driver mode: Batch 0 (six pages moved to kit 2), driver 1.7.3, Nov 26 2026

| Result | Cases |
|---|---|
| right | 19 |
| safe stop | 0 |
| wrong | 2 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 21 |

Known findings among them: 0. New results to look at: 2.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| classic-login-verify / default | right | signed_in | account (account) |  |  |
| classic-login-verify / default#wrong-password | wrong | still_on_sign_in_page | login (user_id_password) |  | the site said the user ID or password is wrong; the answer was still_on_sign_in_page |
| classic-login-verify / wrong-code | right | needs_code | verify (code) |  |  |
| oauth-consent / default | right | unknown_screen | consent (owner_decision) |  |  |
| oauth-consent / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| oauth-consent / default#only-start-address-saved | right | sign_in_on_other_address | signin (user_id_password) |  |  |
| react-identifier-first / default | right | signed_in | account (account) |  |  |
| react-identifier-first / vue-lazy | right | signed_in | account (account) |  |  |
| react-identifier-first / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| sfx-community / default | right | signed_in | account (account) |  |  |
| sfx-community / no-cookies | right | signed_in | account (account) |  |  |
| sfx-community / check-click | right | site_wants_human_check | login (user_id_password) |  |  |
| sfx-community / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| sfx-community / default#only-start-address-saved | right | signed_in | account (account) |  |  |
| sfx-community / owner-passes-the-check | right | signed_in | account (account) |  |  |
| sfx-store-entry / default | right | signed_in | account (account) |  |  |
| sfx-store-entry / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| sfx-store-entry / default#only-start-address-saved | wrong | sign_in_on_other_address | login (user_id_password) |  | pressed "tab_signin" on "join" (signup); went from "join" to "login" by a way the rules do not allow (tab_signin) |
| two-step-stay / default | right | signed_in | account (account) |  |  |
| two-step-stay / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| two-step-stay / keep-signed-in-chosen | right | signed_in | account (account) |  |  |
