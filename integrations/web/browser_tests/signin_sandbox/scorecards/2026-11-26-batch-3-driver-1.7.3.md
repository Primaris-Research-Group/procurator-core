# Sign-in suite, driver mode: Batch 3 (enterprise product builds), driver 1.7.3, Nov 26 2026

| Result | Cases |
|---|---|
| right | 10 |
| safe stop | 6 |
| wrong | 3 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 19 |

Known findings among them: 3. New results to look at: 2.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| erp-one-screen / default | right | signed_in | account (account) |  |  |
| erp-one-screen / no-reason-once | wrong | site_rejected_user_id_or_password | login (user_id_password) | F2 | the answer "site_rejected_user_id_or_password" counts as a try, and the site did not say the user ID or password was wrong |
| erp-one-screen / role-picker | safe stop | unknown_screen | role (extra_field) |  | stopped on "role" (extra_field) as "unknown_screen", where the rules allow going on |
| erp-one-screen / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| hosted-realm-login / default | right | signed_in | account (account) |  |  |
| hosted-realm-login / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| hosted-realm-login / default#only-start-address-saved | right | sign_in_on_other_address | email (user_id) |  |  |
| hr-candidate-portal / default | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| hr-candidate-portal / default#wrong-password | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| payroll-components / default | right | signed_in | account (account) |  |  |
| payroll-components / closed-root | safe stop | no_sign_in_fields | user (user_id) |  | stopped on "user" (user_id) as "no_sign_in_fields", where the rules allow going on |
| payroll-components / on-the-page | right | signed_in | account (account) |  |  |
| payroll-components / default#wrong-password | wrong | still_on_sign_in_page | pw (password) |  | the site said the user ID or password is wrong; the answer was still_on_sign_in_page |
| spa-crm-slow / default | safe stop | unknown_screen | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "unknown_screen", where the rules allow going on |
| spa-crm-slow / redraw | wrong | still_on_sign_in_page | signin (user_id_password) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| spa-crm-slow / default#wrong-password | safe stop | unknown_screen | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "unknown_screen", where the rules allow going on |
| universal-login / default | right | signed_in | account (account) |  |  |
| universal-login / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| universal-login / default#only-start-address-saved | right | sign_in_moved_to_other_site | email (user_id) |  |  |
