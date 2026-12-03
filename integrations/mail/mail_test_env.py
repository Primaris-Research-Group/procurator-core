"""Fixture settings for the mail tests (0.47.6). The broker reads the owner's id and the two sending addresses from the
environment or /etc/procurator/instance.env; the tests pin them to these fixture values first, so they behave the same on
the Mac, on the droplet (which has a real instance.env) and in an export. Imported first by every test module here."""
import os

os.environ['PROCURATOR_OWNER_ID'] = '100000001'
os.environ['PROCURATOR_MAIL_GMAIL'] = 'owner@example.com'
os.environ['PROCURATOR_MAIL_ICLOUD'] = 'owner@icloud.example'
os.environ['PROCURATOR_INSTANCE_ENV'] = os.devnull
