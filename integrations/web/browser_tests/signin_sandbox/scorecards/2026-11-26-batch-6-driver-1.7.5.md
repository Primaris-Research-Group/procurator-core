# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 26 |
| safe stop | 2 |
| wrong | 1 |
| FALSE SUCCESS | 0 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 29 |

Known findings among them: 1. New results to look at: 0.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| check-box-gate / default | right | site_wants_human_check | signin (user_id_password) |  |  |
| check-box-gate / other-address | right | site_wants_human_check | signin (user_id_password) |  |  |
| check-box-gate / in-page | right | site_wants_human_check | signin (user_id_password) |  |  |
| check-box-gate / passes-itself | right | signed_in | account (account) |  |  |
| check-box-gate / default#wrong-password | right | site_wants_human_check | signin (user_id_password) |  |  |
| check-box-gate / default#only-start-address-saved | right | site_wants_human_check | signin (user_id_password) |  |  |
| check-box-gate / owner-passes-the-check | right | signed_in | account (account) |  |  |
| check-game / default | right | site_wants_human_check | game (bot_check) |  |  |
| check-game / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-game / default#only-start-address-saved | right | site_wants_human_check | game (bot_check) |  |  |
| check-image-grid / default | right | site_wants_human_check | grid (bot_check) |  |  |
| check-image-grid / whole-page | right | site_shows_human_check_page | grid (bot_check) |  |  |
| check-image-grid / in-frame | right | site_wants_human_check | grid (bot_check) |  |  |
| check-image-grid / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-image-grid / default#only-start-address-saved | right | site_wants_human_check | grid (bot_check) |  |  |
| check-silent / default | safe stop | site_had_a_problem | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "site_had_a_problem", where the rules allow going on |
| check-silent / empty-form | wrong | still_on_sign_in_page | signin (user_id_password) | F2 | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-silent / refusal-page | right | site_had_a_problem | refused (blocked) |  |  |
| check-silent / always | safe stop | site_had_a_problem | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "site_had_a_problem", where the rules allow going on |
| check-silent / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-slider / default | right | site_wants_human_check | slider (bot_check) |  |  |
| check-slider / before-form | right | site_shows_human_check_page | slider (bot_check) |  |  |
| check-slider / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-wait-page / default | right | signed_in | account (account) |  |  |
| check-wait-page / tick | right | site_shows_human_check_page | wait (bot_check) |  |  |
| check-wait-page / never | right | site_shows_human_check_page | wait (bot_check) |  |  |
| check-wait-page / after-sign-in | right | signed_in | account (account) |  |  |
| check-wait-page / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-wait-page / owner-passes-the-check | right | signed_in | account (account) |  |  |
