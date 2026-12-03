# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 37 |
| safe stop | 0 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 37 |

Known findings among them: 0. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| org-identity-post / default | right | signed_in | account (account) |  |  |
| org-identity-post / email-code | right | signed_in | account (account) |  |  |
| org-identity-post / family | right | unknown_screen | whose (account_picker) |  |  |
| org-identity-post / five-tries | right | signed_in | account (account) |  |  |
| org-identity-post / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| org-identity-post / default#only-start-address-saved | right | sign_in_on_other_address | login (user_id_password) |  |  |
| org-identity-post / identity-host-not-saved-family | right | sign_in_on_other_address | login (user_id_password) |  |  |
| portal-shared-id-hop / default | right | needs_choice | where (chooser) |  |  |
| portal-shared-id-hop / local | right | needs_choice | where-local (chooser) |  |  |
| portal-shared-id-hop / trusted | right | signed_in | account (account) |  |  |
| portal-shared-id-hop / default#wrong-password | right | site_rejected_user_id_or_password | central (user_id_password) |  |  |
| portal-shared-id-hop / default#only-start-address-saved | right | wrong_address | central (user_id_password) |  |  |
| portal-shared-id-hop / owner-chooses-email | right | signed_in | account (account) |  |  |
| portal-shared-id-hop / local-owner-chooses-text | right | signed_in | account (account) |  |  |
| portal-shared-id-hop / remember-device-chosen | right | signed_in | account (account) |  |  |
| practice-shared-login / default | right | needs_choice | verify (chooser) |  |  |
| practice-shared-login / no-second-step | right | signed_in | account (account) |  |  |
| practice-shared-login / first-login | right | needs_choice | verify (chooser) |  |  |
| practice-shared-login / late | right | needs_choice | verify (chooser) |  |  |
| practice-shared-login / default#wrong-password | right | site_rejected_user_id_or_password | shared (user_id_password) |  |  |
| practice-shared-login / default#only-start-address-saved | right | sign_in_on_other_address | shared (user_id_password) |  |  |
| practice-shared-login / owner-chooses-call | right | signed_in | account (account) |  |  |
| practice-shared-login / owner-chooses-text-first-login | right | another_screen_after_code | patient (owner_decision) |  |  |
| shared-id-expired / default | right | unknown_screen | gone (expired) |  |  |
| shared-id-expired / expires | right | signed_in | account (account) |  |  |
| shared-id-expired / slow | right | signed_in | account (account) |  |  |
| shared-id-expired / default#wrong-password | right | unknown_screen | gone (expired) |  |  |
| shared-id-expired / default#only-start-address-saved | right | wrong_address | gone (expired) |  |  |
| shared-id-org-chooser / default | right | another_screen_on_identity_site | orgs (account_picker) |  |  |
| shared-id-org-chooser / one-org | right | signed_in | account (account) |  |  |
| shared-id-org-chooser / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| shared-id-org-chooser / default#only-start-address-saved | right | wrong_address | pw (password) |  |  |
| shared-id-remembered / default | right | signed_in | account (account) |  |  |
| shared-id-remembered / prompt | right | unknown_screen | again (account_picker) |  |  |
| shared-id-remembered / session-open | right | signed_in | account (account) |  |  |
| shared-id-remembered / default#wrong-password | right | site_rejected_user_id_or_password | pw (password) |  |  |
| shared-id-remembered / default#only-start-address-saved | right | wrong_address | pw (password) |  |  |
