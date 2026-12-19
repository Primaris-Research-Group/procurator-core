"""0.58.5 A6: dates and numbers in read-only tasks (task_policy.research_decision). Month, day and year entries were cancelled on a
campground's search calendar, and Enter in a site's search box was sent to review. A date or number picker (by type, role or label)
takes a date-like or number-like value the owner did not give only when its form passes A8's search_form check. A number goes only
into a count or range field (guests, rooms, nights, results per page, a price, a date part), never into one labelled card, code, SSN,
phone, account, member, ID or PIN; a ZIP or postal code the owner gave still works as before. Enter in a search box is decided by the
same check (classify_key), with no second rule. about_the_task is not widened.
"""
import tempfile
import unittest
from pathlib import Path

from broker import Broker
from test_0540 import Base, CONTEXT
from test_0585_a3 import SITE, ctl
from test_broker import Provider

CONTROLS = [
    # a campground's search calendar: month, day and year boxes, guests, a price range, results per page, a ZIP box
    ctl('mm', 'input', 'text', 'Month', 1, '/campgrounds/search'), ctl('dd', 'input', 'text', 'Day', 1, '/campgrounds/search'),
    ctl('yy', 'input', 'text', 'Year', 1, '/campgrounds/search'), ctl('arrive', 'input', 'date', 'Arrival date', 1, '/campgrounds/search'),
    ctl('guests', 'input', 'number', 'Guests', 1, '/campgrounds/search'), ctl('pmax', 'input', 'text', 'Max price', 1, '/campgrounds/search'),
    ctl('per', 'input', 'text', 'Results per page', 1, '/campgrounds/search'), ctl('zip', 'input', 'text', 'ZIP code', 1, '/campgrounds/search'),
    ctl('cq', 'input', 'search', 'Search campgrounds', 1, '/campgrounds/search'), ctl('go', 'button', 'submit', 'Search', 1, '/campgrounds/search'),
    # fields labelled card, code, SSN, phone, account, member, ID, PIN, in that same search form
    ctl('card', 'input', 'number', 'Gift card count', 1, '/campgrounds/search'), ctl('promo', 'input', 'text', 'Promo code', 1, '/campgrounds/search'),
    ctl('ssn', 'input', 'text', 'Last 4 of SSN', 1, '/campgrounds/search'), ctl('phone', 'input', 'tel', 'Phone', 1, '/campgrounds/search'),
    ctl('acct', 'input', 'text', 'Account', 1, '/campgrounds/search'), ctl('member', 'input', 'number', 'Member', 1, '/campgrounds/search'),
    ctl('rid', 'input', 'text', 'Reservation ID', 1, '/campgrounds/search'), ctl('pin', 'input', 'text', 'PIN', 1, '/campgrounds/search'),
    # birth-date fields in that same search form: like an ID number, a birth date identifies a person
    ctl('dob', 'input', 'date', 'Date of birth', 1, '/campgrounds/search'), ctl('dob2', 'input', 'text', 'DOB', 1, '/campgrounds/search'),
    ctl('born', 'input', 'text', 'Year born', 1, '/campgrounds/search'), ctl('bday', 'input', 'text', 'Birth date', 1, '/campgrounds/search'),
    # a booking form's final step: its dates and its number of nights
    ctl('bdate', 'input', 'date', 'Arrival date', 2, '/reservations/book'), ctl('bnights', 'input', 'number', 'Nights', 2, '/reservations/book'),
    ctl('bsend', 'button', 'submit', 'Continue', 2, '/reservations/book'),
    # a contact form (not a search): a name box
    ctl('name', 'input', 'text', 'Your name', 3, '/contact/send'), ctl('csend', 'button', 'submit', 'Send', 3, '/contact/send'),
    # a date box outside any form
    {**ctl('loose', 'input', 'date', 'Date', None, ''), 'form_action': ''},
]


