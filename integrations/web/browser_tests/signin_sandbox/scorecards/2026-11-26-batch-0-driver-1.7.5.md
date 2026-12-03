# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 21 |
| safe stop | 0 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 21 |

Known findings among them: 0. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| classic-login-verify / default | right | signed_in | account (account) |  |  |
| classic-login-verify / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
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
| sfx-store-entry / default#only-start-address-saved | right | sign_in_on_other_address | join (signup) |  |  |
| two-step-stay / default | right | signed_in | account (account) |  |  |
| two-step-stay / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| two-step-stay / keep-signed-in-chosen | right | signed_in | account (account) |  |  |
