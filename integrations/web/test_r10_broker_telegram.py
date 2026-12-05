"""0.56.1 r10 (E1, from the MyChart kit branch, Dec 3): health.py (/healthread request) and task_controller.py (the read-only
portal task notice) call telegram() on the broker, which had none; each call raised inside a try, so neither message was ever
sent. The broker now has telegram(), which sends to the owner's chat through the provider."""
import inspect
import types
import unittest

import broker
import health
import task_controller


class BrokerTelegram(unittest.TestCase):
    def test_broker_has_telegram_and_it_reaches_the_owner(self):
        self.assertTrue(callable(getattr(broker.Broker, 'telegram', None)))
        sent = []
        fake = types.SimpleNamespace(provider=types.SimpleNamespace(telegram=lambda m: sent.append(m) or {'ok': True}))
        self.assertEqual(broker.Broker.telegram(fake, 'PROCURATOR asks to read your labs (health).'), {'ok': True})
        self.assertEqual(sent, ['PROCURATOR asks to read your labs (health).'])

    def test_the_two_health_notices_go_through_it(self):
        self.assertIn("self.b.telegram('PROCURATOR asks to read your", inspect.getsource(health))
        self.assertIn("b.telegram('Reading your '", inspect.getsource(task_controller))


if __name__ == '__main__':
    unittest.main()
