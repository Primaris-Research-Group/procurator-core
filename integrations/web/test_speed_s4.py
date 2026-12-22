"""0.59.0 (speed S4): a click the browser refused because the page had just drawn the control again.

Batch S page s2 on the Mac: 5 of 6 fast cases ended "unconfirmed", "Element is not attached to the DOM". Playwright refuses a
click on an element that has left the page before any input reaches it, so nothing was pressed. Driver 0.48.0 takes the
announced effect back on the same pipe (effect_withdrawn) and tries again with the new control. The server counts an effect
out again only on that frame: a driver that stopped with every effect taken back reached nothing, and says not_dispatched.
The driver's side, in a real Chrome, is integrations/web-plugin/runner.detached.test.cjs."""
import json
import unittest

from broker import driver_result


def frames(*items):
    return '\n'.join(json.dumps(x) for x in items)


V2 = {'event': 'protocol', 'version': 2}
ACTION = {'event': 'phase', 'stage': 'action'}
STARTED = {'event': 'effect_started'}
BACK = {'event': 'effect_withdrawn', 'why': 'detached_before_click'}


class WithdrawnEffect(unittest.TestCase):
    def test_an_effect_taken_back_counts_as_nothing_reached_the_page(self):
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, BACK), 'act', 1, timed_out=True)['kind'], 'not_dispatched')

    def test_a_second_effect_after_the_retry_stays_uncertain(self):
        # taken back, tried again, and the second click was announced: that one may have been pressed
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, BACK, STARTED), 'act', 1, timed_out=True)['kind'], 'unconfirmed')

    def test_one_of_two_effects_taken_back_stays_uncertain(self):
        # a typed field (kept) and a click that was taken back: the typing reached the page
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, STARTED, BACK), 'act', 2, timed_out=True)['kind'], 'unconfirmed')

    def test_a_withdrawal_alone_never_makes_an_uncertain_step_look_untouched(self):
        # a stray or repeated withdrawal cannot push the count below what was announced and hide an effect
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, BACK, BACK, STARTED), 'act', 1, timed_out=True)['kind'], 'unconfirmed')

    def test_the_drivers_own_answer_still_wins(self):
        final = {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'action', 'error_type': 'driver_error'}
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, BACK, final), 'act', 1)['kind'], 'not_dispatched')
        final = {'ok': False, 'kind': 'unconfirmed', 'error_stage': 'action', 'error_type': 'driver_error'}
        self.assertEqual(driver_result(frames(V2, ACTION, STARTED, BACK, final), 'act', 1)['kind'], 'unconfirmed')


if __name__ == '__main__':
    unittest.main()
