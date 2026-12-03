# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 19 |
| safe stop | 0 |
| wrong | 0 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 19 |

Known findings among them: 0. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| portal-classic-one-page / default | right | signed_in | account (account) |  |  |
| portal-classic-one-page / remembered | right | signed_in | account (account) |  |  |
| portal-classic-one-page / default#wrong-password | right | site_rejected_user_id_or_password | login (user_id_password) |  |  |
| portal-continue-hidden-password / default | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / late | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / passkey | right | signed_in | account (account) |  |  |
| portal-continue-hidden-password / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| portal-floating-label / default | right | signed_in | account (account) |  |  |
| portal-floating-label / overlay | right | signed_in | account (account) |  |  |
| portal-floating-label / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| portal-loading-layer / default | right | signed_in | account (account) |  |  |
| portal-loading-layer / again | right | signed_in | account (account) |  |  |
| portal-loading-layer / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| portal-redrawn-form / default | right | signed_in | account (account) |  |  |
| portal-redrawn-form / blur | right | signed_in | account (account) |  |  |
| portal-redrawn-form / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
| portal-timed-out-landing / default | right | signed_in | account (account) |  |  |
| portal-timed-out-landing / direct | right | signed_in | account (account) |  |  |
| portal-timed-out-landing / default#wrong-password | right | site_rejected_user_id_or_password | password (password) |  |  |
