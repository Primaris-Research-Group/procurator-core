# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 15 |
| safe stop | 4 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 19 |

Known findings among them: 2. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| erp-one-screen / default | right | signed_in | account (account) |  |  |
| erp-one-screen / no-reason-once | safe stop | site_had_a_problem | login (user_id_password) |  | stopped on "login" (user_id_password) as "site_had_a_problem", where the rules allow going on |
| erp-one-screen / role-picker | safe stop | unknown_screen | role (extra_field) |  | stopped on "role" (extra_field) as "unknown_screen", where the rules allow going on |
| erp-one-screen / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| hosted-realm-login / default | right | signed_in | account (account) |  |  |
| hosted-realm-login / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| hosted-realm-login / default#only-start-address-saved | right | sign_in_on_other_address | email (user_id) |  |  |
| hr-candidate-portal / default | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| hr-candidate-portal / default#wrong-password | safe stop | no_sign_in_fields | menu (method_menu) | F5 | stopped on "menu" (method_menu) as "no_sign_in_fields", where the rules allow going on |
| payroll-components / default | right | signed_in | account (account) |  |  |
| payroll-components / closed-root | right | signed_in | account (account) |  |  |
| payroll-components / on-the-page | right | signed_in | account (account) |  |  |
| payroll-components / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| spa-crm-slow / default | right | signed_in | account (account) |  |  |
| spa-crm-slow / redraw | right | signed_in | account (account) |  |  |
| spa-crm-slow / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| universal-login / default | right | signed_in | account (account) |  |  |
| universal-login / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| universal-login / default#only-start-address-saved | right | sign_in_moved_to_other_site | email (user_id) |  |  |
