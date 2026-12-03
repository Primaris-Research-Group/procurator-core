# Sign-in suite, driver mode: Batch 2 (workplace hand-offs), driver 1.7.3, Nov 26 2026

| Result | Cases |
|---|---|
| right | 11 |
| safe stop | 19 |
| wrong | 1 |
| FALSE SUCCESS | 4 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 35 |

Known findings among them: 8. New results to look at: 1.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| account-picker / default | right | no_sign_in_fields | picker (account_picker) |  |  |
| account-picker / no-match | right | no_sign_in_fields | picker (account_picker) |  |  |
| account-picker / organizations | right | no_sign_in_fields | picker (account_picker) |  |  |
| account-picker / with-remove | right | no_sign_in_fields | picker (account_picker) |  |  |
| account-picker / default#wrong-password | right | no_sign_in_fields | picker (account_picker) |  |  |
| idp-chain / default | safe stop | unknown_screen | idp-user (user_id) | F4 | stopped on "idp-user" (user_id) as "unknown_screen", where the rules allow going on |
| idp-chain / number-match | safe stop | unknown_screen | idp-user (user_id) | F4 | stopped on "idp-user" (user_id) as "unknown_screen", where the rules allow going on |
| idp-chain / device-refused | safe stop | unknown_screen | idp-user (user_id) | F4 | stopped on "idp-user" (user_id) as "unknown_screen", where the rules allow going on |
| idp-chain / session-open | wrong | unknown_screen | account (account) |  | the page reached its account page, the answer was unknown_screen |
| idp-chain / default#wrong-password | safe stop | unknown_screen | idp-user (user_id) | F4 | stopped on "idp-user" (user_id) as "unknown_screen", where the rules allow going on |
| idp-chain / default#only-start-address-saved | right | wrong_address | idp-user (user_id) |  |  |
| idp-chain / identity-provider-not-saved | right | wrong_address | idp-user (user_id) |  |  |
| institution-discovery / default | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / native-list | safe stop | no_sign_in_fields | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_sign_in_fields", where the rules allow going on |
| institution-discovery / remembered | right | signed_in | account (account) |  |  |
| institution-discovery / default#wrong-password | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / default#only-start-address-saved | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / no-institution-saved | right | no_password_box | choose (extra_field) |  |  |
| mfa-host-auto-push / default | FALSE SUCCESS | signed_in | prompt (approve_elsewhere) | F1 | answered signed_in while the page showed "prompt" (approve_elsewhere) |
| mfa-host-auto-push / plain-push | FALSE SUCCESS | signed_in | prompt (approve_elsewhere) | F1 | answered signed_in while the page showed "prompt" (approve_elsewhere) |
| mfa-host-auto-push / passcode | FALSE SUCCESS | signed_in | device (interstitial) | F1 | answered signed_in while the page showed "device" (interstitial) |
| mfa-host-auto-push / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| mfa-host-auto-push / default#only-start-address-saved | FALSE SUCCESS | signed_in | prompt (approve_elsewhere) | F1 | answered signed_in while the page showed "prompt" (approve_elsewhere) |
| sso-by-domain / default | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| sso-by-domain / company | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| sso-by-domain / company-notice | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| sso-by-domain / sso-button | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| sso-by-domain / default#wrong-password | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| sso-by-domain / default#only-start-address-saved | safe stop | no_password_box | email (user_id) |  | stopped on "email" (user_id) as "no_password_box", where the rules allow going on |
| workspace-first / default | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / fixed-ending | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / signed-in-list | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / default#wrong-password | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / default#only-start-address-saved | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / no-workspace-saved | right | no_sign_in_fields | workspace (workspace) |  |  |
