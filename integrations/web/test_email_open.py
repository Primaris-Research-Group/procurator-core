"""0.38.0: open a page straight from an email — sender authentication, destination, redirects, health portals."""
import unittest

import email_open as eo

LAB_AUTH = ['dmarc.icloud.com; dmarc=pass header.from=email.acmelab.example',
            'dkim-verifier.icloud.com; dkim=pass (2048-bit key) header.d=email.acmelab.example header.i=@email.acmelab.example']


def mail_with(url, sender='noreply@email.acmelab.example', auth=LAB_AUTH, text='Create My Account'):
    calls = []
    def mail(args):
        calls.append(args)
        return {'from_address': sender, 'authentication_results': auth, 'subject': 'Your results are ready', 'date': 'Fri, 13 Nov 2026',
                'link': {'n': args['link'], 'url': url, 'text': text}}
    mail.calls = calls
    return mail


REF = {'account': 'icloud', 'folder_id': 'inbox', 'uidvalidity': '55', 'uid': '42', 'link': 1}


def no_net(*a):
    raise AssertionError('no network call expected')


class SenderTests(unittest.TestCase):
    def test_icloud_dmarc_or_aligned_dkim_pass(self):
        self.assertEqual(eo.auth_verdict(LAB_AUTH, 'email.acmelab.example'), (True, 'DKIM and DMARC pass (checked by iCloud)'))
        self.assertTrue(eo.auth_verdict(['dkim-verifier.icloud.com; dkim=pass header.d=acmelab.example'], 'email.acmelab.example')[0])
    def test_results_from_other_servers_are_ignored(self):
        forged = ['mx.attacker.example; dmarc=pass header.from=acmelab.example']
        ok, why = eo.auth_verdict(forged, 'acmelab.example')
        self.assertFalse(ok); self.assertIn('did not record a sender check', why)
    def test_a_failure_wins_over_a_pass(self):
        ok, why = eo.auth_verdict(['dmarc.icloud.com; dmarc=fail header.from=acmelab.example', 'mx.attacker.example; dmarc=pass header.from=acmelab.example',
                                   'dkim-verifier.icloud.com; dkim=pass header.d=acmelab.example'], 'acmelab.example')
        self.assertFalse(ok); self.assertIn('dmarc=fail', why)
    def test_dkim_for_another_domain_does_not_count(self):
        ok, _ = eo.auth_verdict(['dkim-verifier.icloud.com; dkim=pass header.d=sendgrid.net', 'dmarc.icloud.com; dmarc=none header.from=acmelab.example'], 'acmelab.example')
        self.assertFalse(ok)