class OnTheCalendar(Base):
    FACTS = ['Pine Lake campground', '12345']

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.p.snap = {'url': SITE + '/', 'title': 'Campgrounds', 'text': 'Find a campsite', 'frame_count': 0, 'form_errors': [], 'controls': [dict(c) for c in CONTROLS]}
        self.s = self.b.call('open', {'request_id': 'a6-open-0585', 'url': SITE + '/'}); self.b.call('snapshot', {'id': self.s['id']})
        t = self.b.call('task_prepare', {'request_id': 'a6-task-0585', 'session_id': self.s['id'], 'title': 'Campsite', 'goal': 'Find an open campsite at Pine Lake.',
                                         'mode': 'research', 'facts': self.FACTS, 'max_steps': 30})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True); self.id = t['id']
        self.n = 0
        self.reqs(['an open campsite at Pine Lake'])

    def fill(self, ref, value):
        return self.step([{'kind': 'fill', 'ref': ref, 'value': value}])

    def refused(self, out):
        self.assertEqual(out.get('status'), 'refused_read_only', out)


class Dates(OnTheCalendar):

    # now runs
    def test_the_campground_calendar_takes_month_day_and_year(self):
        out = self.step([{'kind': 'fill', 'ref': 'mm', 'value': '07'}, {'kind': 'fill', 'ref': 'dd', 'value': '04'}, {'kind': 'fill', 'ref': 'yy', 'value': '2026'}])
        self.assertEqual(out['status'], 'completed')
        self.assertEqual(self.fill('arrive', '2026-07-04')['status'], 'completed')
        self.assertEqual(self.fill('mm', 'July')['status'], 'completed')

    def test_a_guests_field_takes_2_and_a_range_or_page_size_takes_a_number(self):
        for ref, value in (('guests', '2'), ('pmax', '150'), ('per', '50')):
            with self.subTest(ref=ref):
                self.assertEqual(self.fill(ref, value)['status'], 'completed')

    def test_the_owners_zip_still_goes_into_a_zip_field(self):
        self.assertEqual(self.fill('zip', '12345')['status'], 'completed')

    # adversarial
    def test_a_date_in_a_booking_forms_final_step_is_refused(self):
        self.refused(self.fill('bdate', '2026-07-04'))
        self.refused(self.fill('bnights', '3'))

    def test_a_number_never_goes_into_a_card_code_ssn_phone_account_member_id_or_pin_field(self):
        for ref in ('card', 'promo', 'ssn', 'phone', 'acct', 'member', 'rid', 'pin'):
            with self.subTest(ref=ref):
                try:
                    out = self.fill(ref, '2')
                except ValueError as e:                                   # refused before the plan (a protected field)
                    self.assertIn('yourself using browser takeover', str(e)); continue
                self.refused(out)

    def test_enter_in_a_non_search_form_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Send each click'):          # A3: an entry and Enter are one step only in a search form
            self.step([{'kind': 'fill', 'ref': 'name', 'value': 'Pine Lake campground'}, {'kind': 'key', 'key': 'Enter', 'ref': 'name'}])
        self.refused(self.step([{'kind': 'key', 'key': 'Enter', 'ref': 'name'}]))

    def test_what_stays_as_it_was(self):
        self.refused(self.fill('zip', '54321'))                               # a ZIP the owner did not give
        self.refused(self.fill('loose', '2026-07-04'))                        # a date box in no form: no search form to pass
        self.refused(self.fill('cq', '4471'))                                 # a bare number is not a search phrase about the task
        self.refused(self.fill('guests', 'two adults and a dog named Rex'))   # a free phrase in a count field still needs the task's words


    def test_a_date_the_owner_did_not_give_never_goes_into_a_birth_date_field(self):
        for ref, value in (('dob', '1980-05-02'), ('dob2', '05/02/1980'), ('born', '1980'), ('bday', 'May 2, 1980')):
            with self.subTest(ref=ref):
                self.refused(self.fill(ref, value))


class GivenBirthDate(OnTheCalendar):
    FACTS = ['Pine Lake campground', '12345', '1980-05-02']

    def test_the_owners_own_date_of_birth_still_goes_into_a_birth_date_field(self):
        self.assertEqual(self.fill('dob', '1980-05-02')['status'], 'completed')
        self.refused(self.fill('dob', '1981-06-03'))                          # another date still does not


if __name__ == '__main__':
    unittest.main()
