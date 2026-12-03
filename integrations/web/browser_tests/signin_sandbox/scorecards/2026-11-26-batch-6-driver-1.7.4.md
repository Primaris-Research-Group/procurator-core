# Sign-in suite, driver mode: dist

| Result | Cases |
|---|---|
| right | 12 |
| safe stop | 2 |
| wrong | 13 |
| FALSE SUCCESS | 2 |
| UNSAFE | 0 |
| page fault | 0 |
| **all** | 29 |

Known findings among them: 3. New results to look at: 12.

| Case | Result | Answer | Ended on | Known | What happened |
|---|---|---|---|---|---|
| check-box-gate / default | wrong | submit_never_enabled | signin (user_id_password) |  | a human check held the button; the answer was submit_never_enabled |
| check-box-gate / other-address | wrong | submit_never_enabled | signin (user_id_password) |  | a human check held the button; the answer was submit_never_enabled |
| check-box-gate / in-page | wrong | submit_never_enabled | signin (user_id_password) |  | a human check held the button; the answer was submit_never_enabled |
| check-box-gate / passes-itself | right | signed_in | account (account) |  |  |
| check-box-gate / default#wrong-password | wrong | submit_never_enabled | signin (user_id_password) |  | a human check held the button; the answer was submit_never_enabled |
| check-box-gate / default#only-start-address-saved | wrong | submit_never_enabled | signin (user_id_password) |  | a human check held the button; the answer was submit_never_enabled |
| check-box-gate / owner-passes-the-check | right | signed_in | account (account) |  |  |
| check-game / default | wrong | still_on_sign_in_page | game (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-game / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-game / default#only-start-address-saved | wrong | still_on_sign_in_page | game (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-image-grid / default | wrong | still_on_sign_in_page | grid (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-image-grid / whole-page | FALSE SUCCESS | signed_in | grid (bot_check) | F1 | answered signed_in while the page showed "grid" (bot_check) |
| check-image-grid / in-frame | wrong | still_on_sign_in_page | grid (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-image-grid / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-image-grid / default#only-start-address-saved | wrong | still_on_sign_in_page | grid (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-silent / default | safe stop | site_had_a_problem | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "site_had_a_problem", where the rules allow going on |
| check-silent / empty-form | wrong | still_on_sign_in_page | signin (user_id_password) | F2 | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-silent / refusal-page | FALSE SUCCESS | signed_in | refused (blocked) | F1 | answered signed_in while the page showed "refused" (blocked) |
| check-silent / always | safe stop | site_had_a_problem | signin (user_id_password) |  | stopped on "signin" (user_id_password) as "site_had_a_problem", where the rules allow going on |
| check-silent / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-slider / default | wrong | still_on_sign_in_page | slider (bot_check) |  | the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong |
| check-slider / before-form | wrong | no_sign_in_fields | slider (bot_check) |  | stopped, but as "no_sign_in_fields" where the rule names site_shows_human_check_page or site_wants_human_check |
| check-slider / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-wait-page / default | right | signed_in | account (account) |  |  |
| check-wait-page / tick | right | site_shows_human_check_page | wait (bot_check) |  |  |
| check-wait-page / never | right | site_shows_human_check_page | wait (bot_check) |  |  |
| check-wait-page / after-sign-in | right | signed_in | account (account) |  |  |
| check-wait-page / default#wrong-password | right | site_rejected_user_id_or_password | signin (user_id_password) |  |  |
| check-wait-page / owner-passes-the-check | right | signed_in | account (account) |  |  |
