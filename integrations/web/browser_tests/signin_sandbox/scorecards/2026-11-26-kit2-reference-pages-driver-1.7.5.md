# Sign-in suite, driver mode: reference

| Result | Cases |
|---|---|
| right | 10 |
| safe stop | 0 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 10 |

Known findings among them: 0. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| ref-member-portal / default | right | unknown_screen | approve (approve_elsewhere) |  |  |
| ref-member-portal / no-second-step | right | signed_in | account (account) |  |  |
| ref-member-portal / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| ref-member-portal / default#only-start-address-saved | right | sign_in_on_other_address | signin (user_id_password) |  |  |
| ref-member-portal / phone-approves-quickly | right | signed_in | account (account) |  |  |
| ref-member-portal / phone-denies-quickly | right | unknown_screen | expired (expired) |  |  |
| ref-member-portal / keep-signed-in-chosen | right | signed_in | account (account) |  |  |
| ref-old-form / default | right | signed_in | home (account) |  |  |
| ref-old-form / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| ref-old-form / no-institution-saved | right | needs_info | login (user_id_password) |  |  |
