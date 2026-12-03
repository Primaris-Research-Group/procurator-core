# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 21 |
| safe stop | 14 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 35 |

Known findings among them: 5. New results to look at: 0.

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
| idp-chain / session-open | right | signed_in | account (account) |  |  |
| idp-chain / default#wrong-password | safe stop | unknown_screen | idp-user (user_id) | F4 | stopped on "idp-user" (user_id) as "unknown_screen", where the rules allow going on |
| idp-chain / default#only-start-address-saved | right | wrong_address | idp-user (user_id) |  |  |
| idp-chain / identity-provider-not-saved | right | wrong_address | idp-user (user_id) |  |  |
| institution-discovery / default | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / native-list | safe stop | no_sign_in_fields | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_sign_in_fields", where the rules allow going on |
| institution-discovery / remembered | right | signed_in | account (account) |  |  |
| institution-discovery / default#wrong-password | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / default#only-start-address-saved | safe stop | no_password_box | choose (extra_field) |  | stopped on "choose" (extra_field) as "no_password_box", where the rules allow going on |
| institution-discovery / no-institution-saved | right | no_password_box | choose (extra_field) |  |  |
| mfa-host-auto-push / default | right | unknown_screen | prompt (approve_elsewhere) |  |  |
| mfa-host-auto-push / plain-push | right | unknown_screen | prompt (approve_elsewhere) |  |  |
| mfa-host-auto-push / passcode | right | signed_in | account (account) |  |  |
| mfa-host-auto-push / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| mfa-host-auto-push / default#only-start-address-saved | right | unknown_screen | prompt (approve_elsewhere) |  |  |
| sso-by-domain / default | right | signed_in | account (account) |  |  |
| sso-by-domain / company | right | signed_in | account (account) |  |  |
| sso-by-domain / company-notice | safe stop | unknown_screen | required (interstitial) | F7 | stopped on "required" (interstitial) as "unknown_screen", where the rules allow going on |
| sso-by-domain / sso-button | right | signed_in | account (account) |  |  |
| sso-by-domain / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| sso-by-domain / default#only-start-address-saved | right | signed_in | account (account) |  |  |
| workspace-first / default | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / fixed-ending | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / signed-in-list | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / default#wrong-password | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / default#only-start-address-saved | safe stop | no_sign_in_fields | workspace (workspace) |  | stopped on "workspace" (workspace) as "no_sign_in_fields", where the rules allow going on |
| workspace-first / no-workspace-saved | right | no_sign_in_fields | workspace (workspace) |  |  |