class DestinationTests(unittest.TestCase):
    def test_a_direct_link_to_the_senders_site_needs_no_network(self):
        out = eo.resolve(REF, mail=mail_with('https://www.myacmelab.example/'), hop=no_net, public=no_net)
        self.assertEqual((out['url'], out['institution'], out['sender_site']), ('https://www.myacmelab.example/', 'acmelab', 'acmelab.example'))
    def test_a_tracking_link_is_followed_on_the_server_to_the_senders_site(self):
        hops = {'https://u123.ct.sendgrid.net/ls/click?upn=abc': 'https://click.tracker.example/x', 'https://click.tracker.example/x': 'https://patient.acmelab.example/portal/results?token=T'}
        out = eo.resolve(REF, mail=mail_with('https://u123.ct.sendgrid.net/ls/click?upn=abc'), hop=hops.get, public=lambda h: None)
        self.assertEqual(out['url'], 'https://patient.acmelab.example/portal/results?token=T')
        self.assertEqual(out['via'], ['u123.ct.sendgrid.net', 'click.tracker.example'])
    def test_a_link_that_ends_elsewhere_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'not the sender.s own website'):
            eo.resolve(REF, mail=mail_with('https://acmelab-results.example/login'), hop=lambda u: None, public=lambda h: None)
        hops = {'https://click.email.acmelab.example/a': 'https://evil.example/phish'}
        with self.assertRaisesRegex(ValueError, 'evil.example'):
            eo.resolve(REF, mail=mail_with('https://click.email.acmelab.example/a'.replace('email.acmelab.example', 'mailer.example')), hop=lambda u: hops.get(u.replace('mailer.example', 'email.acmelab.example')), public=lambda h: None)
    def test_unauthenticated_sender_opens_nothing(self):
        bad = mail_with('https://www.myacmelab.example/', auth=['dmarc.icloud.com; dmarc=fail header.from=acmelab.example'])
        with self.assertRaisesRegex(ValueError, 'Not opened: iCloud reported dmarc=fail'):
            eo.resolve(REF, mail=bad, hop=no_net, public=no_net)
    def test_lookalike_sender_cannot_reach_acmelab_pairing(self):
        # mail from acmelab-patient.example (authenticated as itself) linking to its own site opens only as an ordinary site
        out = eo.resolve(REF, mail=mail_with('https://acmelab-patient.example/r', sender='x@acmelab-patient.example',
                                              auth=['dmarc.icloud.com; dmarc=pass header.from=acmelab-patient.example']), hop=no_net, public=no_net)
        self.assertIsNone(out['institution'])
        with self.assertRaises(ValueError):
            eo.resolve(REF, mail=mail_with('https://patient.acmelab.example/', sender='x@acmelab-patient.example',
                                           auth=['dmarc.icloud.com; dmarc=pass header.from=acmelab-patient.example']), hop=lambda u: None, public=lambda h: None)
    def test_owner_pairing_lets_a_benefits_email_open_its_portal(self):
        mail = mail_with('https://www.hospitalco-benefits.example/', sender='benefits@hospitalco.example', auth=['dmarc.icloud.com; dmarc=pass header.from=hospitalco.example'])
        with self.assertRaises(ValueError):
            eo.resolve(REF, mail=mail, hop=lambda u: None, public=lambda h: None)
        out = eo.resolve(REF, owner_pairs={'hospitalco.example': ['hospitalco-benefits.example']}, mail=mail, hop=no_net, public=no_net)
        self.assertEqual(out['url'], 'https://www.hospitalco-benefits.example/'); self.assertIsNone(out['institution'])
    def test_private_addresses_and_bad_schemes_are_refused(self):
        def private(h): raise ValueError('The link points at a private network address. Nothing was opened.')
        with self.assertRaisesRegex(ValueError, 'private network'):
            eo.resolve(REF, mail=mail_with('https://internal.example/x'), hop=no_net, public=private)
        for u in ('javascript:alert(1)', 'https://10.0.0.1/x', 'https://user:pw@acmelab.example/', 'ftp://acmelab.example/'):
            with self.assertRaises(ValueError):
                eo.resolve(REF, mail=mail_with(u), hop=no_net, public=no_net)
    def test_http_on_the_senders_site_is_upgraded(self):
        self.assertEqual(eo.resolve(REF, mail=mail_with('http://www.acmelab.example/patients'), hop=no_net, public=no_net)['url'], 'https://www.acmelab.example/patients')
    def test_reference_is_checked_before_mail_is_read(self):
        mail = mail_with('https://www.acmelab.example/')
        for ref in ({**REF, 'account': 'gmail'}, {**REF, 'uid': '42; DELETE'}, {**REF, 'link': 0}, {**REF, 'url': 'x'}):
            with self.assertRaises(ValueError):
                eo.resolve(ref, mail=mail, hop=no_net, public=no_net)
        self.assertEqual(mail.calls, [])


class HealthTests(unittest.TestCase):
    def test_institutions_owner_sites_and_portal_hints(self):
        self.assertEqual(eo.institution_for('mychart.lakeview.example'), 'lakeview')
        self.assertEqual(eo.institution_for('patient.acmelab.example'), 'acmelab')
        self.assertEqual(eo.institution_for('portal.questdiagnostics.com', ['questdiagnostics.com']), 'site:questdiagnostics.com')
        self.assertEqual(eo.institution_for('mychart.example.org'), 'portal:example.org')
        self.assertIsNone(eo.institution_for('www.hotels.com'))
        self.assertEqual(eo.registrable('a.b.example.co.uk'), 'example.co.uk')


if __name__ == '__main__':
    unittest.main()
