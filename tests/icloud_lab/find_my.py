"""A made-up Find My for the tests: fabricated devices in memory. No Apple, no browser, no address, no real place.

FakeFindMy is what the owner has in front of them: a list, one chosen device and Play Sound. It has nothing that erases, locks, marks as
lost, shares or removes, because no step of ours leads there. Owner reads a card, follows its steps by hand and answers with one word.
"""
DEVICES = {
    'made-up-phone': {'name': 'Made-up phone', 'online': True, 'place': 'Lab room A', 'seen': 'now'},
    'made-up-tablet': {'name': 'Made-up tablet', 'online': False, 'place': 'Lab room B', 'seen': '3 hours ago'},
    'made-up-watch': {'name': 'Made-up watch', 'online': False, 'place': None, 'seen': None}}


class FakeFindMy:
    def __init__(self):
        self.devices = {k: dict(v) for k, v in DEVICES.items()}
        self.chosen, self.queued, self.sounded = None, [], []

    def view(self):
        return [(k, d['name'], 'online' if d['online'] else 'offline') for k, d in self.devices.items()]

    def select(self, ref):
        if ref not in self.devices:
            raise KeyError(ref)
        self.chosen = ref
        d = self.devices[ref]
        return {'status': 'current' if d['online'] else 'last_known' if d['place'] else 'no_location', 'place': d['place'], 'seen': d['seen']}

    def play_sound(self):
        if self.chosen is None:
            raise ValueError('choose a device first')
        (self.sounded if self.devices[self.chosen]['online'] else self.queued).append(self.chosen)

    def connect(self, ref):
        """The device comes back online: a sound that was asked for while it was away plays now."""
        self.devices[ref]['online'] = True
        self.sounded += [r for r in self.queued if r == ref]
        self.queued = [r for r in self.queued if r != ref]


class Owner:
    """The person. Everything they do in Find My they do by hand; the only thing that comes back from them is the word they say."""

    def __init__(self, page, wants, gives_up=False):
        self.page, self.wants, self.gives_up, self.cards = page, wants, gives_up, []

    def receive(self, text, rows):
        self.cards.append((text, rows))

    def act(self, action):
        if self.gives_up:
            return 'cancelled'
        shown = self.page.select(self.wants)
        if action == 'play_sound':
            self.page.play_sound()
        return 'owner_reported' if shown['status'] == 'current' else 'offline'
