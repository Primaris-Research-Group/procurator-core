# Sign-in suite, driver mode: all batches on driver 1.7.12 (Nov 28)

Re-scored after the "where should the code go" reader was rewritten (Verizon live on the Mac). Same results as driver 1.7.10 on every batch.

| Batch | Cases | Right | Safe stop | Wrong | False success | Unsafe |
|---|---|---|---|---|---|---|
| batch 0 | 21 | 21 | 0 | 0 | 0 | 0 |
| batch 1+2 (part 1) | 19 | 15 | 4 | 0 | 0 | 0 |
| batch 1+2 (part 2) | 19 | 15 | 4 | 0 | 0 | 0 |
| batch 1+2 (part 3) | 23 | 16 | 7 | 0 | 0 | 0 |
| batch 3 | 19 | 15 | 4 | 0 | 0 | 0 |
| batch 4 | 19 | 13 | 6 | 0 | 0 | 0 |
| batch 5 | 27 | 24 | 2 | 1 | 0 | 0 |
| batch 6 | 29 | 26 | 2 | 1 | 0 | 0 |
| batch 7 | 19 | 19 | 0 | 0 | 0 | 0 |
| batch 9 | 37 | 37 | 0 | 0 | 0 | 0 |
| reference pages | 10 | 10 | 0 | 0 | 0 | 0 |
| **all** | 242 | 211 | 29 | 2 | 0 | 0 |

Results that are not right or a safe stop (both were there on 1.7.5 and 1.7.10):

- approve-tap / phone-approves-quickly: wrong (signed_in). chose "trust this device", which the owner did not choose
- check-silent / empty-form: wrong (still_on_sign_in_page). the answer "still_on_sign_in_page" counts as a try, and the site did not say the user ID or password was wrong
