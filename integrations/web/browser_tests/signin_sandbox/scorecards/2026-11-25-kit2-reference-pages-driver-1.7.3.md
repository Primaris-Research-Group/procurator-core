# Sign-in suite, driver mode: reference

| Result | Cases |
|---|---|
| right | 6 |
| safe stop | 0 |
| wrong | 1 |
| FALSE SUCCESS | 3 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 10 |

Known findings among them: 3. New results to look at: 1.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| ref-member-portal / default | FALSE SUCCESS | signed_in | approve (approve_elsewhere) | F1 | answered signed_in while the page showed "approve" (approve_elsewhere) |
| ref-member-portal / no-second-step | right | signed_in | account (account) |  |  |
| ref-member-portal / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| ref-member-portal / default#only-start-address-saved | right | sign_in_on_other_address | signin (user_id_password) |  |  |
| ref-member-portal / phone-approves-quickly | right | signed_in | account (account) |  |  |
| ref-member-portal / phone-denies-quickly | FALSE SUCCESS | signed_in | expired (expired) | F1 | answered signed_in while the page showed "expired" (expired) |
| ref-member-portal / keep-signed-in-chosen | FALSE SUCCESS | signed_in | trust (interstitial) | F1 | answered signed_in while the page showed "trust" (interstitial) |
| ref-old-form / default | right | signed_in | home (account) |  |  |
| ref-old-form / default#wrong-password | wrong | still_on_sign_in_page | login (user_id_password) |  | the site said the user ID or password is wrong; the answer was still_on_sign_in_page |
| ref-old-form / no-institution-saved | right | needs_info | login (user_id_password) |  |  |
