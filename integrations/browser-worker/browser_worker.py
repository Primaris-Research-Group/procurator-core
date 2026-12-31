#!/usr/bin/env python3
"""PROCURATOR home browser worker 1.0 (web 0.19.0, browsing plan Phase 5). Runs on the owner's PC inside Ubuntu (WSL2)
and, since 1.2.0 (web 0.35.0, Mac browser node plan 2026-11-15), natively on his Mac under a LaunchAgent.

It drives a real Google Chrome on this machine (on their home internet) for the assistant's browser tasks:
- persistent Chrome profiles under ~/Procurator/browser/profiles/<name> (sign-ins stay on this PC); since 1.1.0 (web 0.20.3)
  the droplet normally asks for one shared profile, "procurator", so history, cache and sign-ins carry over between tasks,
  session cookies are kept when Chrome closes ("continue where you left off") and Chrome is shut down cleanly,
- the same Node driver (runner.cjs) and the same broker gates as the cloud browser,
- it PULLS jobs from the droplet over SSH with a restricted key that can only run the relay in browser mode
  (bhello / bpull / bresult); the droplet never connects to this PC and no port is opened here,
- it refuses the never-browsed sites (banks, brokerages, payment apps) itself, before any navigation.

Commands:
  python3 browser_worker.py run        the loop (Windows scheduled task "PROCURATOR browser (<Windows user>)"; on the Mac the
                                       LaunchAgent org.primaris.procurator.browser)
  python3 browser_worker.py check      configuration, Chrome, Node, relay reachability
  python3 browser_worker.py profiles   list site profiles and whether they are marked signed in
  python3 browser_worker.py vault-pair   pair this machine with the PROCURATOR vault (once, at this machine; see vault_machine.py)
  python3 browser_worker.py join 'SERVER CODE'     add this computer with the join line from Dashboard > Machines (0.57.4; one approval)
  python3 browser_worker.py vault-import [FILE] [--yes]   import passwords from an export file into the vault (0.57.4; one passkey approval)
  python3 browser_worker.py vault-status whether this machine is paired, with which passkeys, and where its key is kept
  python3 browser_worker.py vault-passkey add NAME SIGN-IN-ADDRESS [--label "Uber Eats"] [--user EMAIL]
                                       1.4.0: give PROCURATOR its own passkey on a site you sign in to with a passkey (at
                                       this machine; you sign in once yourself, then click the site's "Create a passkey")
  python3 browser_worker.py vault-passkey list | remove NAME
  python3 browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account EMAIL [--label "a jobs site"] [--also OTHER-ADDRESS] [--wait SECONDS]
                                       1.9.0: a site you enter with "Sign in with Google" (Google already signed in in this
                                       computer's PROCURATOR browser). Nothing secret is saved. --wait (up to 20): when Google
                                       asks you to verify, wait that long for you to answer at this computer. --also: another
                                       address of the same website the sign-in comes back to (up to four)
  python3 browser_worker.py vault-google list | remove NAME
  python3 browser_worker.py vault-any-address status | on | off
      1.9.5: whether a vault sign-in on the page that is open may run on an address that is not saved with the login, after the
      owner's Face ID approval of that exact address. Off unless switched on here, at this computer.
  python3 browser_worker.py owner-chrome status | on PROFILE | off PROFILE
  python3 browser_worker.py webgl status | on | off            (a PC only)
                                       1.9.0, at this machine only: let Chrome itself be signed in to your Google account in
                                       that profile, with Chrome's own password manager and passkeys on (off by default)
  python3 browser_worker.py wslconfig PATH [--keep]
                                       1.7.28, Windows only (the installer runs it): turn off Windows' localhost pass-through
                                       in this Windows account's .wslconfig; --keep only reports
"""
import base64, glob, hashlib, json, os, platform, re, shutil, signal, socket, stat, subprocess, sys, tempfile, threading, time, urllib.parse, urllib.request

VERSION = '1.9.9'   # 1.9.9 (Dec 31, web 0.60.0): the vault signs in at the places the owner approves on a picture of the page (point_vault.cjs), whatever the page is built of; the driver sees, marks and gestures (hands.cjs). 1.9.8 (Dec 27, web 0.59.15): a file the browser downloads goes to the server for the owner's library, and one that is already in Downloads can be fetched by name (job `downloads`); Chrome's own permission boxes (location, notifications, camera, microphone) are reported and answered as the owner says (driver 0.51.0). Earlier: 1.9.7 (Dec 27): Chrome's own account box ("Continue as NAME") is read and pressed, by a listener that starts with the browser (driver 0.50.0); a bank the owner opened with /sitepolicy opens here too. 1.9.6 (Dec 25): the vault starts again from the site's home page when the saved sign-in address is dead, reads human checks from the browser's frame list and waits for one that holds the form before it types (vault_driver.cjs); step 2 of the Windows file asks for no server address. 1.9.5 (Dec 25): a vault sign-in on the page that is open (here), the owner's any-address switch at this computer (vault-any-address), and driver 0.49.0 (elements a page handles with a script are listed and pressed). 1.9.4 (Dec 24): Sign in with Google also when Chrome answers with its own account box; a site you are signed in to already is said before you are asked; an address that was not saved is named. 1.9.3 (Dec 23): a join line that fails says why and is asked for again (up to 5 times), every line of the installer in the computer's language, and driver 0.48.1. 1.9.2 (Dec 21; 1.9.1 is the speed release's number): the vault reads Spanish sign-in pages by the same rules as English ones (signin_words), and this program asks its own questions in Spanish on a Spanish computer. And the pages this program shows on this computer (password import, pairing) have PROCURATOR's logo and the website's look; nothing they do changed. Earlier: 1.9.0 (Dec 16; sites that offer only "Sign in with Google"): the vault's "Sign in with Google" step (vault_driver.cjs `google`, vault_machine.py: a Google login added and kept at this machine, the site's own Google button and the saved account's tile pressed after the owner's approval, nothing typed, every other Google screen left to the owner) and the owner's Chrome mode (`owner-chrome on PROFILE`, at this machine only, off by default: Chrome's own sign-in, password manager and passkeys stay on in that profile). Earlier: 1.8.2 (Dec 12, web 0.57.7): ANY SAVED LOGIN ON ANY PAIRED COMPUTER: the vault job 'copy' also seals this computer's logins for another computer on the strength of that computer's own pairing approval (the owner's passkey signature over its name and key, checked here against the passkeys this computer was paired with), so a login saved before a computer was paired reaches it without a further approval; a computer the owner removed is remembered here (vault job 'revoke') and never sealed for again. THE PAGE WATCH acts sooner on a page whose memory is exploding (ALDI, Dec 12: 2 GB to 7.4 GB between two looks): at once at twice the memory line or when it grew by 1 GB since the last look, and it looks every 3 s while a page is hot; before it stops a page it asks Chrome what that page is running (the top script frames by address and function name, the page's own counters: nodes, listeners, script heap), and writes that to this log. Earlier: 1.8.1 (Dec 12, web 0.57.5): the dashboard's Vault page starts a password import or a pairing on this computer (vault jobs import_open and pair_open): a page opens here in the everyday browser, to choose the export file (or one found in Downloads), tick the logins and see the code to compare; nothing is typed in a terminal. Under WSL these pages (and vault-import's review page) listen on this Ubuntu's own address, because 1.7.28 turned off Windows' localhost pass-through. Earlier: 1.8.0 (Dec 11, web 0.57.4, Install Manager): vault-import (passwords from an export file, sealed here for every paired computer after one passkey approval; review page on 127.0.0.1) and the vault job 'copy' (seal this computer's logins for another paired computer). Earlier: 1.7.30 (Dec 11, web 0.57.3): carries browser driver 0.47.1, which reads a downloaded PDF or text file and keeps a copy in Downloads (Leaveco, Dec 10). 1.7.29 (Dec 11, web 0.57.3; a regulator's complaint form, Dec 10): driver 0.47.0, which answers a site's own "Are you sure?" boxes by rule and reports them, and the dialog watch: one long-lived driver process per browser sees every such box as it opens; a box held open makes the next job answer at once (page_dialog_open) instead of waiting out a minute, and a confirm that opens just after an approved final step is answered by the same rule. Earlier: 1.7.28 (Dec 5, a Windows PC that more than one person uses, each in their own Windows account): the installer gives each Windows account its own scheduled task ("PROCURATOR browser (<Windows user>)"; the single name let one account's install or --remove replace or delete another account's task) and turns off Windows' localhost pass-through for this account's Ubuntu (.wslconfig, [wsl2] localhostForwarding=false: Windows' localhost is shared by every signed-in account, and Chrome's control port has no password); `check` tests whether Windows' localhost reaches this Ubuntu; new command `wslconfig`. The driver is unchanged. Earlier: 1.7.26 (Dec 2 evening, web 0.56.1, fix list F25, F24, F14): the page watch (a page process that runs away or answers nothing is stopped and its page loaded again; the server tells the owner), "the page is busy" before a job instead of a minute's wait, one log line per driver job, and browser driver 0.45.10. Earlier: 1.7.25 (Dec 2, web 0.55.1, Codex pass 1): carries browser driver 0.45.9 (the never-list is enforced in the browser: a navigation of the working page to a never-list website fails before it leaves the browser; an entry that cannot be read back, or whose box was replaced, never counts as typed, and a send waits; on a page with many links the page's own fields and buttons are listed before links). # 1.7.24 (Dec 1, web 0.55.0, Phase 6 release 4): carries browser driver 0.45.8 (a light page read when a full one did not complete; each control names its form, so a form's entries and its send button can be one approved action, and the button is pressed only if every entry took). # 1.7.23 (Dec 1, web 0.54.5): carries browser driver 0.45.7 (over 120 controls, what is on the screen is listed first: microsoft.com's "Sign in" links were never listed). # 1.7.22 (Dec 1, web 0.54.3): carries browser driver 0.45.6 (the open browser: any web address for pictures, reading, clicks and redirects; up to 4 tabs, opened, switched and closed on request). # 1.7.21 (Dec 1, web 0.54.2): carries browser driver 0.45.5 (a screenshot is taken wherever the page has gone; in the owner's relaxed mode the big sign-in services count as the site). Before, 1.7.20: 1.7.20 (Nov 30 night, web 0.54.1): carries browser driver 0.45.4 (a page read names its closed sections: a closed <details> summary, aria-expanded=false outside menus). Before, 1.7.19: 1.7.19 (Nov 30 night, web 0.54.0): carries browser driver 0.45.3 (stay on the site: a tab the page opens by itself, such as an advertisement, is closed at once and named in the answer, never followed). Before, 1.7.18: 1.7.18 (Nov 30 night): vault driver: after the password the page is watched until it settles, and a "verify your identity" question in a dialog over the account page (Log Out in its header) is read, never taken for signed in (pet insurance, twice); carries browser driver 0.45.2 (half an emoji never leaves the driver; a tab Okta's dashboard opens a moment after the click is followed). Before, 1.7.17: 1.7.17 (Nov 30 evening): carries browser driver 0.45.1 (the owner's screenshot always arrives or says why: three ways to take it, password and code boxes painted over in every frame; a single sign-on tab followed to the app). 1.7.16 (Nov 30, Phase 6 release 2): carries browser driver 0.45.0 (key steps: Enter in a search box, Escape; drop zones listed and given files by drag and drop; editable search boxes; credential field names as whole words; the page-tool call with the Tool object). Before: 1.7.15 (Nov 28, Stage 3): carries browser driver 0.44.0 (hour grids read as one entry; the grid operation). Before: 1.7.14 (Nov 28, Verizon, fourth run): the choice was read and pressed, Verizon moved to another of its addresses, and the choose step called that a wrong address and blanked the tab. The saved-addresses rule is for typing; after a choice the page may land anywhere. Before: 1.7.13 (Nov 28, Verizon, third run): 1.7.12 read no way on the live page. The reader no longer takes a page-wide wrapper for site furniture, reads a native dropdown a site draws over, offers a destination that is only shown, and logs what such a screen is made of when it reads nothing. Before: 1.7.12 (Nov 28, Verizon live on the Mac): the "where should the code go" reader reads only the part of the page that asks (never the site's menus) and knows dropdowns, drawn dropdowns, menu buttons, rows, two-step choices and a send button that wakes late. Before: 1.7.11 (Nov 28, MyChart Central's link to a health system): tabs, phase 1. Carries browser driver 0.43.0: a tab that a click opens on another website is kept open and named when the droplet asks, instead of being read for its address and closed (which threw away the sign-in the site passed to it); later steps run in the tab the droplet names; a new `tabs` job lists the open tabs (addresses without their query) and closes the ones named. The vault is unchanged. 1.7.10 (Nov 27, sandbox batch 9: patient-portal sign-ins that hop to a shared identity site; and the two Verizon gaps): a remember-this-device choice on the screen where the code is chosen or typed (a tick box the site ticked, or Verizon's "Remember verification on this device" selected) follows the owner's saved choice, not the site's; a way the owner approves in an app ("Send notification") is waited on for up to 40 s with nothing pressed, then signed in, or no_phone_approval (not a try); "Log in with the <network> account", the only way in on a practice page, is pressed (never a social company, a passkey, a code or a link: typing still needs the shared address saved with the login); after the password or the code on a hop's identity site, the visitor is signed in only once the page has left that site or shows Sign out: a slow way back ("Returning you to your organisation...") is waited for, and a screen that stays there, such as a list of linked organisations, is another_screen_on_identity_site (never sent to the sign-in agent, never a try; before: "signed in"). 1.7.9 (Nov 27, Lakeview through MyChart Central; Verizon on Nov 26): a site that asks where to send its one-time code ("How would you like to receive the code? Text to my phone / Send to my email", "Select how you want to verify") is no longer an unknown screen or a code screen: the vault reads the site's ways (text, email, call, app, push; at most six) and answers needs_choice, keeping this browser for the sign-in; nothing is pressed until the owner chooses on the phone approval page; the choice must be one of the ways read here, is used once, and is pressed as read (a radio by its label, then the site's own Send button; a button way by itself); then the code step as before. 1.7.8 (Nov 27, Lakeview MyChart and the patient-portal sandbox, batch 7): a sign-in map's box that is there but not usable yet (disabled, covered or still being laid out) is looked at again for up to 8 s before the map is called changed; a password box a map lists on a user-ID-first screen, which no person can use there, is left for after Continue instead of failing the map; before Continue the page is read again and its user box must hold the user ID (an app that replaced its form after load had swallowed it; an empty new box gets it once more, anything else stops the run, not a try); "We could not sign you in with that username and password" and "We could not verify that username or password" are read as a wrong password; "Log in again" on a timed-out page opens the form; the vault driver exits only once its answer is written (on macOS a large answer, such as the sign-in agent's page outline, was cut off: "the driver gave no answer"); a page read that fails is logged typed=no. 1.7.7 (Nov 27, /webshot from any machine): screenshots sent to the owner's Telegram (runner 0.42.0) are taken with every password, one-time-code and card box greyed out, so a picture of the live browser never shows a secret; 'whole page' pictures capture the full length of the page (up to 6,000 pixels). Nothing else changes. 1.7.6 (Nov 27, a phone bill on the PC): PDFs a site opens are read. The browser driver (runner 0.41.0) works in the task's own tab (the one no other tab opened; before, whichever tab Chrome listed first, which after a bill opened could be the bill), and a PDF that tab opened in a new tab, shows in a frame, or is itself, is read as the page's text: the bytes from the browser, the text by pdf.js on this machine in a child process with a time limit, nothing written to disk. A click that changes nothing waits up to 4 s for a document tab. A download is named in the step's result. The installer adds pdf.js next to the Playwright driver; `check` shows it. 1.7.5 (Nov 26, sandbox batches 4 to 6: 18 more test pages, 75 cases): a human check is known by what a person sees, whoever draws it. A picture grid, a slider or a game in a dialog or frame over the form after Log in is named (site_wants_human_check) and is never a try: before, the run ended still_on_sign_in_page, which counted, so three such checks locked a login; the same puzzle as a whole page is a human check page (it read as signed in after the password and as "no sign-in form" before it); an "I am human" box that holds the button is a gate in the page or in a frame of any address. The vault still never ticks, drags, holds or solves anything. "New login location detected, please check your email" is site_wants_email_approval, not a wrong password (1.7.4's wording "check your email" counted it as a try); "check your ..." counts as a wrong password only with the user ID or password named. A refusal page after the password ("We can't process your request right now") is site_had_a_problem, never signed in; "We didn't hear from you / Send another request" is another screen, never signed in; nothing is pressed on a screen that waits for the owner's phone (its "Try another way" was pressed before); page text inside shadow roots is read for these screens. Chrome profiles: Chrome's second password store (the copy of a Google account's passwords, "Login Data For Account") is counted, and removed at start when Chrome sign-in is off in the profile; a leftover Google account record is removed; `check` lists what Chrome itself still holds. 1.7.4 (Nov 26, the sandbox suite's first 99 cases on 24 test pages): the site's answer is read more carefully. "Something went wrong. Please try again." is no longer taken for a wrong password (site_had_a_problem: the owner is not told the password is wrong and no try is spent); "does not match our records", "Please check your username and password" and an old form's message line are recognised as a wrong password; a form an app draws again while the vault types gets the user ID and password once more, once, and is never counted as a try (form_changed_while_typing); a box labelled "Email, verified username or SSO code" is the user box, not a code box; an app that greys its form out and answers after 8 seconds is waited for, and a spinner page is not judged until it settles; a form inside a closed shadow root is read through Chrome's own protocol and used like any other; after the password, an approval waiting on the phone, "Is this your device?" left open or "Where should we send your code?" is never "signed in" (another screen; without the sign-in agent another_screen_after_password, not a try); "Trust this browser?" and "Is this your device?" follow the owner's remember-this-device choice (the answer that changes nothing when that one is missing); after the user ID, a session already open at the identity provider that carries the page to the account is signed in; nothing is pressed on an address not saved with the login, not even a sign-in tab; test addresses may be <name>.localhost (test harness only). 1.7.3 (Nov 25, survey of about 80 sign-in pages read live): the visibility rule. A box counts only when a person could see and click it: nothing transparent around it, not cut off by a wrapper, and a click at its place really lands on it (signin_map.cjs SEEN, one test used by the vault's page reading, its sign-in maps, the agent's outline and the Okta adapter, and asked again in view just before the first key). So a password box hidden under the Continue button (Netflix), inside a transparent wrapper (X, DoorDash) or cut off no longer turns a user-ID page into a password step, and no key goes into it; a text box set for robots (Workday) is never typed into or offered as a field; a cookie notice over the real boxes gets its reject answer, and when it has none the stop is named (sign_in_box_covered); a box that cannot be seen at the last look stops the run with nothing typed (sign_in_box_hidden, not a failed try); a tick box drawn over an invisible real one (Okta, Intuit, Atlassian) is pressed by its label; a form covered for a moment by the page's own 'signing in' layer is not read as signed in. 1.7.2 (Nov 25, Walmart and ShiftLog live tests): a human check that takes the whole page (Walmart's "Robot or human? PRESS & HOLD") is named as such (site_shows_human_check_page) before the form, after the user ID and after the password, never pressed, and never read as "signed in"; a list of ways in with a texted code preselected gets its Password choice and then its Continue, only when Password is the one selected choice; a choice labelled "code" is no longer taken for a code box; a consent screen after the password is another step (sandbox, Nov 24); every vault run is written to the worker log with where it stopped and why (never a user ID, password or code); the assistant's Chrome profiles start with Chrome's password manager, autofill and Chrome sign-in off, and the log says when a profile still holds passwords Chrome saved earlier. 1.7.1 (Nov 24, ALDI live test): the vault types as a person types — key by key, then Tab out of the box, so a form that records a value only when its box is left (Salesforce) sees it; a box must hold the focus before a key is sent; a cookie banner over the form gets its reject answer (never accept all); the tab acts as focused while the vault works in it (focus emulation); after a failed sign-in the password boxes are emptied with keys and the tab leaves the page. 1.7.0 (Nov 23): sign-in maps and the sign-in agent: the vault follows a map of a site's sign-in (presses to the form, which box is which, extra fields such as an Institution list), checked here before anything is pressed or typed; surveys read the saved sign-in page for the agent; an approved sign-in that meets an unknown screen may be continued for three checked steps. 1.6.1 (Nov 23): the vault finds the sign-in form itself (pop-ups, Sign in buttons, the sign-in tab, user ID then password, the password way over a code, the form's own button once enabled, never create-account, social sign-in or an "I am human" box); the task driver follows a link that opens a same-site new tab, and reports a link to another website (left_site, with its address) instead of failing. 1.6.0 (Nov 23): the nightly AI chat mirror — mirror_list and mirror_chat, read-only, accepted only in the chatgpt-mirror and claude-mirror profiles, which accept nothing else. 1.5.0 (Nov 23): the vault's Okta adapter (okta_flow.cjs, okta_steps.cjs): Okta sign-ins step by step (user ID, password, the method the login names, the site's own send-code button, the owner's code, keep-signed-in and optional prompts); codes get five minutes. 1.4.0 (Nov 21): site passkeys in the vault — vault-passkey add/list/remove; a passkey made for PROCURATOR on a site is kept in this Mac's Keychain only and used for one approved sign-in at a time. 1.3.2 (Nov 21, practice-quiz live test): refuses to submit a password with an empty user box when no user ID was saved; reports what the site said (wrong user ID or password / locked / human check) instead of 'still on sign in page'. 1.3.1 (Nov 21): vault-pair no longer says to restart the worker (it does not need it). 1.3.0: PROCURATOR vault — pairing, sealed logins opened and typed on this machine only, after a passkey approval checked here. 1.2.5: repairs the shared SSH connection
MAC = sys.platform == 'darwin'     # 1.2.0: macOS has no /proc; process checks, vitals and Chrome start differ there
BASE = os.path.expanduser(os.environ.get('PROCURATOR_BROWSER_HOME', '~/Procurator/browser'))
CONFIG = os.path.join(BASE, 'config.json')
INBOX = os.path.join(BASE, 'inbox')
PROFILES = os.path.join(BASE, 'profiles')
DROPLET_INBOX = '/run/procurator-web/inbox/'
NEVER = ['ally.com', 'americanexpress.com', 'bankofamerica.com', 'barclaysus.com', 'binance.us', 'bmo.com', 'capitalone.com', 'cash.app', 'chase.com', 'chime.com', 'citi.com', 'citibank.com', 'citizensbank.com', 'coinbase.com', 'discover.com', 'etrade.com', 'fidelity.com', 'firstcitizens.com', 'goldmansachs.com', 'huntington.com', 'jpmorganchase.com', 'key.com', 'kraken.com', 'marcus.com', 'morganstanley.com', 'mtb.com', 'mysynchrony.com', 'navyfederal.org', 'paypal.com', 'penfed.org', 'pnc.com', 'regions.com', 'robinhood.com', 'santanderbank.com', 'schwab.com', 'sofi.com', 'synchrony.com', 'td.com', 'tdbank.com', 'truist.com', 'usaa.com', 'usbank.com', 'vanguard.com', 'venmo.com', 'wellsfargo.com', 'zellepay.com']
PROFILE = re.compile(r'^[a-z0-9][a-z0-9.-]{0,60}$')
SID = re.compile(r'^[a-f0-9]{16}$')
DRIVER_OPS = ('init', 'snapshot', 'act', 'look', 'point', 'capture', 'screenshot', 'page_tool', 'read_url', 'mirror_list', 'mirror_chat', 'tabs', 'grid', 'save_file', 'see', 'under', 'marked')   # 1.7.11: tabs; 1.7.15: grid
MIRROR_OPS = ('mirror_list', 'mirror_chat')
MIRROR_PROFILE = re.compile(r'^(chatgpt|claude)-mirror$')   # 1.6.0: these profiles only read their own service's chats

def log(msg):
    os.makedirs(os.path.join(BASE, 'logs'), exist_ok=True)
    with open(os.path.join(BASE, 'logs', 'worker.log'), 'a') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')

def load_config():
    with open(CONFIG) as f:
        c = json.load(f)
    c.setdefault('profiles', {})
    return c

def save_config(c):
    tmp = CONFIG + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(c, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG)

OWNER_SWITCHES = ('owner_chrome', 'webgl')
def save_running(c):
    """1.9.9: how the RUNNING worker saves what it learned (a profile, a permission answer). It holds the settings it started with, and
    writing them back undid a switch set at this computer meanwhile: owner-chrome turned off came back on. For those the file wins."""
    try:
        now = load_config()
    except (OSError, ValueError):
        now = None
    if now is not None:
        for k in OWNER_SWITCHES:
            if k in now:
                c[k] = now[k]
            else:
                c.pop(k, None)
    save_config(c)

# 1.9.9 (Dec 28, iCloud Notes on the PC: "This browser's WebGL feature is not available"). Chrome inside Ubuntu on Windows finds no graphics
# card and no longer falls back to its own software WebGL. These three turn that on and leave the rest of Chrome's drawing as it is.
WEBGL_FLAGS = ('--use-gl=angle', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader')
def webgl_on(cfg=None):
    """Whether the owner turned software WebGL on AT THIS COMPUTER (`webgl on`). Read from its own config file at every Chrome start; never
    on a Mac, which has a graphics card. Anything unreadable means off."""
    try:
        return not MAC and (cfg if cfg is not None else load_config()).get('webgl') is True
    except (OSError, ValueError):
        return False

def owner_chrome(profile, cfg=None):
    """1.9.0: whether the owner turned on, AT THIS COMPUTER, Chrome's own sign-in, password manager and passkeys for this
    profile (`owner-chrome on PROFILE`). Read from this computer's own config file at every Chrome start; the droplet has no
    job that writes it. Anything unreadable means off."""
    try:
        names = (cfg if cfg is not None else load_config()).get('owner_chrome')
    except Exception:
        return False
    return isinstance(names, list) and isinstance(profile, str) and bool(PROFILE.match(profile)) and profile in names

def never_host(url, opened=()):
    """A bank or payment site of the list above. 1.9.7: not one the owner opened himself on his server (/sitepolicy chase.com browser):
    the server names those with each job (opened_sites). Its password is still never kept in this computer's vault."""
    host = (urllib.parse.urlsplit(url or '').hostname or '').lower()
    names = {str(x).lower() for x in opened or [] if isinstance(x, str)} if isinstance(opened, (list, tuple)) else set()
    return any((host == d or host.endswith('.' + d)) and d not in names for d in NEVER)

SOCKET_LIMIT = 103      # bytes in a Unix socket path on macOS (Linux allows 107)
SSH_TEMP_SUFFIX = 17    # ssh first creates the socket as "<ControlPath>.<16 random characters>" and then renames it
MUX_OFF = []            # sharing can never work on this machine (its socket cannot be created): connect per request, for good
MUX_PAUSE = [0.0]       # 1.2.5: sharing is paused until this time (the shared connection kept breaking); then tried again
MUX_REPAIRS = []        # 1.2.5: when the shared connection was last repaired (at most 3 in 10 minutes, then a pause)
MUX_IMPOSSIBLE = re.compile(r'unix_listener|too long for Unix domain socket')
MUX_BROKEN = re.compile(r'mux_client|[Cc]ontrol socket|ControlSocket|read from master|multiplex')

def control_path(cmd=(), base=None):
    """Where the shared SSH connection's socket lives.
    1.2.3 (Nov 15): 1.2.1 and 1.2.2 used "<worker folder>/.cm-%C". %C is 40 characters and ssh adds 17 more while it creates the
    socket, which came to 104 bytes in the owner's own folder: one over the macOS limit. ssh refused every connection
    ("path ... too long for Unix domain socket") and the Mac went offline after the update. The name is now a short
    fingerprint of the relay command (one per droplet and key), and the length is checked with ssh's suffix included. A home
    folder that is still too long gets a private folder under /tmp. Returns None when no safe place exists (then no
    connection is shared, as before 1.2.1)."""
    import hashlib, stat
    token = hashlib.sha256(json.dumps(list(cmd)).encode()).hexdigest()[:10]
    fits = lambda p: len(os.fsencode(p)) + SSH_TEMP_SUFFIX <= SOCKET_LIMIT - 3
    path = os.path.join(base or BASE, '.cm-' + token)
    if fits(path):
        return path
    folder = '/tmp/procurator-%d' % os.getuid()
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        st = os.lstat(folder)
    except OSError:
        return None
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        return None                                                # someone else's folder, a link, or readable by others
    path = os.path.join(folder, token)
    return path if fits(path) else None

def relay_command(cfg):
    """1.2.1 (Nov 15, Mac hotels.com test): the worker opened a new SSH connection for every request (several a minute).
    After one hung, the droplet stopped answering new connections from the Mac ("Connection timed out during banner
    exchange") while the worker kept retrying. With "ssh_mux" (default on macOS) all requests share one connection that
    stays open for 10 minutes after the last use: no new handshakes per job, and faster jobs."""
    cmd = list(cfg['relay'])
    path = control_path(cmd) if cfg.get('ssh_mux', MAC) and not MUX_OFF and time.time() >= MUX_PAUSE[0] and cmd and os.path.basename(cmd[0]) == 'ssh' and 'ControlMaster=auto' not in cmd else None
    if path:
        cmd[1:1] = ['-o', 'ControlMaster=auto', '-o', 'ControlPath=' + path, '-o', 'ControlPersist=600']
    return cmd

def mux_reset(cfg):
    """1.2.5: end what is left of the shared connection and remove its socket, so the next request opens a fresh one."""
    cmd = list(cfg['relay'])
    path = control_path(cmd) if cmd and os.path.basename(cmd[0]) == 'ssh' else None
    if not path:
        return False
    try:
        subprocess.run(cmd[:-1] + ['-o', 'ControlPath=' + path, '-O', 'exit', cmd[-1]], capture_output=True, text=True, timeout=10)
    except Exception:
        pass
    try:
        if stat.S_ISSOCK(os.lstat(path).st_mode):
            os.unlink(path)                                        # a socket nobody answers on makes ssh give up sharing silently
    except OSError:
        pass
    return True

def relay(cfg, command, data=None, timeout=60):
    """One request to the droplet.
    1.2.5 (Nov 19): the shared connection breaks whenever the network changes under it (Wi-Fi roaming, sleep, a dropped link).
    1.2.3 answered the first such break by giving up sharing until the worker restarted. On Nov 19 that happened at 09:24;
    for the rest of the day every request opened its own SSH connection (several a minute while a task ran), which is what
    1.2.1 was written to stop, and the Mac was cut off for 121 minutes in 15 outages. A broken shared connection is now
    repaired: closed, its socket removed, and the request sent again on a fresh one. Only a socket that can never be
    created (path too long) turns sharing off for good; three repairs in ten minutes pause it for ten minutes."""
    body = json.dumps(data or {})
    def once(cmd):
        p = subprocess.run(cmd + command.split(), input=body, capture_output=True, text=True, timeout=timeout)
        return p, (p.stdout.strip().splitlines() or [''])[-1]
    cmd = relay_command(cfg)
    shared = 'ControlMaster=auto' in cmd
    try:
        p, line = once(cmd)
    except subprocess.TimeoutExpired:
        if shared:
            mux_reset(cfg)                                         # a hung shared connection must not hang the next request too
        raise
    err = p.stderr or ''
    if shared and not line.startswith('{') and MUX_IMPOSSIBLE.search(err):
        # 1.2.3: a socket that cannot be created will never work here. Say so once and connect per request from now on.
        MUX_OFF.append(1)
        log('shared SSH connection not usable here (%s); connecting per request instead' % err.strip()[-160:])
        p, line = once(relay_command(cfg))
    elif shared and not line.startswith('{') and MUX_BROKEN.search(err):
        mux_reset(cfg)
        now = time.time()
        MUX_REPAIRS[:] = [t for t in MUX_REPAIRS if now - t < 600] + [now]
        if len(MUX_REPAIRS) >= 3:
            MUX_PAUSE[0] = now + 600; MUX_REPAIRS[:] = []
            log('shared SSH connection broke 3 times in 10 minutes (%s); connecting per request for 10 minutes, then sharing again' % err.strip()[-120:])
        else:
            log('shared SSH connection broke (%s); opened a fresh one' % err.strip()[-120:])
        p, line = once(relay_command(cfg))
        if not line.startswith('{') and MUX_BROKEN.search(p.stderr or ''):
            mux_reset(cfg)
            p, line = once(list(cfg['relay']))                     # this one request the plain way; sharing is tried again next time
    elif shared and 'disabling multiplexing' in err:
        mux_reset(cfg)                                             # answered, but on its own connection: a dead socket was in the way
    try:
        out = json.loads(line)
    except ValueError:
        raise RuntimeError('droplet relay did not answer (%s): %s' % (p.returncode, (p.stderr or p.stdout).strip()[-300:]))
    if not out.get('ok'):
        raise RuntimeError('droplet relay refused: %s' % out.get('error'))
    return out

def reported_version(cfg):
    """1.2.5: the worker's version plus the first 8 characters of its browser driver's fingerprint ("1.2.5+d9b028e6").
    0.38.5 shipped a driver that could not read a page; the server was fixed, the Mac kept the old file for a day, and
    nothing showed it: both reported worker 1.2.4. The deploy test now compares this with the server's own driver."""
    try:
        with open(cfg['runner'], 'rb') as f:
            return VERSION + '+' + hashlib.sha256(f.read()).hexdigest()[:8]
    except (OSError, KeyError, TypeError):
        return VERSION

def _sysctl(name):
    return subprocess.run(['sysctl', '-n', name], capture_output=True, text=True, timeout=5).stdout.strip()

def mac_vitals():
    """1.2.0: the same numbers as the Linux vitals, from sysctl and vm_stat."""
    out = {'os': ('macOS ' + platform.mac_ver()[0]).strip()}
    try:
        out['load1'] = round(os.getloadavg()[0], 2); out['cpus'] = os.cpu_count()
        u = shutil.disk_usage(os.path.expanduser('~')); out['disk_free'], out['disk_total'] = u.free, u.total
        out['mem_total'] = int(_sysctl('hw.memsize'))
        vm = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=5).stdout
        size = int(re.search(r'page size of (\d+) bytes', vm).group(1))
        pages = lambda label: int((re.search(r'^%s:\s+(\d+)' % re.escape(label), vm, re.M) or [0, 0])[1])
        out['mem_used'] = size * (pages('Pages active') + pages('Pages wired down') + pages('Pages occupied by compressor'))
        out['uptime'] = int(time.time() - int(re.search(r'sec = (\d+)', _sysctl('kern.boottime')).group(1)))
    except Exception:
        pass
    return out

def vitals():
    if MAC:
        return mac_vitals()
    out = {'os': 'WSL2 Ubuntu' if 'microsoft' in os.uname().release.lower() else 'Linux'}
    try:
        out['load1'] = round(os.getloadavg()[0], 2); out['cpus'] = os.cpu_count()
        u = shutil.disk_usage(os.path.expanduser('~')); out['disk_free'], out['disk_total'] = u.free, u.total
        info = {}
        with open('/proc/meminfo') as f:
            for line in f:
                k, _, rest = line.partition(':'); info[k] = int(rest.split()[0]) * 1024
        out['mem_total'], out['mem_used'] = info['MemTotal'], info['MemTotal'] - info.get('MemAvailable', 0)
        with open('/proc/uptime') as f:
            out['uptime'] = int(float(f.read().split()[0]))
    except Exception:
        pass
    return out

def headed():
    # 1.2.0: on the Mac the worker runs in the owner's logged-in session, so Chrome windows are always visible.
    return MAC or bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))

# ---------- processes (1.2.0: /proc on Linux, ps on macOS) ----------
UDD = re.compile(r'--user-data-dir=(.+?)(?= --|$)')

def process_table(ps_lines=None):
    """{pid: command line}. Linux reads /proc (arguments joined with spaces); macOS, which has no /proc, parses
    `ps -axww -o pid=,command=`. ps_lines is for tests."""
    if ps_lines is None and os.path.isdir('/proc/self'):
        table = {}
        for pid in os.listdir('/proc'):
            if pid.isdigit():
                try:
                    with open('/proc/%s/cmdline' % pid, 'rb') as f:
                        table[int(pid)] = f.read().rstrip(b'\0').replace(b'\0', b' ').decode('utf8', 'replace')
                except OSError:
                    pass
        return table
    if ps_lines is None:
        try:
            ps_lines = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True, text=True, timeout=10).stdout.splitlines()
        except Exception:
            ps_lines = []
    table = {}
    for line in ps_lines:
        pid, _, cmd = line.strip().partition(' ')
        if pid.isdigit():
            table[int(pid)] = cmd.strip()
    return table

def cmdline(pid):
    """One process's command line as bytes (arguments separated by spaces on macOS). OSError when it is gone."""
    if os.path.isdir('/proc/self'):
        with open('/proc/%d/cmdline' % pid, 'rb') as f:
            return f.read().replace(b'\0', b' ')
    out = subprocess.run(['ps', '-ww', '-o', 'command=', '-p', str(pid)], capture_output=True, timeout=10).stdout.strip()
    if not out:
        raise OSError('no such process')
    return out

def running(pid):
    return not _zombie(pid)

def our_chromes(profile=None):
    """1.1.1 (Nov 6): Chrome processes started on one of OUR profiles (~/Procurator/browser/profiles/<name>), found in /proc.
    Each Chrome is started in its own session, so a worker restart (the installer, a crash) leaves them running untracked;
    Chrome then refuses a second start on the same profile (it hands the new window to the old process and exits), and
    the assistant's browser "closes before it opened". Only processes whose --user-data-dir is one of our profiles count."""
    root, found = os.path.realpath(PROFILES), []
    for pid, cmd in process_table().items():
        m = UDD.search(cmd)
        if m:
            d = os.path.realpath(m.group(1))
            if os.path.dirname(d) == root and (profile is None or os.path.basename(d) == profile):
                found.append(pid)
    return found

def reap_orphans(profile=None, tracked=(), sleep=time.sleep):
    """Stop untracked Chrome processes on our profiles (all of them, or one profile): SIGTERM first so the profile is saved,
    then SIGKILL. Returns how many were stopped. Their own Chrome and anything else on the PC are never touched."""
    keep = set(tracked)
    pids = [p for p in our_chromes(profile) if p not in keep and p != os.getpid()]
    for pid in pids:
        try: os.kill(pid, signal.SIGTERM)
        except OSError: pass
    for _ in range(20):
        if not any(running(p) for p in pids):
            break
        sleep(0.25)
    for pid in pids:
        for target in ((lambda: os.killpg(os.getpgid(pid), signal.SIGKILL)), (lambda: os.kill(pid, signal.SIGKILL))):
            try: target()
            except OSError: pass
    if pids:
        log('stopped %d leftover Chrome process(es)%s' % (len(pids), ' on profile ' + profile if profile else ''))
    return len(pids)

def _zombie(pid):
    """True when the process is gone or a zombie."""
    if os.path.isdir('/proc/self'):
        try:
            with open('/proc/%d/stat' % pid) as f:
                return f.read().rsplit(')', 1)[1].split()[0] == 'Z'
        except (OSError, IndexError):
            return True
    try:
        state = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return False
    return not state or state.startswith('Z')

class PidProc:
    """1.2.0 (macOS): a Chrome started with `open -g` is not this worker's child. This gives it the parts of Popen the
    worker uses (pid, poll, send_signal, wait, kill)."""
    def __init__(self, pid):
        self.pid, self.returncode = pid, None
    def poll(self):
        if self.returncode is None and _zombie(self.pid):
            self.returncode = 0
        return self.returncode
    def send_signal(self, sig):
        os.kill(self.pid, sig)
    def kill(self):
        try: self.send_signal(signal.SIGKILL)
        except OSError: pass
    def wait(self, timeout=None):
        end = time.time() + (timeout if timeout is not None else 10 ** 9)
        while self.poll() is None:
            if time.time() > end:
                raise subprocess.TimeoutExpired('chrome', timeout)
            time.sleep(0.2)
        return self.returncode

# 1.2.0 (Mac spike, Nov 15): Chrome on macOS lost a fresh sign-in when stopped with SIGTERM (Q6). Ask Chrome itself to quit
# through its debugging port first; it then writes cookies and the session before exiting.
CDP_QUIT_JS = ("require(process.argv[1]).chromium.connectOverCDP(process.argv[2]).then(async b=>{const s=await b.newBrowserCDPSession();"
               "await s.send('Browser.close').catch(()=>{});}).catch(()=>{})")

def cdp_quit(cfg, port, timeout=15):
    try:
        subprocess.run([cfg['node'], '-e', CDP_QUIT_JS, cfg['playwright'], 'http://127.0.0.1:%d' % port], capture_output=True, timeout=timeout)
        return True
    except Exception as e:
        log('Chrome quit request failed: %s' % e)
        return False

# 1.2.0 (Mac spike Q4): `open -g` still let Chrome come to the front. The worker notes which app was in front before a task's
# Chrome starts and puts it back afterwards. lsappinfo needs no permission; activating by process id goes through System
# Events (macOS asks once to let the worker control it). Never by app name: that could pick the owner's everyday Chrome.
def front_pid():
    if not MAC:
        return None
    try:
        asn = subprocess.run(['lsappinfo', 'front'], capture_output=True, text=True, timeout=5).stdout.strip()
        out = subprocess.run(['lsappinfo', 'info', '-only', 'pid', asn], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'pid"?\s*=\s*(\d+)', out)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    try:
        out = subprocess.run(['osascript', '-e', 'tell application "System Events" to get unix id of first application process whose frontmost is true'],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return int(out) if out.isdigit() else None
    except Exception:
        return None

def put_front(pid):
    if not MAC or not pid or front_pid() == pid:
        return False
    try:
        subprocess.run(['osascript', '-e', 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % int(pid)],
                       capture_output=True, timeout=5)
        return True
    except Exception as e:
        log('could not put the front app back: %s' % e)
        return False

def app_bundle(chrome):
    """'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' -> '/Applications/Google Chrome.app'."""
    i = chrome.find('.app/')
    return chrome[:i + 4] if i > 0 else None

def keep_session(user_data_dir, owner=False):
    """Chrome keeps session cookies (sign-ins without "remember me") across restarts only with "continue where you left off".
    Also mark the last exit clean, so Chrome does not offer to restore after a crash."""
    path = os.path.join(user_data_dir, 'Default', 'Preferences')
    try:
        with open(path) as f:
            prefs = json.load(f)
    except (OSError, ValueError):
        prefs = {}
    if not isinstance(prefs, dict):
        prefs = {}
    session, profile = prefs.setdefault('session', {}), prefs.setdefault('profile', {})
    pm = prefs.setdefault('password_manager', {})
    autofill, signin = prefs.setdefault('autofill', {}), prefs.setdefault('signin', {})
    if not all(isinstance(x, dict) for x in (session, profile, pm, autofill, signin)):
        return
    # 1.7.2 (Nov 25, ShiftLog live test: Chrome offered to save, and saved, the password the vault had typed). In the
    # assistant's profiles a secret lives in the vault only: Chrome does not offer to save or fill passwords, does not sign in
    # by itself, does not fill addresses or cards, and Chrome itself cannot be signed in to (so sync never brings the owner's
    # saved Google passwords and passkeys into a profile the assistant works in). Signing in to Google's web pages still works.
    want = [(prefs, 'credentials_enable_service', False), (prefs, 'credentials_enable_autosignin', False), (profile, 'password_manager_enabled', False),
            (autofill, 'profile_enabled', False), (autofill, 'credit_card_enabled', False)]
    if owner:
        # 1.9.0 (Dec 15; the owner's decision, for the profiles he names at this computer with `owner-chrome on`): in such a
        # profile Chrome may be signed in to his Google account, and Chrome's own password manager and passkeys (Google
        # Password Manager) work on the pages the assistant opens. What 1.7.2 switched off is switched back on; Chrome's
        # sign-in is allowed again; nothing of the account is removed. Addresses and cards stay off: he asked for sign-ins.
        # In this profile a saved password is filled by Chrome with no approval on the phone, and a passkey still asks for
        # this computer's own unlock in a Chrome or system dialog, which only a person at the computer can answer.
        want = [(prefs, 'credentials_enable_service', True), (profile, 'password_manager_enabled', True),
                (autofill, 'profile_enabled', False), (autofill, 'credit_card_enabled', False),
                (signin, 'allowed', True), (signin, 'allowed_on_next_startup', True)]
    # Chrome sign-in is turned off only in a profile that is NOT signed in to Chrome now. Turning it off under a signed-in,
    # syncing profile makes Chrome remove that account at its next start, and what Chrome then does with the profile's data is
    # the owner's decision, not this worker's: he signs out of Chrome himself first (the caller writes that to the log).
    services = (prefs.get('google') or {}).get('services') if isinstance(prefs.get('google'), dict) else None
    services = services if isinstance(services, dict) else {}
    chrome_signed_in = bool(services.get('account_id')) or services.get('consented_to_sync') is True
    if not chrome_signed_in and not owner:
        want += [(signin, 'allowed', False), (signin, 'allowed_on_next_startup', False)]
    private = all(d.get(k) is v for d, k, v in want)
    note = 'owner_chrome' if owner else 'chrome_signed_in' if chrome_signed_in else None
    # 1.7.5 (Nov 26, the Mac's profile): a Google account that was signed in to Chrome here before 1.7.2 left its record
    # (account_info) behind although Chrome sign-in is off. With no Chrome sign-in the record names nobody who is signed in: removed.
    stale = (not chrome_signed_in) and not owner and bool(prefs.get('account_info'))
    if stale:
        prefs.pop('account_info', None)
        private = False
    # 1.2.0 (Mac spike, Nov 15): Chrome offers "Protect passwords with your screen lock". Accepted, it asks for Touch ID before
    # every saved-password fill, so the agent could never sign in unattended. Keep it off in the agent's profiles.
    bio_off = not MAC or pm.get('biometric_authentication_filling') is False
    if session.get('restore_on_startup') == 1 and profile.get('exit_type') == 'Normal' and profile.get('exited_cleanly') is True and bio_off and private:
        return note
    for d, k, v in want:
        d[k] = v
    session['restore_on_startup'] = 1
    profile['exit_type'], profile['exited_cleanly'] = 'Normal', True
    if MAC:
        pm['biometric_authentication_filling'] = False
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + '.procurator-tmp'
    with open(tmp, 'w') as f:
        json.dump(prefs, f)
    os.replace(tmp, path)
    return note

ACCOUNT_STORE = 'Login Data For Account'

def saved_logins(user_data_dir, store='Login Data'):
    """1.7.2: how many passwords Chrome itself has saved in this profile (its 'Login Data' file, opened read-only; only the
    count is read, never a row). None when the file is missing or cannot be read. The vault is the only place for a secret, so
    any number above zero is reported in the log for the owner to delete (chrome://password-manager/passwords).
    1.7.5 (Nov 26, the Mac's profile: 90 entries nobody had counted): Chrome keeps a SECOND store, ACCOUNT_STORE, with its copy of
    the passwords saved in a Google account that is or was signed in to Chrome in this profile. store=ACCOUNT_STORE counts that one."""
    path = os.path.join(user_data_dir, 'Default', store)
    if not os.path.isfile(path):
        return None
    try:
        import sqlite3
        db = sqlite3.connect('file:%s?mode=ro&immutable=1' % urllib.parse.quote(path), uri=True, timeout=1)
        try:
            return int(db.execute('SELECT COUNT(*) FROM logins WHERE blacklisted_by_user=0').fetchone()[0])
        finally:
            db.close()
    except Exception:
        return None

def clear_account_store(user_data_dir):
    """1.7.5: removes Chrome's copy of a Google account's saved passwords (ACCOUNT_STORE and its journal files) from a profile.
    Called only while that profile's Chrome is not running and only when Chrome sign-in is off there, so nothing uses the copy;
    the passwords themselves stay in the Google account. Never touches 'Login Data' (passwords saved in this profile only) or the
    cookies. True when no such file is left."""
    base = os.path.join(user_data_dir, 'Default', ACCOUNT_STORE)
    for f in (base, base + '-journal', base + '-wal'):
        try:
            os.remove(f)
        except FileNotFoundError:
            pass
        except OSError:
            return False
    return not os.path.exists(base)

def tidy_tabs(port, url, settle=1.5, sleep=time.sleep, fetch=None):
    """Restoring the last session reopens old tabs. Keep one page (the requested address when Chrome opened it, else the
    first) so the driver and the sign-in window always act on the right tab; the cookies stay."""
    def get(path):
        if fetch:
            return fetch(path)
        with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=3) as r:
            return r.read()
    try:
        sleep(settle)
        pages = [t for t in json.loads(get('/json/list')) if t.get('type') == 'page']
    except Exception:
        return 0
    if len(pages) < 2:
        return 0
    want = None if url in (None, '', 'about:blank') else urllib.parse.urlsplit(url).hostname
    keep = next((t for t in pages if want and urllib.parse.urlsplit(t.get('url') or '').hostname == want), pages[0])
    closed = 0
    for t in pages:
        if t is not keep and re.fullmatch(r'[A-Za-z0-9-]{1,64}', str(t.get('id') or '')):
            try:
                get('/json/close/' + t['id']); closed += 1
            except Exception:
                pass
    return closed

class Chrome:
    """One Chrome process per open browser session (and one for a sign-in window), each on its own profile and port."""
    def __init__(self, cfg):
        self.cfg, self.procs = cfg, {}

    def free_port(self):
        for port in range(9301, 9399):
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1', port)) != 0:
                    return port
        raise RuntimeError('no free local port')

    def launch(self, key, profile, url='about:blank', visible=False):
        if not PROFILE.match(profile):
            raise RuntimeError('bad profile name')
        for k, p in list(self.procs.items()):
            if p['profile'] == profile:
                self.stop(k)                     # Chrome allows one process per profile
        reap_orphans(profile, [p['proc'].pid for p in self.procs.values()])   # 1.1.1: and none left from an earlier worker
        os.makedirs(PROFILES, mode=0o700, exist_ok=True)
        udd = os.path.join(PROFILES, profile)
        owner = owner_chrome(profile)
        note = keep_session(udd, owner=owner)
        if owner:
            log('profile %s: the owner\'s Chrome mode is ON (owner-chrome). Chrome\'s own password manager and passkeys work in this '
                'profile; Chrome fills a saved password without an approval on the phone' % profile)
        if note == 'chrome_signed_in':
            log('profile %s: Chrome itself is signed in to a Google account (sync can bring saved passwords into this profile). In that browser open '
                'chrome://settings/syncSetup, turn sync off and sign out of Chrome; a Google session on web pages may stay. The worker turns '
                'Chrome sign-in off at the next start after that' % profile)
        n = 0 if owner else saved_logins(udd)
        if n:
            log('profile %s: Chrome holds %d saved password(s) from before 1.7.2. Chrome no longer offers to save or fill them; '
                'delete them in that browser at chrome://password-manager/passwords. If that page lists none, Chrome can no longer '
                'read them: with this browser closed, delete the file "Login Data" in %s' % (profile, n, os.path.join(udd, 'Default')))
        # 1.7.5: the second store. With Chrome sign-in off in this profile nothing uses it, and this profile's Chrome is not
        # running at this point: the copy is removed. Under a Chrome that is still signed in it is the owner's to remove.
        m = 0 if owner else saved_logins(udd, ACCOUNT_STORE)       # 1.9.0: in the owner's Chrome mode the copy is his, and stays
        if m and note != 'chrome_signed_in':
            log('profile %s: %s Chrome\'s copy of %d password(s) from a Google account that was signed in to Chrome here earlier (file "%s"). '
                'Chrome sign-in is off in this profile; the passwords themselves stay in that Google account'
                % (profile, 'removed' if clear_account_store(udd) else 'COULD NOT remove', m, ACCOUNT_STORE))
        elif m:
            log('profile %s: Chrome also holds its copy of %d password(s) of the Google account signed in to Chrome here. '
                'It goes when you sign out of Chrome in that browser (see the line above)' % (profile, m))
        port = self.free_port()
        args = [self.cfg['chrome'], '--user-data-dir=' + os.path.join(PROFILES, profile), '--remote-debugging-port=%d' % port,
                '--remote-debugging-address=127.0.0.1', '--no-first-run', '--no-default-browser-check', '--window-size=1280,800',
                '--disable-features=Translate',
                # 1.2.1 (web 0.36.0 scrolling): a task's Chrome sits behind the owner's windows. Without these Chrome stops
                # drawing a covered window, and results that load as the page scrolls never arrive.
                '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling']
        if not MAC:
            # 1.2.0: Linux only. On the Mac, Chrome keeps saved passwords and cookies encrypted with its Keychain key.
            args.append('--password-store=basic')
        if webgl_on():
            args += [f for f in WEBGL_FLAGS if f not in args]
        if not (visible or self.cfg.get('headed', True)) or not headed():
            args.append('--headless=new')
        proc = None
        before = front_pid() if MAC and not visible else None
        if MAC and self.cfg.get('mac_launch', 'open') == 'open' and not visible:
            proc = self.open_background(args, url, profile)
        if proc is None:
            proc = subprocess.Popen(args + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:%d/json/version' % port, timeout=1) as r:
                    json.load(r); break
            except Exception:
                if proc.poll() is not None:
                    raise RuntimeError('Chrome exited at start (code %s)%s' % (proc.returncode, ' — another Chrome still had this profile open' if proc.returncode == 0 else ''))
                time.sleep(0.25)
        else:
            proc.kill(); raise RuntimeError('Chrome did not open its local debugging port')
        self.procs[key] = {'proc': proc, 'port': port, 'profile': profile, 'started': time.time()}
        tidy_tabs(port, url)
        if before:
            put_front(before)          # a task's Chrome stays behind the owner's work; a sign-in window (visible) stays in front
        return port

    def open_background(self, args, url, profile):
        """1.2.0 (macOS): start Chrome with `open -g -n` so the window opens behind the owner's work instead of taking the
        focus. Returns a PidProc for Chrome's main process, or None (after cleaning up) when that did not work; the caller
        then starts the binary directly. Set "mac_launch": "binary" in config.json to skip this (spike Q4)."""
        app = app_bundle(self.cfg['chrome'])
        if not app:
            return None
        try:
            subprocess.run(['open', '-g', '-n', '-a', app, '--args'] + args[1:] + [url], capture_output=True, timeout=20)
        except Exception as e:
            log('open -g failed: %s' % e); return None
        for _ in range(40):
            table = process_table()
            main = [p for p in our_chromes(profile) if '--type=' not in table.get(p, '')]
            if main:
                return PidProc(main[0])
            time.sleep(0.25)
        log('open -g did not start Chrome on profile %s; starting the binary instead' % profile)
        reap_orphans(profile)
        return None

    def stop(self, key):
        p = self.procs.pop(key, None)
        if p and p['proc'].poll() is None and MAC:
            cdp_quit(self.cfg, p['port'])
            try:
                p['proc'].wait(timeout=15)
            except Exception:
                log('Chrome did not quit when asked; stopping it')
        if p and p['proc'].poll() is None:
            # 1.1.0: SIGTERM to the main Chrome process only, so it shuts down in order and writes its cookies and session
            # to the profile; signalling the whole group at once could kill the network process before it saved them.
            try:
                p['proc'].send_signal(signal.SIGTERM); p['proc'].wait(timeout=10)
            except Exception:
                pass
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(p['proc'].pid, sig)
                except Exception: break
                time.sleep(0.5)
            if MAC:
                # 1.2.0: a Chrome started with `open -g` is not in its own process group; stop what is left on its profile.
                reap_orphans(p['profile'])

    def alive(self):
        for k, p in list(self.procs.items()):
            if p['proc'].poll() is not None:
                self.procs.pop(k, None)
        return [k for k in self.procs if SID.match(k)]

    def version(self):
        try:
            return subprocess.run([self.cfg['chrome'], '--version'], capture_output=True, text=True, timeout=10).stdout.strip()[:80]
        except Exception:
            return 'not found'

# ---------------------------------------------------------------- 1.7.26: the page watch (web 0.56.1, fix list F25)
# Dec 2, 2026, ALDI on the Mac: seconds into a task the page's process went from 12% of a processor to between 104% and 471%
# and to 14 GB of memory in eight minutes, went on after the task was cancelled, and answered nothing: every read, step and
# picture ended as "no answer came back in time", for an hour, until a new browser was opened. Whose code looped is not
# known. The machine is kept safe whoever's it is. Every 10 s each of OUR browsers is looked at:
#   - a page process at or above 150% of a processor for a minute,
#   - a page process at or above 2 GB of memory (two looks in a row),
#   - a page that has answered nothing for a minute while a page process of that browser was working flat out,
# and that process is stopped (it is checked once more to be a page process of one of our profiles; nothing else on the
# machine is ever touched) and the page is loaded again in the same tab: same address, same profile, so still signed in. The
# worker log says what was done, and the server tells the owner in plain words. Before a job the pages are asked a question
# too: a browser with a page that answers nothing gets the answer "the page is busy" within seconds, not after a minute.
WATCH_EVERY_S = 10
WATCH_CPU_PCT = 150          # of one processor, as Activity Monitor and Chrome's own task manager show it
WATCH_CPU_S = 60
WATCH_MEM_MB = 2048
WATCH_HUNG_S = 60
# 1.8.2 (Dec 12, ALDI on the Mac, twice in two minutes: under the 2 GB line at one look, 7.4 GB when the second look in a row
# stopped it; about 5 GB in the 15 to 30 s between two looks). Memory that explodes is acted on at the first look that shows it,
# and a page that is getting hot is looked at every 3 s, not every 10.
WATCH_HOT_EVERY_S = 3
WATCH_MEM_JUMP_MB = 1024     # at or above 1.5 times the memory line AND this much more than at the look before: stopped at once
WATCH_BLAME_S = 6.0          # how long the watch may ask Chrome what the page is running before it stops it
WATCH_HUNG_CPU_PCT = 80      # a page that answers nothing AND works flat out is hung; one that waits (a dialog) is left alone
ASK_S = 2.5                  # how long a page has to answer "1"

class LocalSocket:
    """A small WebSocket client for Chrome's debugging port on this machine (RFC 6455, text frames). Python's standard
    library has none, and the worker installs nothing. It connects to 127.0.0.1 only."""
    def __init__(self, url, timeout=3.0):
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'ws' or u.hostname not in ('127.0.0.1', 'localhost') or not u.port:
            raise ValueError('local debugging port only')
        self.s = socket.create_connection(('127.0.0.1', u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n'
                        % (u.path or '/', u.port, key)).encode())
        head = b''
        while b'\r\n\r\n' not in head:
            more = self.s.recv(4096)
            if not more or len(head) > 65536:
                raise OSError('no WebSocket answer')
            head += more
        if b' 101 ' not in head.split(b'\r\n', 1)[0] + b' ':
            raise OSError('not a WebSocket')
        self.buf, self.n = head.split(b'\r\n\r\n', 1)[1], 0

    def _frame(self, opcode, data):
        mask, n = os.urandom(4), len(data)
        size = bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, 'big') if n < 65536 else bytes([0x80 | 127]) + n.to_bytes(8, 'big')
        self.s.sendall(bytes([0x80 | opcode]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _need(self, n, deadline):
        while len(self.buf) < n:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError()
            self.s.settimeout(left)
            try:
                more = self.s.recv(65536)
            except socket.timeout:
                raise TimeoutError()
            if not more:
                raise OSError('closed')
            self.buf += more
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _message(self, deadline):
        whole = b''
        while True:
            b0, b1 = self._need(2, deadline)
            n = b1 & 0x7f
            if n == 126:
                n = int.from_bytes(self._need(2, deadline), 'big')
            elif n == 127:
                n = int.from_bytes(self._need(8, deadline), 'big')
            if n > 32 * 1024 * 1024:
                raise OSError('message too large')
            mask = self._need(4, deadline) if b1 & 0x80 else None
            data = self._need(n, deadline)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            op = b0 & 0x0f
            if op == 0x8:
                raise OSError('closed by Chrome')
            if op == 0x9:
                self._frame(0xA, data)
            elif op in (0x0, 0x1, 0x2):
                whole += data
                if b0 & 0x80:
                    return whole.decode('utf8', 'replace')

    def call(self, method, params=None, timeout=ASK_S):
        """The result of one command ({} for none), {'error': ...} when Chrome refuses it, None when no answer came in time."""
        self.n += 1
        mine, deadline = self.n, time.monotonic() + timeout
        try:
            self._frame(0x1, json.dumps({'id': mine, 'method': method, 'params': params or {}}).encode())
            while True:
                m = json.loads(self._message(deadline))
                if m.get('id') == mine:
                    return m.get('result') if 'result' in m else {'error': m.get('error')}
                self._keep(m)
        except (TimeoutError, OSError, ValueError):
            return None

    def _keep(self, m):
        # 1.8.2: only the one event the blame capture waits for is kept (a page announces thousands of scripts when asked)
        if m.get('method') == 'Debugger.paused' and len(getattr(self, 'events', [])) < 8:
            self.events = getattr(self, 'events', []) + [m.get('params') or {}]
        elif m.get('method') == 'Debugger.scriptParsed':          # which file a script is: a halted frame names its script by id
            p = m.get('params') or {}
            scripts = self.__dict__.setdefault('scripts', {})
            if isinstance(p.get('scriptId'), str) and isinstance(p.get('url'), str) and p['url'] and len(scripts) < 5000:
                scripts[p['scriptId']] = p['url'][:300]

    def event(self, timeout):
        """The next Debugger.paused event's parameters, or None when none came in time."""
        deadline = time.monotonic() + timeout
        try:
            while not getattr(self, 'events', []):
                self._keep(json.loads(self._message(deadline)))
            return self.events.pop(0)
        except (TimeoutError, OSError, ValueError):
            return None

    def close(self):
        for step in (lambda: self._frame(0x8, b''), self.s.close):
            try:
                step()
            except Exception:
                pass

def cpu_seconds(text):
    """The processor time `ps` prints, in seconds: 0:01.23, 12:34.56, 1:02:03, 2-03:04:05. None when it is not one."""
    m = re.fullmatch(r'(?:(\d+)-)?((?:\d+:){1,2})(\d+(?:\.\d+)?)', str(text or '').strip())
    if not m:
        return None
    parts = [int(x) for x in m.group(2).rstrip(':').split(':')]
    hours, minutes = (parts[0], parts[1]) if len(parts) == 2 else (0, parts[0])
    return int(m.group(1) or 0) * 86400 + hours * 3600 + minutes * 60 + float(m.group(3))

def size_mb(text):
    """A size as `top` prints it on macOS (812M, 14G, 96K+, 1024B-), in MB. None when it is not one."""
    m = re.fullmatch(r'(\d+(?:\.\d+)?)([BKMGT])[+-]?', str(text or '').strip())
    return float(m.group(1)) * {'B': 1 / 1048576, 'K': 1 / 1024, 'M': 1, 'G': 1024, 'T': 1048576}[m.group(2)] if m else None

def page_processes(ps_lines=None, proc='/proc'):
    """Chrome's page (renderer) processes on OUR profiles: {pid: {'cpu_s', 'rss_mb', 'profile'}}. Linux reads /proc; macOS
    parses `ps -axww -o pid=,time=,rss=,command=`. ps_lines and proc are for tests."""
    root, found = os.path.realpath(PROFILES), {}
    def ours(cmd):
        m = UDD.search(cmd)
        if '--type=renderer' not in cmd or not m:
            return None
        d = os.path.realpath(m.group(1))
        return os.path.basename(d) if os.path.dirname(d) == root else None
    if ps_lines is None and os.path.isdir(os.path.join(proc, 'self')):
        tick, page = os.sysconf('SC_CLK_TCK'), os.sysconf('SC_PAGE_SIZE')
        for pid in os.listdir(proc):
            if not pid.isdigit():
                continue
            try:
                with open('%s/%s/cmdline' % (proc, pid), 'rb') as f:
                    profile = ours(f.read().rstrip(b'\0').replace(b'\0', b' ').decode('utf8', 'replace'))
                if not profile:
                    continue
                with open('%s/%s/stat' % (proc, pid)) as f:
                    st = f.read().rsplit(')', 1)[1].split()
                with open('%s/%s/statm' % (proc, pid)) as f:
                    rss = int(f.read().split()[1]) * page / 1048576
                found[int(pid)] = {'cpu_s': (int(st[11]) + int(st[12])) / tick, 'rss_mb': rss, 'profile': profile}
            except (OSError, ValueError, IndexError):
                pass
        return found
    if ps_lines is None:
        try:
            ps_lines = subprocess.run(['ps', '-axww', '-o', 'pid=,time=,rss=,command='], capture_output=True, text=True, timeout=10).stdout.splitlines()
        except Exception:
            ps_lines = []
    for line in ps_lines:
        parts = line.strip().split(None, 3)
        if len(parts) == 4 and parts[0].isdigit() and parts[2].isdigit():
            profile, cpu = ours(parts[3]), cpu_seconds(parts[1])
            if profile and cpu is not None:
                found[int(parts[0])] = {'cpu_s': cpu, 'rss_mb': int(parts[2]) / 1024, 'profile': profile}
    return found

def mac_memory(pids, run=None):
    """macOS: what Activity Monitor calls Memory for these processes, in MB: {pid: mb}. `ps` shows only the part held in RAM
    right now; memory the system has compressed is not in it (the Dec 2 process showed 14 GB here). {} when top cannot say."""
    if not pids:
        return {}
    try:
        args = ['top', '-l', '1', '-stats', 'pid,mem']
        for pid in pids[:20]:
            args += ['-pid', str(pid)]
        text = (run or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=10).stdout))(args)
    except Exception:
        return {}
    out = {}
    for line in str(text or '').splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and size_mb(parts[1]) is not None:
            out[int(parts[0])] = size_mb(parts[1])
    return out

def chrome_pages(port, fetch=None):
    """The tabs of the Chrome on this local port and the frames in them that run in a process of their own:
    [{'id', 'url', 'ws', 'type': 'page' | 'iframe', 'parent'}]. [] when Chrome does not answer."""
    try:
        if fetch:
            raw = fetch('/json/list')
        else:
            with urllib.request.urlopen('http://127.0.0.1:%d/json/list' % port, timeout=3) as r:
                raw = r.read()
        return [{'id': str(t.get('id') or ''), 'url': str(t.get('url') or ''), 'ws': str(t.get('webSocketDebuggerUrl') or ''), 'type': t['type'], 'parent': str(t.get('parentId') or '')}
                for t in json.loads(raw) if isinstance(t, dict) and t.get('type') in ('page', 'iframe') and t.get('webSocketDebuggerUrl')][:16]
    except Exception:
        return []

def tab_of(t, pages):
    """The tab a page or frame belongs to (a frame's parent, and its parent's), or None."""
    by, seen = {x['id']: x for x in pages}, set()
    while t and t.get('type') != 'page' and t['id'] not in seen:
        seen.add(t['id']); t = by.get(t.get('parent'))
    return t if t and t.get('type') == 'page' else None

def page_answers(ws_url, timeout=ASK_S):
    """Does this page answer the smallest question there is (the value of 1) in time? A refusal is an answer. Nothing is left
    in the page. A page that cannot be reached at all counts as answering: this only ever reports a page that is there and silent."""
    try:
        w = LocalSocket(ws_url, timeout=timeout)
    except Exception:
        return True
    try:
        return w.call('Runtime.evaluate', {'expression': '1', 'returnByValue': True}, timeout) is not None
    finally:
        w.close()

def host_of(url):
    try:
        return (urllib.parse.urlsplit(url).hostname or '')[:80]
    except ValueError:
        return ''

class PageWatch:
    def __init__(self, chrome, cfg=None, now=time.time, processes=page_processes, memory=mac_memory, pages=chrome_pages, answers=page_answers,
                 kill=os.kill, sleep=time.sleep, reload=None, say=None, held=None, blame=None):
        w = (cfg or {}).get('watch') if isinstance((cfg or {}).get('watch'), dict) else {}
        num = lambda k, d, lo, hi: min(hi, max(lo, w[k])) if type(w.get(k)) in (int, float) else d
        self.off = bool(w.get('off'))
        self.cpu_pct, self.cpu_s = num('cpu_pct', WATCH_CPU_PCT, 100, 1600), num('cpu_seconds', WATCH_CPU_S, 30, 600)
        self.mem_mb, self.hung_s = num('mem_mb', WATCH_MEM_MB, 1024, 65536), num('hung_seconds', WATCH_HUNG_S, 30, 600)
        self.chrome, self.now, self.processes, self.memory, self.pages, self.answers = chrome, now, processes, memory, pages, answers
        self.kill, self.sleep, self.reload, self.say = kill, sleep, reload or self._reload, say or log
        self.held = held or (lambda key: False)      # a private sign-in is in progress in that browser: never frozen
        self.last = {}       # pid -> (when, processor seconds)
        self.hot = {}        # pid -> since when it has been at or above the processor line without a break
        self.busy = {}       # pid -> since when at or above the "flat out" line
        self.big = {}        # pid -> looks in a row at or above the memory line
        self.mem_before = {} # pid -> memory (MB) at the look before this one (1.8.2: memory that explodes between two looks)
        self.hurry = False   # 1.8.2: a page process is getting hot: the next look comes after WATCH_HOT_EVERY_S
        self.noted = set()   # pids whose first hot look was written to the log
        # 1.8.2: before a page is stopped, Chrome is asked what it is running (off with "watch": {"blame": false})
        self.blame = (blame or self._blame) if w.get('blame', True) is not False else None
        self.armed = {}      # (session, tab id) -> an open debugging connection to a page that is getting hot (see arm)
        self.cool = {}       # session -> calm looks in a row since it was armed
        self.blame_key = None
        self.silent = {}     # (session, tab id) -> since when the page has answered nothing
        # Off unless the owner sets "watch": {"freeze_idle_seconds": N} in config.json (N >= 60). A browser no job has used for
        # that long has its tabs frozen (their scripts stop; the page stays as it is); the next job wakes them first. It is OFF
        # by default because a frozen page does not react to the owner's own clicks in that window either (an "I am human"
        # box, finishing a sign-in by hand) until a job or /webshot wakes it.
        self.freeze_s = num('freeze_idle_seconds', 0, 60, 86400) if 'freeze_idle_seconds' in w else 0
        self.used, self.frozen = {}, set()   # session -> when a job last used it; sessions whose tabs are frozen
        self.incidents = []  # what was done, newest last; sent with the worker's hello
        self.changed = False

    # ---- asked before a job
    def busy_ms(self, port, tries=3, pause=0.4):
        """0 when every page of this browser answers; else how long (ms) they were asked without one. A page gets three tries."""
        began = time.monotonic()
        for i in range(tries):
            pages = self.pages(port)
            if all(self.answers(t['ws']) for t in pages):
                return 0
            if i < tries - 1:
                self.sleep(pause)
        return max(1, int((time.monotonic() - began) * 1000))

    def touch(self, key, port=None):
        """A job is about to use this browser: note the time, and wake its tabs if they were frozen."""
        self.used[key] = self.now()
        if key in self.frozen:
            self.frozen.discard(key)
            self._lifecycle(port, 'active')

    def _lifecycle(self, port, state):
        n = 0
        for t in self.pages(port) if port else []:
            if t['type'] != 'page':
                continue
            try:
                w = LocalSocket(t['ws'], timeout=2)
            except Exception:
                continue
            try:
                n += w.call('Page.setWebLifecycleState', {'state': state}, 2) == {}
            finally:
                w.close()
        return n

    def silent_for(self, key):
        """How long (s) the watch has seen a page of this browser answer nothing, without a break. 0 when all of them answer."""
        since = [t for (k, _), t in list(self.silent.items()) if k == key]
        return max(0.0, self.now() - min(since)) if since else 0.0

    def recent(self):
        cut = self.now() - 3600
        self.incidents = [i for i in self.incidents if i['at'] >= cut][-10:]
        return list(self.incidents)

    # ---- every WATCH_EVERY_S
    def tick(self):
        if self.off:
            return []
        now, table, done = self.now(), self.processes(), []
        rate, since_look = {}, {}
        for pid, p in table.items():
            before = self.last.get(pid)
            if before and now > before[0]:
                rate[pid] = max(0.0, (p['cpu_s'] - before[1]) / (now - before[0]) * 100)
                since_look[pid] = before[0]           # what was measured is the time since the look before this one
            self.last[pid] = (now, p['cpu_s'])
        for d in (self.last, self.hot, self.busy, self.big, self.mem_before):
            for pid in [x for x in d if x not in table]:
                d.pop(pid, None)
        self.noted &= set(table)
        for pid, pct in rate.items():
            for line, since in ((self.cpu_pct, self.hot), (WATCH_HUNG_CPU_PCT, self.busy)):
                if pct >= line:
                    since.setdefault(pid, since_look[pid])
                else:
                    since.pop(pid, None)
        mem = {pid: p['rss_mb'] for pid, p in table.items()}
        if MAC:
            ask = [pid for pid in table if mem[pid] >= 300 or rate.get(pid, 0) >= 50]
            for pid, mb in self.memory(ask).items():
                mem[pid] = max(mem.get(pid, 0), mb)
        for pid in table:
            self.big[pid] = self.big.get(pid, 0) + 1 if mem[pid] >= self.mem_mb else 0
        # 1.8.2: exploding memory is not given a second look: at twice the line, or at one and a half times the line having grown
        # by a gigabyte since the look before. (A page that only touches the line once is still given its second look.)
        burst = {pid for pid in table if mem[pid] >= 2 * self.mem_mb or
                 (mem[pid] >= 1.5 * self.mem_mb and pid in self.mem_before and mem[pid] - self.mem_before[pid] >= WATCH_MEM_JUMP_MB)}
        self.mem_before = dict(mem)
        warm = [pid for pid in table if mem[pid] >= self.mem_mb / 2 or rate.get(pid, 0) >= min(self.cpu_pct, WATCH_HUNG_CPU_PCT)]
        self.hurry = bool(warm)
        open_keys = set()
        for key, c in list(self.chrome.procs.items()):
            if not SID.match(str(key)) or c['proc'].poll() is not None:
                continue                              # the owner's own sign-in window is never watched
            mine = [pid for pid, p in table.items() if p['profile'] == c['profile']]
            pages = self.pages(c['port'])
            for pid in [p for p in mine if p in warm and p not in self.noted]:
                self.noted.add(pid)       # once per page process: when it started to climb, for the timeline in this log
                self.say('watch: browser %s: page process %d is at %d MB and %d%% of a processor; looking every %d s' % (
                    str(key)[:8], pid, int(mem.get(pid, 0)), int(rate.get(pid, 0)), WATCH_HOT_EVERY_S))
            if any(p in warm for p in mine):
                self.cool.pop(key, None)
                if self.blame and not self.held(key):
                    for t in [x for x in pages if x['type'] == 'page' and (key, x['id']) not in self.armed][:2]:
                        self.arm(key, t)
            elif any(k[0] == key for k in self.armed):
                self.cool[key] = self.cool.get(key, 0) + 1
                if self.cool[key] >= 3:              # calm at three looks in a row: its debugger is turned off again
                    self.cool.pop(key, None)
                    self.disarm(key)
            for t in [] if key in self.frozen else pages:
                k = (key, t['id']); open_keys.add(k)
                if self.answers(t['ws']):
                    self.silent.pop(k, None)
                else:
                    self.silent.setdefault(k, now)
            why = pid = None
            over = [p for p in mine if p in self.hot and now - self.hot[p] >= self.cpu_s]
            large = [p for p in mine if self.big.get(p, 0) >= 2 or p in burst]
            hung = [t for t in pages if (key, t['id']) in self.silent and now - self.silent[(key, t['id'])] >= self.hung_s]
            flat = [p for p in mine if p in self.busy and now - self.busy[p] >= self.hung_s - WATCH_EVERY_S]
            if large:
                why, pid = 'memory', max(large, key=lambda p: mem[p])
            elif over:
                why, pid = 'cpu', max(over, key=lambda p: rate.get(p, 0))
            elif hung and flat:
                why, pid = 'hung', max(flat, key=lambda p: rate.get(p, 0))
            if why:
                done.append(self.recover(key, c, pid, why, int(rate.get(pid, 0)), int(mem.get(pid, 0)), pages))
            elif self.freeze_s and key not in self.frozen and now - self.used.get(key, c.get('started', now)) >= self.freeze_s and not self.held(key):
                if self._lifecycle(c['port'], 'frozen'):
                    self.frozen.add(key)
                    self.say('watch: browser %s idle for %d s: its tabs are frozen until the next job' % (str(key)[:8], self.freeze_s))
        for k in [k for k in self.silent if k not in open_keys]:
            self.silent.pop(k, None)
        for d in (self.used, ):
            for key in [k for k in d if k not in self.chrome.procs]:
                d.pop(key, None)
        for key in {k[0] for k in self.armed if k[0] not in self.chrome.procs}:
            self.disarm(key, ask=False)
        self.frozen &= set(self.chrome.procs)
        return [d for d in done if d]

    def recover(self, key, c, pid, why, pct, mb, pages):
        # Once more, from the system itself, immediately before stopping it: a page process of one of OUR profiles, and still this one.
        try:
            cmd = cmdline(pid).decode('utf8', 'replace')
        except Exception:
            return None
        m = UDD.search(cmd)
        if '--type=renderer' not in cmd or not m or os.path.realpath(m.group(1)) != os.path.realpath(os.path.join(PROFILES, c['profile'])):
            return None
        silent_before = [t for t in pages if not self.answers(t['ws'], 1.0)]
        if self.blame:
            try:
                self.blame_key = key
                for line in self.blame_lines(self.blame(pages)):
                    self.say('watch: browser %s: %s' % (str(key)[:8], line))
            except Exception as e:
                self.say('watch: browser %s: what the page was running could not be read (%s)' % (str(key)[:8], type(e).__name__))
            self.disarm(key, ask=False)
        try:
            self.kill(pid, signal.SIGKILL)
        except OSError:
            return None
        for d in (self.last, self.hot, self.busy, self.big):
            d.pop(pid, None)
        self.sleep(1.0)
        reloaded, failed, after = [], [], self.pages(c['port'])
        for t in after:
            if self.answers(t['ws'], 1.5):
                continue
            tab = tab_of(t, after)                    # a frame whose process is gone: its tab is loaded again
            if not tab or tab in reloaded or tab in failed:
                continue
            (reloaded if self.reload(c['port'], tab) else failed).append(tab)
        for k in [k for k in self.silent if k[0] == key]:
            self.silent.pop(k, None)
        hosts = sorted({host_of(t['url']) for t in (reloaded or silent_before or pages) if host_of(t['url'])})[:3]
        what = {'cpu': 'at %d%% of a processor for over %d s' % (pct, self.cpu_s), 'memory': 'holding %.1f GB of memory' % (mb / 1024),
                'hung': 'answering nothing for over %d s at %d%% of a processor' % (self.hung_s, pct)}[why]
        self.say('watch: browser %s, page %s: %s (%d%%, %d MB). Stopped its page process %d; %s' % (
            str(key)[:8], ', '.join(hosts) or 'unknown', what, pct, mb, pid,
            'loaded the page again in the same tab' if reloaded and not failed else
            'the page could NOT be loaded again (%d tab(s))' % len(failed) if failed else 'an embedded part of the page was stopped; the page itself still answers'))
        incident = {'id': '%x%04x' % (int(self.now() * 1000), pid % 65536), 'at': int(self.now()), 'session': str(key), 'why': why, 'cpu_pct': pct, 'mem_mb': mb,
                    'hosts': hosts, 'reloaded': len(reloaded), 'failed': len(failed), 'limits': {'cpu_pct': int(self.cpu_pct), 'cpu_s': int(self.cpu_s), 'mem_mb': int(self.mem_mb), 'hung_s': int(self.hung_s)}}
        self.incidents.append(incident); self.changed = True
        return incident

    # ---- 1.8.2: what was the page running? (Dec 2 and Dec 12, ALDI: twice the page ran away and nobody could say whose code it was)
    COUNTERS = ('Nodes', 'Documents', 'Frames', 'JSEventListeners', 'JSHeapUsedSize', 'JSHeapTotalSize', 'LayoutCount', 'RecalcStyleCount', 'ScriptDuration', 'LayoutDuration', 'TaskDuration')

    def arm(self, key, t):
        """A page that is getting hot may soon stop answering, and a page that answers nothing cannot be asked to turn its
        debugger on. So it is turned on now, while the page still answers, on a connection that is then kept: Chrome can halt
        a script through a debugger that is already on even when the script never lets go. Breakpoints are switched off first,
        so a `debugger` statement of the page's own never halts it because of us. Nothing is read from the page. The connection
        is given up as soon as the page is calm again (disarm)."""
        try:
            w = LocalSocket(t['ws'], timeout=1.5)
        except Exception:
            return False
        try:
            ok = w.call('Debugger.enable', {}, 1.5) is not None and w.call('Debugger.setBreakpointsActive', {'active': False}, 1.0) is not None
        except Exception:
            ok = False
        if not ok:
            w.close()
            return False
        self.armed[(key, t['id'])] = w
        return True

    def disarm(self, key, ask=True):
        for k in [k for k in self.armed if k[0] == key]:
            w = self.armed.pop(k)
            try:
                if ask:
                    w.call('Debugger.disable', {}, 0.5)
            except Exception:
                pass
            w.close()

    def _blame(self, pages, budget=WATCH_BLAME_S):
        """Asked of Chrome itself, through the page's own debugging address on this machine, just before the page is stopped:
        three times, where the page's script stands right now (Debugger.pause; through the connection kept since the page got
        hot when there is one, see arm), and the page's counters (how many elements, listeners, how much script memory). Only
        names of functions and addresses of script files are kept, never anything the page shows or holds. [] when the page
        gives nothing in time; never more than `budget` seconds."""
        out, end = [], time.monotonic() + budget
        left = lambda most: max(0.2, min(most, end - time.monotonic()))
        for t in [p for p in pages if p.get('type') == 'page'][:2]:
            if end - time.monotonic() < 1.5:
                break
            one = {'host': host_of(t['url']), 'counters': {}, 'stacks': [], 'armed': False}
            w, mine = self.armed.get((self.blame_key, t['id'])), False
            one['armed'] = w is not None
            try:
                if w is None:
                    w, mine = LocalSocket(t['ws'], timeout=1.5), True
                    if w.call('Debugger.enable', {}, left(1.5)) is None:
                        w.close(); w = None
                for _ in range(3 if w is not None else 0):
                    if end - time.monotonic() < 0.8:
                        break
                    w.call('Debugger.pause', {}, left(0.8))
                    ev = w.event(left(1.5))
                    if not ev:
                        break
                    one['stacks'].append([self._frame_of(f, getattr(w, 'scripts', {})) for f in (ev.get('callFrames') or [])[:6] if isinstance(f, dict)])
                    w.call('Debugger.resume', {}, left(0.5))
                    time.sleep(0.12)
            except Exception:
                pass
            finally:
                if w is not None and mine:
                    w.close()
            try:                                   # the counters need the page to answer; a page that never lets go gives none
                c = LocalSocket(t['ws'], timeout=1.0)
                try:
                    if c.call('Performance.enable', {}, left(0.8)) is not None:
                        m = c.call('Performance.getMetrics', {}, left(0.8))
                        for x in (m or {}).get('metrics') or []:
                            if isinstance(x, dict) and x.get('name') in self.COUNTERS and type(x.get('value')) in (int, float):
                                one['counters'][x['name']] = x['value']
                finally:
                    c.close()
            except Exception:
                pass
            out.append(one)
        return out

    @staticmethod
    def _frame_of(f, scripts=None):
        """One script frame as 'function (host/path:line)'. Names are cut to plain identifier characters and addresses to host and
        path, so nothing a page could write as a sentence gets into the log."""
        fn = re.sub(r'[^A-Za-z0-9_$.]', '', str(f.get('functionName') or ''))[:48] or '(anonymous)'
        loc = f.get('location') if isinstance(f.get('location'), dict) else {}
        url = str(f.get('url') or (scripts or {}).get(loc.get('scriptId')) or '')
        try:
            u = urllib.parse.urlsplit(url)
            where = (re.sub(r'[^A-Za-z0-9.-]', '', u.hostname or '') + re.sub(r'[^A-Za-z0-9._/~-]', '', u.path or ''))[:110] if u.scheme in ('http', 'https') else \
                re.sub(r'[^A-Za-z0-9._-]', '', url)[:60]
        except ValueError:
            where = ''
        line = loc.get('lineNumber')
        return '%s (%s%s)' % (fn, where or 'script with no address', ':%d' % (line + 1) if type(line) is int and 0 <= line < 10 ** 7 else '')

    @staticmethod
    def blame_lines(found):
        lines = []
        for one in found or []:
            c = one.get('counters') or {}
            if c:
                gb = lambda k: '%.1f GB' % (c[k] / 1073741824) if k in c else '?'
                n = lambda k: '{:,}'.format(int(c[k])) if k in c else '?'
                lines.append('before the stop, %s held %s elements, %s listeners, %s documents, %s frames; script memory %s of %s; %s layouts, %s style passes' % (
                    one.get('host') or 'the page', n('Nodes'), n('JSEventListeners'), n('Documents'), n('Frames'), gb('JSHeapUsedSize'), gb('JSHeapTotalSize'), n('LayoutCount'), n('RecalcStyleCount')))
            for i, st in enumerate(one.get('stacks') or [], 1):
                lines.append('before the stop, %s was running (look %d): %s' % (one.get('host') or 'the page', i, ' < '.join(st) if st else 'no script'))
            if not c and not one.get('stacks'):
                lines.append('before the stop, %s gave nothing about what it was running (%s)' % (one.get('host') or 'the page',
                    'its debugger was on, but no script was caught' if one.get('armed') else 'it stopped answering before its debugger could be turned on'))
        return lines[:10]

    def _reload(self, port, t):
        """Load the page again in the same tab (its process is gone; the tab is still there). True when Chrome took the request."""
        try:
            w = LocalSocket(t['ws'], timeout=3)
        except Exception:
            return False
        try:
            return w.call('Page.reload', {}, 8) is not None
        finally:
            w.close()

    def run(self, stop=lambda: False):
        """The watch's own thread: the worker's loop is inside one job (or waiting for one) for up to a minute at a time."""
        while not stop():
            try:
                self.tick()
            except Exception as e:
                self.say('watch: %s: %s' % (type(e).__name__, str(e)[:200]))
            self.sleep(WATCH_HOT_EVERY_S if self.hurry else WATCH_EVERY_S)

WEB_FILE = re.compile(re.escape(DROPLET_INBOX) + r'web-[a-f0-9]{32}\.bin')
SEND_MAX = 36 * 1024 * 1024          # of base64 in one answer: the server reads at most 40 MB, and an answer that is too long is lost whole
FILE_MAX = 25 * 1024 * 1024          # the library's limit for one file

def pack_files(back):
    """The files of one job for the server, as base64, the owner's files before the page trace; what no longer fits is left out."""
    files, room = {}, SEND_MAX
    for local, droplet in sorted(back.items(), key=lambda x: str(x[1]).endswith('.zip')):
        if droplet and os.path.isfile(local) and 0 < os.path.getsize(local) * 4 // 3 + 4 <= room:
            with open(local, 'rb') as f:
                files[droplet] = base64.b64encode(f.read()).decode()
            room -= len(files[droplet])
    return files

# ---------- 1.9.8 (web 0.59.15, Dec 27): a file that is already in this computer's Downloads folder, for the owner's own library
# Only the folder itself (nothing below it, no links to elsewhere), and never a file that holds passwords or keys.
NOT_THESE = re.compile(r'\.(?:crdownload|part|partial|download|tmp|pem|key|p12|pfx|jks|keystore|kdbx?|ppk|ovpn|1pux|env|gpg|asc)$|^\.|^id_(?:rsa|dsa|ecdsa|ed25519)', re.I)

def downloads_folders(cfg):
    """This user's Downloads, and on a PC the Downloads of the Windows account this program was installed from."""
    out = [os.path.expanduser('~/Downloads')]
    if not MAC:
        for name in (cfg.get('winuser'), os.path.basename(os.path.expanduser('~'))):
            if name and re.fullmatch(r'[^/\\:*?"<>|]{1,64}', str(name)):
                out.append('/mnt/c/Users/%s/Downloads' % name)
    return [d for i, d in enumerate(out) if os.path.isdir(d) and d not in out[:i]]

def downloads_job(cfg, job):
    """{'find': words} lists the newest files whose name holds them ('' = the newest of all); {'name': exact, 'to': place} sends one."""
    rows = []
    for d in downloads_folders(cfg):
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.is_file(follow_symlinks=False) and not NOT_THESE.search(e.name) and not EXPORT_NAME.search(e.name):
                        st = e.stat(follow_symlinks=False)
                        rows.append((st.st_mtime, e.name, st.st_size, e.path))
        except OSError:
            continue
    rows.sort(reverse=True)
    if job.get('name'):
        hit = next((r for r in rows if r[1] == str(job['name'])), None)
        if not hit:
            return {'ok': False, 'kind': 'no_such_file'}
        if not hit[2] or hit[2] > FILE_MAX:
            return {'ok': False, 'kind': 'too_large' if hit[2] else 'empty', 'bytes': hit[2]}
        if not WEB_FILE.fullmatch(str(job.get('to') or '')):
            return {'ok': False, 'kind': 'bad_place'}
        with open(hit[3], 'rb') as f:
            data = f.read(FILE_MAX + 1)
        log('downloads: %s (%d bytes) sent to the owner\'s library' % (ascii(hit[1])[:120], len(data)))
        return {'raw': json.dumps({'ok': True, 'file': {'name': hit[1], 'bytes': len(data), 'at': int(hit[0])}}), 'files': {job['to']: base64.b64encode(data).decode()}}
    norm = lambda t: re.sub(r'[\W_]+', ' ', str(t).lower()).strip()
    words = norm(job.get('find') or '')[:200].split()
    hits = [r for r in rows if all(w in norm(r[1]) for w in words)]
    return {'ok': True, 'total': len(hits), 'files': [{'name': n, 'bytes': b, 'at': int(t)} for t, n, b, _ in hits[:25]]}

def localize(inp):
    """Droplet inbox paths in a job -> files in this PC's inbox. Returns (input, {local: droplet}) for files to send back."""
    os.makedirs(INBOX, mode=0o700, exist_ok=True)
    back = {}
    inp = dict(inp)
    for key, ext in (('trace_path', '.zip'), ('capture_path', '.mhtml')):
        v = inp.get(key)
        if isinstance(v, str) and v.startswith(DROPLET_INBOX) and v.endswith(ext) and '/' not in v[len(DROPLET_INBOX):]:
            local = os.path.join(INBOX, os.path.basename(v)); inp[key] = local; back[local] = v
        elif key in inp:
            inp.pop(key)
    # 1.9.8: files the browser downloads (a list of places, one per file) and the document open in the tab (one place)
    slots = [inp.get('save_to')] + list(inp.get('download_to') if isinstance(inp.get('download_to'), list) else [])[:3]
    for v in slots:
        if isinstance(v, str) and WEB_FILE.fullmatch(v):
            back[os.path.join(INBOX, os.path.basename(v))] = v
    here = lambda v: os.path.join(INBOX, os.path.basename(v)) if isinstance(v, str) and WEB_FILE.fullmatch(v) else None
    if 'save_to' in inp:
        inp['save_to'] = here(inp['save_to'])
    if 'download_to' in inp:
        inp['download_to'] = [here(v) for v in slots[1:]]
    steps = []
    for st in inp.get('steps') or []:
        if st.get('kind') == 'upload' and st.get('file_b64'):
            local = os.path.join(INBOX, 'upload-%s.bin' % os.urandom(16).hex())
            with open(local, 'wb') as f:
                f.write(base64.b64decode(st['file_b64']))
            st = {k: v for k, v in st.items() if k != 'file_b64'}; st['file_path'] = local
        steps.append(st)
    if 'steps' in inp:
        inp['steps'] = steps
    return inp, back

# ---------- 1.2.4 (web 0.37.1, Nov 15): why this machine was offline ----------
# The server only sees that a machine stopped checking in. The assistant then guessed ("the Mac is asleep; restart the
# companion app" - there is no such app) while the Mac was awake on a Wi-Fi network that blocks the link to the server.
# The worker knows what happened, so it keeps a short record and sends it with its next check-in.
MAX_WAIT = 60       # longest pause between attempts while the server does not answer (1.2.1-1.2.3: 5 minutes)

def outage_kind(error):
    e = str(error)
    if re.search(r'Permission denied|relay refused|publickey|Host key verification', e):
        return 'server_refused'
    if re.search(r'Network is unreachable|Could not resolve hostname|nodename nor servname|Name or service not known|No route to host|Temporary failure in name resolution', e):
        return 'no_network'
    if re.search(r'banner exchange|timed out|Connection reset|Connection closed by|Connection refused|Broken pipe|did not answer', e):
        return 'network_blocked'
    return 'other'

class OutageLog:
    """The last few outages, kept in outages.json so a restart does not lose them. Sleep is found from the clocks: the
    monotonic clock stops while the machine sleeps (macOS and Linux), the wall clock does not."""
    def __init__(self, path=None, now=time.time, mono=time.monotonic):
        self.path, self.now, self.mono = path or os.path.join(BASE, 'outages.json'), now, mono
        try:
            with open(self.path) as f:
                self.items = [x for x in json.load(f) if isinstance(x, dict)][-5:]
        except (OSError, ValueError):
            self.items = []
        self.current = None
        self.gap = self.now() - self.mono()
    def _save(self):
        try:
            with open(self.path, 'w') as f:
                json.dump(self.items[-5:], f)
        except OSError:
            pass
    def tick(self):
        """Call once per loop: notices time the machine spent asleep."""
        gap = self.now() - self.mono()
        slept, self.gap = gap - self.gap, gap
        if slept > 90:
            end = self.now()
            self.items.append({'start': int(end - slept), 'end': int(end), 'kind': 'asleep', 'attempts': 0}); self._save()
            if self.current:
                self.current['start'] = int(end)              # the outage that continues after waking is its own
            return int(slept)
        return 0
    def failed(self, error):
        kind = outage_kind(error)
        if not self.current:
            self.current = {'start': int(self.now()), 'kind': kind, 'attempts': 0}
        self.current['attempts'] += 1
        if kind != 'other':
            self.current['kind'] = kind                        # the most telling reason seen during this outage
    def recovered(self):
        if not self.current:
            return None
        o = dict(self.current, end=int(self.now())); self.current = None
        self.items.append(o); self._save()
        return o
    def recent(self):
        return [dict(x) for x in self.items[-5:]]

def last_answer(raw):
    """The driver's own answer: the last line of its output that is one ({'ok': ...}, not a progress line). {} when there is none."""
    for line in reversed(str(raw or '').strip().splitlines()[-40:]):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict) and 'event' not in o and isinstance(o.get('ok'), bool):
            return o
    return {}

def job_word(raw):
    """How a driver job ended, for the worker log: fixed words only (ok, or the kind, stage and reason words the driver gives),
    never anything from a page."""
    o = last_answer(raw)
    if not o:
        return 'no answer from the driver'
    if o.get('ok'):
        return 'ok'
    word = lambda v: re.sub(r'[^a-z_]', '', str(v or ''))[:30]
    # 1.7.27: the driver's own page script threw inside the page (driver 0.45.11): the line of the script, a number, says where
    line = o.get('fault_line')
    fault = ('our page script failed' + (' at line %d' % line if isinstance(line, int) and not isinstance(line, bool) and 0 < line < 1000000 else '')) if o.get('fault') == 'page_script' else ''
    return ' '.join(x for x in (word(o.get('kind')) or 'failed', ('at ' + word(o.get('error_stage'))) if word(o.get('error_stage')) else '',
                               ('(' + word(o.get('reason') or o.get('error_type')) + ')') if word(o.get('reason') or o.get('error_type')) else '', fault) if x)

def busy_answer(op, ms, before=None):
    """What goes back when the page answers nothing. A read or a picture: page_busy. A step: what the driver itself reported
    about the press stays (never sent, or possibly sent); only the reason is the page. With no driver answer at all, a step
    that was never started is not_dispatched."""
    before = before if isinstance(before, dict) else None
    if op != 'act':
        return {'ok': False, 'kind': 'page_busy', 'busy_ms': int(ms)}
    if before:
        return {**before, 'ok': False, 'reason': 'page_busy', 'busy_ms': int(ms)}
    return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_busy', 'error_stage': 'connect', 'error_type': 'page_busy', 'busy_ms': int(ms)}

ASK_KINDS = ('geolocation', 'notifications', 'camera', 'microphone', 'clipboard-read', 'midi', 'window-management', 'local-fonts', 'idle-detection')
ORIGIN = re.compile(r'https?://[a-z0-9.-]{1,200}(?::\d{1,5})?')

def permission_job(cfg, dialogs, job):
    """1.9.8: the owner's answer to one of Chrome's permission boxes: never, once, always, or forget (ask again). Never and always are kept
    in this computer's own config, so they hold after Chrome is closed."""
    origin, kinds, decision = str(job.get('origin') or ''), [k for k in job.get('kinds') or [] if k in ASK_KINDS], job.get('decision')
    if not ORIGIN.fullmatch(origin) or not kinds or decision not in ('never', 'once', 'always', 'forget'):
        return {'ok': False, 'error': 'bad job'}
    rules = {k: dict(v) for k, v in dialogs.rules().items() if isinstance(v, dict)}
    mine = rules.setdefault(origin, {})
    for k in kinds:
        if decision in ('never', 'always'):
            mine[k] = decision
        else:
            mine.pop(k, None)
    if not mine:
        rules.pop(origin)
    if rules != dialogs.rules():
        cfg['chrome_permissions'] = dict(list(rules.items())[-300:]); save_running(cfg)
    keys = [job['session_id']] if job.get('session_id') in dialogs.procs else list(dialogs.procs)
    seen = [r for r in (dialogs.talk(k, {'cmd': 'permission', 'origin': origin, 'kinds': kinds, 'decision': decision}) for k in keys) if r]
    log('permission %s for %s: %s, %d box(es) closed' % (', '.join(kinds), origin, decision, sum(r.get('closed') or 0 for r in seen)))
    return {'ok': bool(seen) or decision != 'once', 'closed': sum(r.get('closed') or 0 for r in seen), 'open': sum(r.get('open') or 0 for r in seen), 'browser': bool(seen)}

class DialogWatch:
    """1.7.29: one `runner.cjs --watch` process per browser (driver 0.47.0). It reports a site's JavaScript box (confirm, alert,
    prompt, Leave site?) as it opens, keeps it for the person at the screen, and answers a confirm on its own only inside the window
    after an approved final step (after_ok), by the driver's own rule. Off with "dialog_watch": false in the worker's config."""
    def __init__(self, cfg, spawn=subprocess.Popen, now=time.time):
        self.cfg, self.spawn, self.now = cfg, spawn, now
        self.procs, self.held, self.lock = {}, {}, threading.Lock()
        self.seen = set()   # 1.9.7: browsers that have had a watch (a later one listens for Chrome's account box from the next page on)
        self.asks, self.changed = {}, False   # 1.9.8: Chrome's own permission boxes that are open, per browser; the server hears of them with the next hello

    def on(self):
        return self.cfg.get('dialog_watch', True) is not False and bool(self.cfg.get('node')) and os.path.isfile(str(self.cfg.get('runner') or ''))

    def ensure(self, key, port):
        if not self.on():
            return False
        with self.lock:
            p = self.procs.get(key)
            if p and p['proc'].poll() is None and p['port'] == port:
                return True
            if p:
                self._kill(p)
            env = dict(os.environ, PROCURATOR_PLAYWRIGHT_PATH=self.cfg.get('playwright') or '')
            # 1.9.7 (driver 0.50.0): the watch also holds the listener for Chrome's own account box ("Continue as NAME") and answers the
            # driver's questions about it on a socket only this user can open. Nothing else may attach one (runner.cjs, WHO LISTENS).
            sock = os.path.join(tempfile.gettempdir(), 'procurator-box-%s-%s.sock' % (re.sub(r'[^a-zA-Z0-9]', '', str(key))[:8], os.urandom(4).hex()))
            mode, _ = ('again' if key in self.seen else 'fresh'), self.seen.add(key)
            try:
                proc = self.spawn([self.cfg['node'], self.cfg['runner'], '--watch', 'http://127.0.0.1:%d' % port, sock, mode], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
            except Exception as e:
                log('dialog watch for %s did not start: %s' % (str(key)[:8], e))
                return False
            self.procs[key] = {'proc': proc, 'port': port, 'sock': sock}
            self.held[key] = {}; self.asks[key] = {}
        t = threading.Thread(target=self._read, args=(key, proc), daemon=True)
        t.start()
        return True

    def _read(self, key, proc):
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            self.event(key, ev)

    def event(self, key, ev):
        kind = ev.get('event')
        with self.lock:
            held = self.held.setdefault(key, {})
            if kind == 'dialog':
                held[ev.get('id')] = {'id': ev.get('id'), 'type': str(ev.get('type') or '')[:20], 'message': str(ev.get('message') or '')[:300],
                                      'url': str(ev.get('url') or '')[:200], 'since': self.now()}
            elif kind in ('closed', 'answered'):
                held.pop(ev.get('id'), None)
            elif kind == 'lost':
                held.clear(); self.asks.pop(key, None)
            elif kind == 'ask':          # 1.9.8 (driver 0.51.0): {"id", "kinds": ["geolocation"], "origin": "https://…"}
                self.asks.setdefault(key, {})[ev.get('id')] = {'origin': str(ev.get('origin') or '')[:200], 'kinds': [k for k in ev.get('kinds') or [] if k in ASK_KINDS][:4], 'since': self.now()}
                self.changed = True
            elif kind == 'ask_closed':
                self.asks.setdefault(key, {}).pop(ev.get('id'), None)
        if kind == 'ready' and self.rules():
            self.talk(key, {'cmd': 'permission_rules', 'rules': self.rules()})
        if kind == 'ask':
            log('Chrome asks in %s: %s for %s' % (str(key)[:8], ', '.join(ev.get('kinds') or [])[:80], ascii(str(ev.get('origin') or ''))[:100]))
        if kind == 'dialog':
            log('a site box is open in %s: %s %r (held for the person at the screen)' % (str(key)[:8], ev.get('type'), str(ev.get('message') or '')[:80]))
        elif kind == 'answered' and ev.get('by') == 'rule':
            log('a site box in %s was answered OK after an approved step: %r' % (str(key)[:8], str(ev.get('message') or '')[:80]))

    def pending(self, key):
        with self.lock:
            return list((self.held.get(key) or {}).values())

    def box_socket(self, key):
        """Where the driver asks this browser's watch about Chrome's account box, or None (no watch, or one that is still starting)."""
        with self.lock:
            p = self.procs.get(key)
        return p['sock'] if p and p.get('sock') and p['proc'].poll() is None and os.path.exists(p['sock']) else None

    # ---------- 1.9.8 (web 0.59.15): "apps.example.com wants to know your location"
    def rules(self):
        """The owner's lasting decisions at this computer: {origin: {kind: never|always}}."""
        r = self.cfg.get('chrome_permissions')
        return r if isinstance(r, dict) else {}

    def talk(self, key, msg, timeout=15):
        """One question to this browser's watch over its socket; None when it does not answer."""
        path = self.box_socket(key)
        if not path:
            return None
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                c.settimeout(timeout); c.connect(path); c.sendall((json.dumps(msg) + '\n').encode())
                buf = b''
                while True:
                    d = c.recv(65536)
                    if not d:
                        break
                    buf += d
            out = json.loads(buf.decode())
            return out if isinstance(out, dict) else None
        except (OSError, ValueError):
            return None

    def open_asks(self):
        """What the server is told: every open box but one that only asks to send notifications (answered here, see settle)."""
        with self.lock:
            return [{'session': str(k), 'origin': a['origin'], 'kinds': a['kinds'], 'since': int(a['since'])} for k, by in self.asks.items() for a in by.values()
                    if a['kinds'] and a['kinds'] != ['notifications']][:10]

    def settle(self):
        """A website's wish to send notifications is no use in this browser: answered "no" and closed by itself (until the browser closes).
        Called between two jobs, never while one runs."""
        with self.lock:
            mine = [(k, a['origin']) for k, by in self.asks.items() for a in by.values() if a['kinds'] == ['notifications']]
        for key, origin in mine:
            r = self.talk(key, {'cmd': 'permission', 'origin': origin, 'kinds': ['notifications'], 'decision': 'never'})
            log('notifications for %s: %s' % (ascii(origin)[:100], 'refused, box closed' if r and r.get('closed') else 'refused' if r and r.get('ok') else 'the box could not be answered'))
            with self.lock:                      # once per box, whatever came of it
                for i, a in list(self.asks.get(key, {}).items()):
                    if a['origin'] == origin and a['kinds'] == ['notifications']:
                        self.asks[key].pop(i, None)

    def send(self, key, cmd):
        with self.lock:
            p = self.procs.get(key)
        if not p or p['proc'].poll() is not None:
            return False
        try:
            p['proc'].stdin.write(json.dumps(cmd) + '\n'); p['proc'].stdin.flush()
            return True
        except Exception:
            return False

    def after_ok(self, key, ms):
        return self.send(key, {'cmd': 'after_ok', 'ms': int(ms)})

    def _kill(self, p):
        try:
            p['proc'].terminate(); p['proc'].wait(timeout=3)
        except Exception:
            try: p['proc'].kill()
            except Exception: pass
        try: os.remove(p.get('sock') or '')
        except OSError: pass

    def stop(self, key):
        with self.lock:
            p = self.procs.pop(key, None); self.held.pop(key, None); self.asks.pop(key, None); self.seen.discard(key)
        if p:
            self._kill(p)


def dialog_answer(op, held, where):
    """1.7.29: the answer to a job while a site's box is held open in that browser (nothing was done; the box blocks the page)."""
    d = sorted(held, key=lambda x: x.get('since') or 0)[0]
    return {'ok': False, 'kind': 'page_dialog_open', 'operation': op, 'dialog': {k: d.get(k) for k in ('type', 'message', 'url')},
            'note': 'The site is showing its own box in the browser on the %s (%s: "%s"). Nothing was done: the page waits for that box. '
                    'The owner answers it at the screen (OK or Cancel) and tells PROCURATOR; never repeat the step that opened it.' % (where, d.get('type'), d.get('message'))}


class Worker:
    def __init__(self, cfg):
        self.cfg, self.chrome = cfg, Chrome(cfg)
        self.dialogs = DialogWatch(cfg)   # 1.7.29
        self.outages = OutageLog()
        self.vault = vault_machine(cfg)
        # 1.7.26: the page watch (its own thread is started by loop(); tests call tick() themselves)
        self.watch = PageWatch(self.chrome, cfg, held=lambda key: bool(self.vault and self.vault.locked(key)))
        try:
            reap_orphans()                       # 1.1.1: a fresh worker owns no browser yet; close any left by the last one
        except Exception as e:
            log('leftover check failed: %s' % e)

    def hello(self):
        return relay(self.cfg, 'bhello', {'version': reported_version(self.cfg), 'label': self.cfg.get('label', 'Home PC'), 'chrome': self.chrome.version(), 'headed': headed(),
                                          'profiles': [{'name': n, 'ready': bool(v.get('ready'))} for n, v in sorted(self.cfg['profiles'].items())][:100],
                                          'sessions': self.chrome.alive()[:10], 'vitals': vitals(), 'outages': self.outages.recent(),
                                          'vault': bool(self.vault and self.vault.paired()),
                                          'incidents': self.watch.recent(),         # 1.7.26: pages the watch had to stop and load again
                                          'asks': self.dialogs.open_asks()})

    def handle(self, job):
        op = job.get('op')
        try:
            if op == 'vault':
                c = self.chrome.procs.get(job.get('session_id') or (job.get('input') or {}).get('session_id'))
                if c:
                    self.watch.touch(job.get('session_id') or (job.get('input') or {}).get('session_id'), c['port'])
                return self.vault_job(job)
            # 1.3.0: while a private sign-in is in progress in a browser, nothing else may read or drive that browser.
            if self.vault and op == 'driver' and self.vault.locked(job.get('session_id')):
                return {'raw': json.dumps({'ok': False, 'kind': 'vault_locked', 'error': 'A private sign-in is in progress in this browser; wait for it to finish.'})}
            if self.vault and op == 'close':
                self.vault.release(job.get('session_id'))
            if op == 'start':
                sid, profile, url = job['session_id'], job['profile'], job.get('url') or 'about:blank'
                if not SID.match(sid) or not PROFILE.match(profile):
                    return {'ok': False, 'error': 'bad job'}
                if never_host(url, job.get('opened_sites')):
                    return {'ok': False, 'error': 'never-browsed site (refused on this PC)'}
                self.chrome.launch(sid, profile)
                self.cfg['profiles'].setdefault(profile, {'ready': False}); save_running(self.cfg)
                return {'ok': True}
            if op == 'close':
                self.dialogs.stop(job.get('session_id')); self.chrome.stop(job.get('session_id')); return {'ok': True}
            if op == 'signin':
                profile, url = job['profile'], job.get('url') or 'about:blank'
                if not PROFILE.match(profile) or never_host(url, job.get('opened_sites')):
                    return {'ok': False, 'error': 'refused'}
                self.chrome.launch('signin-' + profile, profile, url, visible=True)
                self.cfg['profiles'].setdefault(profile, {'ready': False}); save_running(self.cfg)
                return {'ok': True, 'visible': headed()}
            if op == 'profile':
                profile = job['profile']
                if not PROFILE.match(profile):
                    return {'ok': False, 'error': 'bad profile'}
                self.chrome.stop('signin-' + profile)
                self.cfg['profiles'].setdefault(profile, {})['ready'] = bool(job.get('ready')); save_running(self.cfg)
                return {'ok': True}
            if op == 'driver':
                return self.driver(job)
            if op == 'permission':                 # 1.9.8
                return permission_job(self.cfg, self.dialogs, job)
            if op == 'downloads':                  # 1.9.8
                return downloads_job(self.cfg, job)
            return {'ok': False, 'error': 'unknown job'}
        except Exception as e:
            log('job %s %s failed: %s' % (job.get('id'), op, e))
            return {'ok': False, 'error': str(e)[:200]}

    def vault_driver(self, sid, rid=''):
        """Runs the installed vault driver against this session's Chrome. Secrets go in on standard input; one status line comes back.
        1.7.2: every run is written to the worker log: the step, how it ended, the reason word, where it stopped, how long it took
        and, after an error, what the error said. Never a user ID, a password or a code (vault_log_line)."""
        def run(op, payload, secret=None):
            p = self.chrome.procs.get(sid)
            if not p or p['proc'].poll() is not None:
                log('vault %s %s: not run, the browser is closed' % (op, rid[:8] or '-'))
                raise self.vault_error('the browser is closed')
            inp = {'op': op, 'connectUrl': 'http://127.0.0.1:%d' % p['port'], **payload, **({'secret': secret} if secret else {})}
            path = self.cfg.get('vault_driver') or os.path.join(os.path.dirname(self.cfg.get('runner') or BASE), 'vault_driver.cjs')
            env = dict(os.environ, PROCURATOR_PLAYWRIGHT_PATH=self.cfg['playwright'])
            began, out, err_text, timed_out = time.time(), None, '', False
            try:
                r = subprocess.run([self.cfg['node'], path], input=json.dumps(inp), capture_output=True, text=True, timeout=75, env=env)
                err_text = r.stderr or ''
                try:
                    out = json.loads((r.stdout.strip().splitlines() or ['{}'])[-1])
                except ValueError:
                    out = None
                if not isinstance(out, dict) or not out:
                    # 1.7.8: only a fill can have typed anything; an outline or a step never types (the log said typed=yes for them)
                    out = {'ok': False, 'status': 'failed', 'reason': 'driver_error', 'typed': op in ('fill', 'pt_fill'), 'cleared': False,
                           'err': 'the driver gave no answer (exit %s)' % r.returncode}
            except subprocess.TimeoutExpired as e:
                # The driver was stopped at the time limit. Its marks on standard error say where it was. Handled like any
                # driver error: nothing counts as a try, and a page that may hold typed text is blanked by the caller.
                timed_out, err_text = True, e.stderr.decode('utf-8', 'replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
                out = {'ok': False, 'status': 'failed', 'reason': 'driver_error', 'typed': op in ('fill', 'pt_fill'), 'cleared': False, 'err': 'stopped at the 75 s limit'}
            finally:
                inp = None
            marks = re.findall(r'^@ ([a-z_:]{1,40})$', err_text, re.M)
            if marks and not out.get('at'):
                out['at'] = marks[-1]
            try:
                log(vault_log_line(op, rid, out, time.time() - began, {'secret': secret, 'user_id': payload.get('user_id')}))
            except Exception:
                pass
            out.pop('err', None)                 # for this machine's log only; the droplet gets the reason word
            return out
        return run

    def local_task(self, action):
        """1.8.1: open (or show again) the import or pairing page on this computer. Answers at once; the page does the rest."""
        cur = LOCAL_TASKS.get(action)
        if cur and cur.alive():
            open_local(cur.url)
            return {'ok': True, 'already': True}
        if action == 'import_open' and not self.vault.paired():
            return {'ok': False, 'error': 'not_paired'}
        rc = lambda cmd, d: relay(self.cfg, cmd, d)
        t = (ImportSession(self.vault, rc) if action == 'import_open' else PairSession(self.vault, rc)).start()
        LOCAL_TASKS[action] = t
        return {'ok': True, 'opened': True, **({'found': len(t.found)} if action == 'import_open' else {'code': t.code})}

    def vault_job(self, job):
        """1.3.0: prepare / fill / code / cancel for one vault sign-in. Answers with a status and a reason, never a value."""
        if not self.vault:
            return {'ok': False, 'error': 'vault_unavailable', 'detail': VAULT_WHY[0]}
        action, sid = job.get('action'), job.get('session_id')
        try:
            if action == 'cancel':
                return self.vault.cancel(job)
            if action == 'forget':
                return self.vault.forget(job)
            if action in ('import_open', 'pair_open'):   # 1.8.1: started from the dashboard's Vault page; a page opens here
                return self.local_task(action)
            if action == 'copy':                   # 0.57.4: copy logins to another paired computer (owner-approved); 1.8.2: or one the owner paired
                import vault_import as VI
                out = VI.copy_job(self.vault, job)
                log('vault copy to %s: %s' % (re.sub(r'[^a-z0-9-]', '', str(job.get('target') or ''))[:20] or '?',
                    ('%d login(s) sealed for it (%s)' % (len(out.get('sealed') or {}), 'it is a paired computer' if job.get('proof') is not None else 'approved by the owner'))
                    if out.get('ok') else 'refused: %s' % str(out.get('detail') or out.get('error') or '')[:160]))
                return out
            if action == 'revoke':                 # 1.8.2: a computer the owner removed from the vault is never sealed for again
                import vault_import as VI
                return VI.revoke_job(self.vault, job)
            if action == 'prepare':
                if not isinstance(sid, str) or not SID.match(sid):
                    return {'ok': False, 'error': 'bad job'}
                return self.vault.prepare(job, self.vault_driver(sid, str(job.get('request') or '')), never=never_host)
            if action in ('survey_outline', 'survey_step'):          # 1.7.0: the sign-in agent reads the saved sign-in page
                if not isinstance(sid, str) or not SID.match(sid):
                    return {'ok': False, 'error': 'bad job'}
                return self.vault.survey(job, self.vault_driver(sid, str(job.get('request') or '')), never=never_host)
            if action == 'point_open':                               # 1.9.9: sign in at marks the owner approves on a picture
                if not isinstance(sid, str) or not SID.match(sid):
                    return {'ok': False, 'error': 'bad job'}
                return self.vault.point_open(job, self.vault_driver(sid, str(job.get('request') or '')), never=never_host)
            p = self.vault.pending.get(job.get('request')) or {}
            if action in ('point_press', 'point_again'):
                f = self.vault.point_press if action == 'point_press' else self.vault.point_again
                return f(job, self.vault_driver(p.get('session_id'), str(job.get('request') or '')), never=never_host)
            if action in ('point_marks', 'point_done') and not p.get('session_id'):
                return {'ok': True, 'refused': 'closed'}
            run = self.vault_driver(p.get('session_id'), str(job.get('request') or ''))
            out = (self.vault.fill(job, run) if action == 'fill' else self.vault.code(job, run) if action == 'code'
                   else self.vault.choose(job, run) if action == 'choose'
                   else self.vault.point_marks(job, run) if action == 'point_marks' else self.vault.point_done(job, run) if action == 'point_done'
                   else self.vault.point_fill(job, run) if action == 'point_fill' else self.vault.point_next(job, run) if action == 'point_next'
                   else self.vault.continue_signin(job, run) if action == 'continue' else {'ok': False, 'error': 'unknown vault job'})
            if out.pop('close_browser', False):
                log('vault %s %s: the page could not be confirmed clean, so that browser was closed' % (action, str(job.get('request') or '-')[:8]))
                self.dialogs.stop(p.get('session_id')); self.chrome.stop(p.get('session_id'))     # could not confirm the page was left clean: close that browser
            return out
        except self.vault_error as e:
            log('vault %s %s refused: %s' % (action, re.sub(r'[^A-Za-z0-9]', '', str(job.get('request') or ''))[:8] or '-', e))
            return {'ok': False, 'error': str(e)[:200]}

    def driver(self, job):
        sid, inp = job.get('session_id'), dict(job.get('input') or {})
        if inp.get('operation') not in DRIVER_OPS:
            return {'raw': json.dumps({'ok': False, 'kind': 'unsupported_on_home_browser'})}
        urls = [inp.get('url')] + [st.get('url') for st in inp.get('steps') or [] if st.get('kind') == 'navigate'] + [inp.get('read_url')]
        opened = inp.pop('opened_sites', None)
        if any(never_host(u, opened) for u in urls if u):
            return {'raw': json.dumps({'ok': False, 'kind': 'refused_never'})}
        p = self.chrome.procs.get(sid)
        if not p or p['proc'].poll() is not None:
            return {'raw': json.dumps({'ok': False, 'kind': 'browser_closed'})}
        # 1.6.0: a mirror profile reads its own service's chat list and chats and does nothing else; the mirror operations run
        # nowhere else. The flag is set here only, from the profile Chrome actually runs on (never from the request).
        mp = MIRROR_PROFILE.match(p.get('profile') or '')
        if bool(mp) != (inp.get('operation') in MIRROR_OPS) or (mp and inp.get('service') != mp.group(1)):
            return {'raw': json.dumps({'ok': False, 'kind': 'mirror_profile_only' if not mp else 'mirror_profile_read_only'})}
        inp['mirror'] = bool(mp)
        inp['connectUrl'] = 'http://127.0.0.1:%d' % p['port']
        # 1.7.26 (fix list F25, F24). The driver cannot even connect to a browser in which one page answers nothing: on Dec 2
        # every read, step and picture of the ALDI page waited out its minute and ended as "no answer came back in time". A
        # page the watch has seen silent for 20 s or more, and that is still silent when asked now, is answered at once: "the
        # page is busy", and nothing has been pressed. (A page that is only heavy for some seconds is not held back: the driver
        # runs as always, and asks the page itself.) And every job leaves one line in the worker log: what, in which browser,
        # how it ended, how long.
        op, began = str(inp.get('operation')), time.time()
        # 1.7.29: a site's box held open in this browser blocks every connection to it; answer at once and say what it asks.
        if self.dialogs.ensure(sid, p['port']):
            held = self.dialogs.pending(sid)
            if held:
                log('job %s %s in %s: a site box is open (%s); nothing was done' % (str(job.get('id'))[:8], op, str(sid)[:8], held[0].get('type')))
                return {'raw': json.dumps(dialog_answer(op, held, 'Mac' if MAC else 'PC')), 'files': {}}
            if op == 'act' and inp.get('dialog_ok') is True:
                self.dialogs.after_ok(sid, 90000)   # the step's own run plus the moments after it
        inp.pop('box_socket', None)             # this machine's own, never one from a request
        box = self.dialogs.box_socket(sid)
        if box:
            inp['box_socket'] = box
        self.watch.touch(sid, p['port'])
        quiet = self.watch.silent_for(sid)
        if quiet >= 20 and self.watch.busy_ms(p['port'], tries=1):
            log('job %s %s in %s: the page is busy (it has answered nothing for %d s); nothing was done' % (str(job.get('id'))[:8], op, str(sid)[:8], quiet))
            return {'raw': json.dumps(busy_answer(op, int(quiet * 1000))), 'files': {}}
        inp, back = localize(inp)
        env = dict(os.environ, PROCURATOR_PLAYWRIGHT_PATH=self.cfg['playwright'], PROCURATOR_INBOX_PREFIX=INBOX + '/')
        files = {}
        try:
            r = subprocess.run([self.cfg['node'], self.cfg['runner']], input=json.dumps(inp), capture_output=True, text=True, timeout=68, env=env)
            raw = r.stdout
        except subprocess.TimeoutExpired as e:
            raw = (e.stdout or b'').decode('utf8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        word = job_word(raw)
        if word.split(' ')[0] not in ('ok', 'stale', 'left_site', 'fields_incomplete', 'verification_pending', 'page_busy') and 'page_busy' not in word:
            # it did not end well: was the page the reason? One more question; the answer goes back with the driver's own
            late = self.watch.busy_ms(p['port'], tries=1)
            if late:
                raw = (raw.rstrip('\n') + '\n' if raw.strip() else '') + json.dumps(busy_answer(op, max(late, int((time.time() - began) * 1000)), last_answer(raw)))
                word += ' (the page no longer answers)'
        log('job %s %s in %s: %s in %.1f s' % (str(job.get('id'))[:8], op, str(sid)[:8], word, time.time() - began))
        files = pack_files(back)
        for st in inp.get('steps') or []:
            if st.get('kind') == 'upload' and st.get('file_path', '').startswith(INBOX):
                back[st['file_path']] = None
        for local in back:
            try: os.remove(local)
            except OSError: pass
        return {'raw': raw, 'files': files}

    def loop(self, once=False, sleep=time.sleep):
        last_hello = 0
        fails = 0
        if not once and not self.watch.off:
            threading.Thread(target=self.watch.run, daemon=True, name='page-watch').start()
            log('page watch on: a page process over %d%% of a processor for %d s, over %d MB, or silent for %d s is stopped and its page loaded again'
                % (self.watch.cpu_pct, self.watch.cpu_s, self.watch.mem_mb, self.watch.hung_s))
        while True:
            if self.outages.tick():
                last_hello = 0                       # back from sleep: say so at once
            if self.watch.changed:
                self.watch.changed, last_hello = False, 0   # the watch stopped a page: the server hears it with the next hello
            if self.dialogs.changed:
                self.dialogs.changed, last_hello = False, 0   # 1.9.8: Chrome asks something: the owner hears it now
            try:
                self.dialogs.settle()
                if time.time() - last_hello > 30:
                    self.hello(); last_hello = time.time()
                busy = bool(self.chrome.alive())
                got = relay(self.cfg, 'bpull', {'wait': 20 if busy else 25}, timeout=60).get('job')
                if got:
                    out = self.handle(got)
                    if 'raw' in out:
                        relay(self.cfg, 'bresult ' + got['id'], {'stdout': out['raw'], 'files': out.get('files') or {}}, timeout=180)
                    else:
                        relay(self.cfg, 'bresult ' + got['id'], {'stdout': json.dumps(out)}, timeout=60)
                    last_hello = 0 if got.get('op') in ('start', 'close', 'profile', 'signin') else last_hello
                if fails:
                    o = self.outages.recovered()
                    log('droplet reachable again after %d failed attempt(s)%s' % (fails, ' (%s for %d s)' % (o['kind'], o['end'] - o['start']) if o else ''))
                    if o:
                        try:
                            self.hello(); last_hello = time.time()   # report the outage now, not in 30 s
                        except Exception:
                            pass
                fails = 0
            except Exception as e:
                # 1.2.1: back off while the droplet does not answer (10 s, 20, 40 … 5 min) instead of a new connection every
                # 10-25 s, which can keep a server-side limit on this address in force.
                fails += 1
                self.outages.failed(e)
                # 1.2.4: at most a minute between attempts, so the machine is back within a minute of its network allowing it.
                wait = min(MAX_WAIT, 10 * 2 ** min(fails - 1, 5))
                log('loop: %s%s' % (str(e)[:300], ' (attempt %d; next in %d s)' % (fails, wait) if fails > 1 else ''))
                sleep(wait)
            if once:
                return

VAULT_WHY = ['']

def vault_log_line(op, rid, out, seconds, secret=None):
    """1.7.2: one line of the worker log for one run of the vault driver. Fixed words and reason words only: the request id
    (first 8 characters), the step, how it ended, the reason, where the driver stopped, the address it was on (no path, no
    query), the time taken, and an error's first line. Every value of this run's secrets is masked first, and anything that is
    not plain text is dropped, so a user ID, password or code cannot reach the log even if a page put one in an error."""
    secrets_ = []
    def collect(v):
        if isinstance(v, str) and len(v) >= 3:
            secrets_.append(v)
        elif isinstance(v, dict):
            for x in v.values():
                collect(x)
    collect(secret or {})
    def word(v, n=80, allow=r'A-Za-z0-9 _().:,/=*?-'):
        t = str(v if v is not None else '')
        for x in secrets_:
            t = t.replace(x, '***')
        return re.sub(r' {2,}', ' ', re.sub('[^%s]' % allow, ' ', t.split('\n')[0])).strip()[:n]
    how = out.get('status') if isinstance(out.get('status'), str) else ('ok' if out.get('ok') else 'no')
    parts = ['vault %s %s: %s' % (word(op, 20), word(rid, 8) or '-', word(how, 20))]
    for key, label, n in (('reason', 'reason', 80), ('detail', 'detail', 80), ('step', 'step', 20), ('at', 'at', 40)):
        if out.get(key):
            parts.append('%s=%s' % (label, word(out.get(key), n)))
    origin = str(out.get('origin') or '')
    if re.match(r'^https?://[A-Za-z0-9.:-]{1,100}$', origin):
        parts.append('on=' + origin)
    if 'typed' in out:
        parts.append('typed=%s cleared=%s' % ('yes' if out.get('typed') else 'no', 'yes' if out.get('cleared', not out.get('typed')) else 'no'))
    parts.append('%.1fs' % max(0.0, seconds))
    if out.get('err'):
        parts.append('error="%s"' % word(out.get('err'), 160))
    if out.get('diag'):   # 1.7.13: what a "where should the code go" screen is made of (structure only, digits masked by the driver)
        parts.append('diag="%s"' % word(out.get('diag'), 900, allow=r'A-Za-z0-9 _().:,/=*?#<>|\[\]-'))
    return ' '.join(parts)

def vault_machine(cfg=None):
    """The vault module that ships beside this file (vault_machine.py), or None with the reason in VAULT_WHY."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import vault_machine as VM
        Worker.vault_error = VM.VaultError
        return VM.Machine(BASE)
    except Exception as e:
        VAULT_WHY[0] = str(e)[:200]
        Worker.vault_error = ValueError
        return None

def cmd_vault_status():
    m = vault_machine()
    if not m:
        print('  vault      unavailable: ' + VAULT_WHY[0]); return 1
    s = m.state()
    try:
        import vault_machine as VM
        VM.crypto()
    except Exception as e:
        print('  vault      ' + str(e)); return 1
    if not m.paired():
        print('  vault      not paired. Run: python3 %s vault-pair' % os.path.abspath(__file__)); return 0
    print('  vault      paired as "%s" with %s on %s' % (s['machine'], s['origin'], time.strftime('%b %d %Y', time.localtime(s['paired_at']))))
    print('  passkeys   %d trusted for sign-in approvals · code %s' % (len(s['passkeys']), VM.show(s['fingerprint'])))
    print('  key        kept in %s' % ('the login Keychain' if s.get('key_store') == 'keychain' else m.key_path + ' (this user only)'))
    print('  addresses  %s' % ('ANY ADDRESS IS ON: a sign-in on the open page may run on an address not saved with the login, after your Face ID approval of that address (vault-any-address off)'
                               if m.any_address() else 'saved addresses only (vault-any-address on changes that)'))
    sp = m.site_passkeys()
    if sp:
        print('  site keys  %d site passkey(s): %s' % (len(sp), ', '.join(sorted(r.get('site', '?') + ('' if r.get('confirmed') else ' (not confirmed)') for r in sp.values()))))
    return 0

# ---------------------------------------------------------------- 1.9.2: this program's own questions and pages, in Spanish
# The words a person reads at this computer while adding it, pairing it or importing passwords. The computer's language decides, as in
# the installers: PROCURATOR_LANG when the installer set it, else macOS or Windows' own language, else the terminal's. A line with no
# translation here is printed as it was. "yes" is always an answer; on a Spanish computer "sí" is one too.
_LANG = []

def spanish():
    if not _LANG:
        v = os.environ.get('PROCURATOR_LANG') or ''
        try:
            if not v and MAC:
                m = re.search(r'[A-Za-z]{2}', subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True, text=True, timeout=10).stdout)
                v = m.group(0) if m else ''
            elif not v and os.path.exists('/mnt/c/Windows'):
                ps = shutil.which('powershell.exe') or '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
                v = subprocess.run([ps, '-NoProfile', '-Command', '(Get-UICulture).Name'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout.strip()
        except Exception:
            v = ''
        _LANG.append((v or os.environ.get('LC_ALL') or os.environ.get('LANG') or 'en').lower().startswith('es'))
    return _LANG[0]

def tr(line):
    return ES.get(line, line) if spanish() else line

def says_yes(answer, default=False):
    a = str(answer or '').strip().lower()
    return a in (('yes', 'y') if default else ('yes',)) or (default and a == '') or (spanish() and a in (('si', 'sí', 's') if default else ('si', 'sí')))

ES = {
    'The vault cannot run here: ': 'La bóveda no puede funcionar aquí: ',
    'Pairing could not start: %s': 'No se pudo empezar la vinculación: %s',
    'This machine: %s': 'Esta computadora: %s',
    'This computer: %s': 'Esta computadora: %s',
    'Pairing code: %s': 'Código de vinculación: %s',
    'On your phone open the dashboard > Vault. It shows this machine as "waiting to pair" with a code.':
        'En su teléfono abra el panel > Bóveda. Muestra esta computadora a la espera de vincularse, con un código.',
    'If the two codes are the same, tap Approve there (Face ID). If they differ, stop: type no.':
        'Si los dos códigos son iguales, toque Mismo código: aprobar (Face ID). Si son distintos, no siga: escriba no.',
    'Same code, and approved on the phone? Type yes to finish: ': '¿El código es el mismo y ya lo aprobó en el teléfono? Escriba sí para terminar: ',
    'Stopped. Nothing was saved.': 'Detenido. No se guardó nada.',
    'Could not reach the droplet: %s': 'No se pudo conectar con el servidor: %s',
    'Not paired: %s': 'Sin vincular: %s',
    'Paired. This machine now accepts sign-in approvals only from your %d passkey(s).':
        'Vinculada. Esta computadora ahora acepta aprobaciones de inicio de sesión solo de sus llaves de acceso (%d).',
    'Nothing to restart: the running worker reads the pairing on the next sign-in.': 'No hay que reiniciar nada: se usa desde el próximo inicio de sesión.',
    'No approval arrived from the dashboard. Approve on the phone, then run vault-pair again.':
        'No llegó ninguna aprobación desde el panel. Apruebe en el teléfono y ejecute vault-pair otra vez.',
    'Paste the join line from the dashboard (server address and code): ': 'Pegue la línea del panel (dirección del servidor y código): ',
    'That is not a join line. It looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH': 'Esa no es la línea del panel. Es parecida a: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH',
    'That server address does not look right: %s': 'Esa dirección de servidor no parece correcta: %s',
    'Nothing was pasted.': 'No se pegó nada.',
    'That is only the code. Copy the whole line: the server address, a space, then the code. It looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH':
        'Eso es solo el código. Copie la línea completa: la dirección del servidor, un espacio y el código. Es parecida a: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH',
    'That is only the server address. The code is missing after it. The line looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH':
        'Eso es solo la dirección del servidor. Falta el código después. La línea es parecida a: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH',
    # what the server answers (machine_join.py)
    'That is not a join code. Copy the line from Dashboard › Machines › Add a computer.': 'Ese no es un código válido. Copie la línea de Panel › Computadoras › Añadir una computadora.',
    'No join code is active. Make a new one: Dashboard › Machines › Add a computer.': 'No hay ningún código activo. Cree uno nuevo: Panel › Computadoras › Añadir una computadora.',
    'That join code is not the one on the dashboard (it may have expired). Check it and try again.': 'Ese código no es el del panel (puede que haya vencido). Revíselo e inténtelo de nuevo.',
    'Too many tries from this address. Wait an hour.': 'Demasiados intentos desde esta dirección. Espere una hora.',
    'Three computers are already waiting to be added. Approve or decline them first.': 'Ya hay tres computadoras esperando. Primero apruébelas o recházelas en el panel.',
    'This computer has no browser key yet. Run its installer first.': 'Esta computadora todavía no tiene su clave. Ejecute primero el instalador.',
    'Could not join: %s': 'No se pudo añadir: %s',
    'The server computed a different pairing code than this computer. Stop: nothing was added.':
        'El servidor calculó un código de vinculación distinto al de esta computadora. No siga: no se añadió nada.',
    'On the dashboard (Machines) the same code is shown. If it matches, tap "Same code: add it" (Face ID).':
        'El panel (Computadoras) muestra el mismo código. Si coincide, toque "Mismo código: añadir" (Face ID). Si es distinto, no lo apruebe.',
    '  (waiting: %s)': '  (esperando: %s)',
    'Declined on the dashboard. Nothing was added.': 'Rechazado en el panel. No se añadió nada.',
    'No approval in 15 minutes. Run the installer again.': 'Pasaron 15 minutos sin aprobación. Ejecute el instalador otra vez.',
    'Not added: %s': 'Sin añadir: %s',
    'Added as "%s" and paired with the vault. The browser worker connects by itself within a minute.':
        'Añadida como "%s" y vinculada con la bóveda. Se conecta sola en menos de un minuto.',
    'Review page: %s': 'Página para revisar: %s',
    'Export file found: %s': 'Archivo de exportación encontrado: %s',
    'Use it? [Y/n] ': '¿Usarlo? [S/n] ',
    'Drag the export file here (or type its path), then Enter: ': 'Arrastre aquí el archivo de exportación (o escriba su ruta) y pulse Intro: ',
    'Could not read the file: %s': 'No se pudo leer el archivo: %s',
    '%d logins in the file; %d can be imported, %d selected. Skipped: %s.': '%d cuentas en el archivo; %d se pueden importar, %d seleccionadas. Omitidas: %s.',
    'none': 'ninguna',
    '%d authenticator keys are in the file. They are not imported (PROCURATOR does not type authenticator codes yet).':
        'El archivo tiene %d claves de autenticador. No se importan (PROCURATOR todavía no escribe códigos de autenticador).',
    'Not imported: %s': 'Sin importar: %s',
    'Not imported: %s Choose another file.': 'Sin importar: %s Elija otro archivo.',
    'Stopped. Nothing was imported.': 'Detenido. No se importó nada.',
    'Cancelled. Nothing was imported.': 'Cancelado. No se importó nada.',
    'Declined on the dashboard. Nothing was imported.': 'Rechazado en el panel. No se importó nada.',
    'No approval arrived from the dashboard in 10 minutes. Nothing was sealed; run vault-import again.':
        'Pasaron 10 minutos sin aprobación desde el panel. No se selló nada; ejecute vault-import otra vez.',
    'No approval arrived from the dashboard in 10 minutes. Nothing was sealed; start the import again from the Vault page.':
        'Pasaron 10 minutos sin aprobación desde el panel. No se selló nada; empiece la importación otra vez desde la página Bóveda.',
    'Saved %s of %d logins in the vault.%s': 'Se guardaron %s de %d cuentas en la bóveda.%s',
    ' Not saved: ': ' Sin guardar: ',
    'Delete the export file now (it holds every password in plain text)? [Y/n] ': '¿Eliminar ahora el archivo de exportación (contiene todas las contraseñas a la vista)? [S/n] ',
    'Deleted. Also empty the Trash / Recycle Bin if you moved a copy there.': 'Eliminado. Vacíe también la Papelera si movió una copia allí.',
    'Deleted %s. Also empty the Trash / Recycle Bin if a copy is there.': 'Se eliminó %s. Vacíe también la Papelera si hay una copia allí.',
    'Could not delete it (%s). Delete it yourself.': 'No se pudo eliminar (%s). Elimínelo usted.',
    'Stopped: %s': 'Detenido: %s',
    '%d logins in the file · %d can be imported · %d authenticator keys (not imported)': '%d cuentas en el archivo · %d se pueden importar · %d claves de autenticador (no se importan)',
    'the export file': 'el archivo de exportación',
    'On your phone (dashboard › Vault) this computer shows the same code. If it does, tap Same code: approve. If it differs, do not approve.':
        'En su teléfono (panel › Bóveda) esta computadora muestra un código. Si es el mismo, toque Mismo código: aprobar. Si es distinto, no lo apruebe.',
    'Paired. This computer now accepts sign-in approvals only from your current passkeys. You can close this page.':
        'Vinculada. Esta computadora ahora acepta aprobaciones de inicio de sesión solo de sus llaves de acceso actuales. Puede cerrar esta página.',
    'No approval arrived in 3 minutes. Start the pairing again from the Vault page.': 'Pasaron 3 minutos sin aprobación. Empiece la vinculación otra vez desde la página Bóveda.',
    # vault_import.py: what it says while it works, why an entry is skipped, why a file is not taken
    'Import of %d login%s prepared (%s file). Code: %s': 'Importación preparada: %d cuenta%s (archivo %s). Código: %s',
    'On your phone, open the dashboard > Vault. If it shows the same code, tap Approve (Face ID).':
        'En su teléfono, abra el panel > Bóveda. Si muestra el mismo código, toque Mismo código: aprobar (Face ID).',
    'Sealed and sent. Waiting for the dashboard to save them (keep the Vault page open on your phone)…':
        'Selladas y enviadas. Falta que el panel las guarde (deje abierta la página Bóveda en su teléfono)…',
    'no web address': 'sin dirección web', 'app-only entry': 'solo para una aplicación', 'not https': 'sin https',
    'never-browsed site (bank, payments)': 'sitio que nunca se visita (banco, pagos)', 'no password': 'sin contraseña', 'already in the vault': 'ya está en la bóveda',
    'another login for this site': 'otra cuenta de este sitio', 'no usable web address': 'dirección web no válida',
    'The file is empty.': 'El archivo está vacío.',
    'This file is not an export PROCURATOR knows. Export as CSV from your password manager, or map the columns on the page.':
        'PROCURATOR no reconoce este archivo. Exporte como CSV desde su gestor de contraseñas.',
    'The file is larger than 25 MB.': 'El archivo pesa más de 25 MB.',
    'This zip file is not a 1Password export (.1pux).': 'Este archivo comprimido no es una exportación de 1Password (.1pux).',
    'The file is not text (UTF-8 or UTF-16).': 'El archivo no es de texto (UTF-8 o UTF-16).',
    'The file looks like JSON but is not valid JSON.': 'El archivo parece JSON, pero no es un JSON válido.',
    'That export is encrypted. Export it again without a password (unencrypted), and delete it after.':
        'Esa exportación está cifrada. Expórtela otra vez sin contraseña (sin cifrar) y elimínela después.',
    'This JSON file is not an export PROCURATOR knows.': 'PROCURATOR no reconoce este archivo JSON.',
    'Nothing is selected to import.': 'No hay nada seleccionado para importar.',
    'Two selected logins are for the same site; the vault keeps one login per site. Untick one.':
        'Dos cuentas seleccionadas son del mismo sitio; la bóveda guarda una por sitio. Desmarque una.',
    'No computer is paired with the vault.': 'No hay ninguna computadora vinculada con la bóveda.',
    'This computer is not paired with the vault. Run vault-pair first.': 'Esta computadora no está vinculada con la bóveda. Ejecute primero vault-pair.',
    'The server does not list this computer as paired. Open the dashboard Vault page once, or run vault-pair again.':
        'El servidor no tiene esta computadora como vinculada. Abra una vez la página Bóveda del panel o ejecute vault-pair otra vez.',
    'The dashboard approved a different import. Nothing was sealed.': 'El panel aprobó otra importación. No se selló nada.',
}
# The three local pages: each piece of text as it stands in the page, and the same in Spanish (page_words puts them in).
PAGE_ES = [
    ('<html lang="en">', '<html lang="es">'),
    ('<p class="k">On this computer</p>', '<p class="k">En esta computadora</p>'),
    ('<title>PROCURATOR: import passwords</title>', '<title>PROCURATOR: importar contraseñas</title>'),
    ('<h1>Import passwords into the PROCURATOR vault</h1>', '<h1>Importar contraseñas a la bóveda de PROCURATOR</h1>'),
    ('Read on this computer only. Passwords are not shown here and are not sent anywhere until you approve on your phone; then they are sent sealed.\nBanks, payment sites and entries without an https address are skipped.',
     'Se lee solo en esta computadora. Las contraseñas no se muestran aquí ni se envían hasta que usted apruebe en su teléfono; entonces se envían selladas.\nLos bancos, los sitios de pagos y las entradas sin dirección https se omiten.'),
    ('This page runs on this computer only. The export file is read here; passwords are never shown and leave this computer only sealed,\nafter you approve on your phone. Banks, payment sites and entries without an https address are skipped.',
     'Esta página funciona solo en esta computadora. El archivo de exportación se lee aquí; las contraseñas nunca se muestran y solo salen de esta computadora selladas,\ndespués de que usted apruebe en su teléfono. Los bancos, los sitios de pagos y las entradas sin dirección https se omiten.'),
    ('placeholder="Search sites"', 'placeholder="Buscar sitios"'),
    ('>Select all</a>', '>Marcar todo</a>'), ('>Select none</a>', '>Desmarcar todo</a>'),
    ('<th>Site</th><th>Address</th><th>User</th>', '<th>Sitio</th><th>Dirección</th><th>Usuario</th>'),
    ('>Ask my phone to approve</button>', '>Pedir la aprobación a mi teléfono</button>'), ('>Cancel</button>', '>Cancelar</button>'),
    ("' logins in the file · '", "' cuentas en el archivo · '"), ("' can be imported · '", "' se pueden importar · '"),
    ("' authenticator keys (not imported) · '", "' claves de autenticador (no se importan) · '"), ("' passkeys (not in password exports)'", "' llaves de acceso (no vienen en estos archivos)'"),
    ("?'yes':'no'", "?'sí':'no'"),
    ('<h1>Done here</h1><p>Go back to the terminal, then approve on your phone (dashboard › Vault).</p>', '<h1>Listo aquí</h1><p>Vuelva a la terminal y apruebe en su teléfono (panel › Bóveda).</p>'),
    ("/Code: ([A-Z0-9-]+)/,'Code: <span", "/C(?:ode|ódigo): ([A-Z0-9-]+)/,'Código: <span"),
    ('<h2>1. Your export file</h2><p>Export your passwords from Chrome, Apple Passwords, 1Password, Bitwarden or another password manager as a file, then choose it here.</p>',
     '<h2>1. Su archivo de exportación</h2><p>Exporte sus contraseñas a un archivo desde Chrome, Contraseñas de Apple, 1Password, Bitwarden u otro gestor de contraseñas y elíjalo aquí.</p>'),
    ('">Use \'+esc(f.name)', '">Usar \'+esc(f.name)'), ('>Read this file</button>', '>Leer este archivo</button>'),
    ('<h2>2. Choose what to import</h2>', '<h2>2. Elija qué importar</h2>'),
    ('<h2>3. Approve on your phone</h2><p>On your phone, open the dashboard › Vault. If it shows the same code as above, tap <b>Same code: approve</b> (Face ID). Keep this page open.</p>',
     '<h2>3. Apruebe en su teléfono</h2><p>En su teléfono, abra el panel › Bóveda. Si muestra el mismo código que aparece arriba, toque <b>Mismo código: aprobar</b> (Face ID). Deje abierta esta página.</p>'),
    ('<h2>Done</h2>', '<h2>Listo</h2>'),
    ('>Delete the export file now</button> <span class="s">It holds every password in plain text.</span>', '>Eliminar ahora el archivo de exportación</button> <span class="s">Contiene todas las contraseñas a la vista.</span>'),
    ("<b>Delete '+esc(j.name)+'</b> from your Downloads now, and empty the Trash / Recycle Bin: it holds every password in plain text.",
     "<b>Elimine '+esc(j.name)+'</b> de sus Descargas ahora y vacíe la Papelera: contiene todas las contraseñas a la vista."),
    ('You can close this page.', 'Puede cerrar esta página.'),
    ('Nothing more happens on this page. You can close it.', 'En esta página ya no pasa nada más. Puede cerrarla.'),
    ('<title>PROCURATOR: pair this computer with the vault</title>', '<title>PROCURATOR: vincular esta computadora con la bóveda</title>'),
    ('<h1>Pair this computer with the PROCURATOR vault</h1>', '<h1>Vincular esta computadora con la bóveda de PROCURATOR</h1>'),
    ("<p>Pairing code for <b>'", "<p>Código de vinculación de <b>'"),
]

def page_words(page):
    if spanish():
        for en, es in PAGE_ES:
            page = page.replace(en, es)
    return page

def flag_words(words):
    return {k: tr(v) for k, v in words.items()}

def cmd_vault_pair(ask=input, wait=time.sleep):
    """Pair this machine with the vault. Run it sitting at the machine, with the dashboard open on your phone."""
    c = load_config()
    m = vault_machine()
    if not m:
        print(tr('The vault cannot run here: ') + VAULT_WHY[0]); return 1
    import vault_machine as VM
    try:
        VM.crypto()
        first = relay(c, 'vpair', {})
        machine = first.get('machine')
        pub, fp = m.pair_offer(machine, first.get('owner'))
        relay(c, 'vpair', {'public_key': pub})
    except Exception as e:
        print(tr('Pairing could not start: %s') % e); return 1
    print(tr('This machine: %s') % machine)
    print(tr('Pairing code: %s') % VM.show(fp))
    print(tr('On your phone open the dashboard > Vault. It shows this machine as "waiting to pair" with a code.'))
    print(tr('If the two codes are the same, tap Approve there (Face ID). If they differ, stop: type no.'))
    if not says_yes(ask(tr('Same code, and approved on the phone? Type yes to finish: '))):
        print(tr('Stopped. Nothing was saved.')); return 1
    for _ in range(20):
        try:
            got = relay(c, 'vpaired', {})
        except Exception as e:
            print(tr('Could not reach the droplet: %s') % e); return 1
        if got.get('approval'):
            try:
                m.pair_finish(got['approval'])
            except Exception as e:
                print(tr('Not paired: %s') % e); return 1
            print(tr('Paired. This machine now accepts sign-in approvals only from your %d passkey(s).') % len(m.state()['passkeys']))
            print(tr('Nothing to restart: the running worker reads the pairing on the next sign-in.'))
            return 0
        wait(3)
    print(tr('No approval arrived from the dashboard. Approve on the phone, then run vault-pair again.')); return 1

# ---------------------------------------------------------------- 0.57.4 (worker 1.8.0): join by code
HOSTNAME = re.compile(r'^(?=.{4,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$')

def join_http(url, body=None, timeout=25):
    """HTTPS through curl (it uses the system's certificates on macOS, where a python.org Python may have none). Returns JSON."""
    cmd = ['curl', '-sS', '--max-time', str(timeout), '--proto', '=https', '-H', 'X-Procurator-Join: 1', '-w', '\n%{http_code}']
    if body is not None:
        cmd += ['-H', 'Content-Type: application/json', '--data-binary', '@-']
    r = subprocess.run(cmd + [url], input=json.dumps(body) if body is not None else None, capture_output=True, text=True, timeout=timeout + 5)
    if r.returncode != 0:
        raise RuntimeError('could not reach %s (%s)' % (urllib.parse.urlsplit(url).hostname, (r.stderr.strip() or 'curl failed')[:160]))
    text, _, code = r.stdout.rpartition('\n')
    try:
        out = json.loads(text or '{}')
    except ValueError:
        raise RuntimeError('the server answered HTTP %s, not PROCURATOR' % code)
    if not out.get('ok'):
        raise RuntimeError(out.get('error') or 'the server refused (HTTP %s)' % code)
    return out

JOIN_TRIES = 5
JOIN_CODE = re.compile(r'^[A-Za-z0-9]{4}(-?[A-Za-z0-9]{4}){1,3}$')

def join_line(line):
    """('host', 'code', '') of a pasted join line, or (None, None, what is wrong with it)."""
    parts = str(line or '').replace('https://', '').split()
    if not parts:
        return None, None, tr('Nothing was pasted.')
    host, code = parts[0].strip('/').lower(), ''.join(parts[1:])
    if len(parts) == 1 or not HOSTNAME.match(host):
        if JOIN_CODE.match(''.join(parts)) and '.' not in line:
            return None, None, tr('That is only the code. Copy the whole line: the server address, a space, then the code. It looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH')
        if len(parts) == 1 and HOSTNAME.match(host):
            return None, None, tr('That is only the server address. The code is missing after it. The line looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH')
        if len(parts) > 1:
            return None, None, tr('That server address does not look right: %s') % host[:80]
        return None, None, tr('That is not a join line. It looks like: 203-0-113-10.sslip.io K7Q4-9MZD-2WXH')
    return host, code, ''

def cmd_join(argv, ask=input, wait=time.sleep, http=join_http, timeout_s=900):
    """Add this computer to a PROCURATOR server with the join line from Dashboard > Machines > Add a computer. One approval on the
    phone adds this computer's browser key and pairs its vault; this computer checks that approval itself."""
    line = ' '.join(a for a in argv if not a.startswith('--')).strip()
    c = load_config()
    m = vault_machine()
    if not m:
        print(tr('The vault cannot run here: ') + VAULT_WHY[0]); return 1
    import vault_machine as VM
    relay_cmd = list(c.get('relay') or [])
    try:
        key = relay_cmd[relay_cmd.index('-i') + 1]
        pub = open(key + '.pub').read().split()
    except (ValueError, IndexError, OSError):
        print(tr('This computer has no browser key yet. Run its installer first.')); return 1
    want = os.environ.get('BROWSER_NAME') or c.get('name') or ('mac' if platform.system() == 'Darwin' else 'pc')
    # 1.9.3 (first tester install, Dec 22): the line was asked for once. With only the code typed, the installer printed two server
    # commands, "relay FAILED" and still "Finished". A line that does not work is now explained and asked for again, up to five times.
    o = None
    for left in range(JOIN_TRIES - 1, -1, -1):
        if not line:
            if ask is input and not sys.stdin.isatty():
                break
            try:
                line = ask(tr('Paste the join line from the dashboard (server address and code): ')).strip()
            except EOFError:
                break
        host, code, why = join_line(line)
        line = ''
        if not why:
            base = 'https://%s/assistant/dashboard' % host
            try:
                o = http(base + '/join', {'code': code, 'name': want, 'label': c.get('label') or want, 'ssh_key': ' '.join(pub[:2]),
                                          'platform': 'Mac' if platform.system() == 'Darwin' else 'Windows (WSL)'})
                break
            except RuntimeError as e:
                why = tr('Could not join: %s') % tr(str(e))
                left = 0 if 'Wait an hour' in str(e) else left
        print(why)
        if not left:
            break
    if not o:
        return 1
    try:
        machine = o['machine']
        vpub, fp = m.pair_offer(machine, {'origin': o['origin'], 'passkeys': o['passkeys']})
        v = http(base + '/join/%s/vault' % o['offer'], {'secret': o['secret'], 'vault_key': vpub})
    except (RuntimeError, KeyError, VM.VaultError) as e:
        print(tr('Could not join: %s') % e); return 1
    if v.get('code') != VM.show(fp):
        print(tr('The server computed a different pairing code than this computer. Stop: nothing was added.')); return 1
    print(tr('This computer: %s') % machine)
    print(tr('Pairing code: %s') % VM.show(fp))
    print(tr('On the dashboard (Machines) the same code is shown. If it matches, tap "Same code: add it" (Face ID).'))
    deadline, st = time.monotonic() + timeout_s, {}
    while time.monotonic() < deadline:
        try:
            st = http(base + '/join/%s/status?s=%s' % (o['offer'], urllib.parse.quote(o['secret'])))
        except RuntimeError as e:
            print(tr('  (waiting: %s)') % e)
        if st.get('state') in ('approved', 'declined'):
            break
        wait(3)
    if st.get('state') != 'approved':
        print(tr('Declined on the dashboard. Nothing was added.' if st.get('state') == 'declined' else 'No approval in 15 minutes. Run the installer again.')); return 1
    try:
        m.pair_finish(st['approval'])
    except VM.VaultError as e:
        print(tr('Not added: %s') % e); return 1
    kh = os.path.join(BASE, 'known_hosts')
    with open(kh + '.tmp', 'w') as f:
        f.write(''.join('%s %s\n' % (host, k) for k in o['ssh'].get('host_keys') or []))
    os.chmod(kh + '.tmp', 0o600); os.replace(kh + '.tmp', kh)
    pinned = bool(o['ssh'].get('host_keys'))
    new = []
    skip = False
    for i, a in enumerate(relay_cmd):
        if skip:
            skip = False; continue
        if a == '-o' and i + 1 < len(relay_cmd) and relay_cmd[i + 1].split('=')[0] in ('StrictHostKeyChecking', 'UserKnownHostsFile'):
            skip = True; continue
        new.append(a)
    target = '%s@%s' % (o['ssh'].get('user') or 'root', host)
    new = new[:-1] + ['-o', 'StrictHostKeyChecking=%s' % ('yes' if pinned else 'accept-new'), '-o', 'UserKnownHostsFile=%s' % kh, target]
    c['relay'], c['name'] = new, machine
    save_config(c)
    print(tr('Added as "%s" and paired with the vault. The browser worker connects by itself within a minute.') % machine)
    return 0

# ---------------------------------------------------------------- 0.57.4 (worker 1.8.0): vault-import
EXPORT_NAME = re.compile(r'(passw|export|bitwarden|1password|lastpass|dashlane|proton|nordpass|keeper|keepass|credential).*\.(csv|json|1pux)$', re.I)

def find_exports(now=time.time):
    """Password export files saved in the last two days in this user's Downloads (and Windows Downloads under WSL)."""
    dirs = [os.path.expanduser('~/Downloads')] + sorted(glob.glob('/mnt/c/Users/*/Downloads'))
    out = []
    for d in dirs:
        try:
            for n in os.listdir(d):
                p = os.path.join(d, n)
                if EXPORT_NAME.search(n) and os.path.isfile(p) and now() - os.path.getmtime(p) < 2 * 86400:
                    out.append(p)
        except OSError:
            continue
    return sorted(out, key=os.path.getmtime, reverse=True)

# 1.9.2: the two pages this program shows on this computer (password import, pairing) in PROCURATOR's look, the website's. Each page is
# whole in itself: it runs from this computer and loads nothing from elsewhere, so the logo is written into it (the outline of
# integrations/web/assets/procurator-mark.svg, redrawn with fewer points) and the fonts are the computer's own.
LOCAL_STYLE = """:root{color-scheme:dark}*{box-sizing:border-box}
body{margin:0;min-height:100vh;color:#EDEFF3;font:16px/1.55 Montserrat,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased;background:#0A0C12 radial-gradient(#1B2030 1px,transparent 1px) 0 0/28px 28px}
header{background:#0A0C12;border-bottom:1px solid #1A1F2C}header div{max-width:1200px;margin:0 auto;padding:0 32px;min-height:72px;display:flex;align-items:center;gap:12px}
header b{font-weight:600;letter-spacing:.1em}header svg{flex:none}main{max-width:860px;margin:0 auto;padding:7vh 20px 64px}
.k{font:500 12px/1 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.12em;text-transform:uppercase;color:#F1A429;margin:0 0 14px}
h1{font-size:34px;line-height:1.1;letter-spacing:-.03em;font-weight:600;margin:0 0 14px}h2{font-size:19px;letter-spacing:-.01em;font-weight:600;margin:0 0 10px}
#app,.card{background:#141824;border:1px solid #1F2534;border-radius:14px;padding:24px 26px;margin-top:24px}#app,.card{overflow-x:auto}#app:empty{display:none}#app>:last-child{margin-bottom:0}
table{border-collapse:collapse;width:100%;font-size:14.5px}th{font:500 11px/1.3 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.08em;text-transform:uppercase;color:#8B95A9}
td,th{border-bottom:1px solid #1F2534;padding:9px 8px;text-align:left;vertical-align:top}td{overflow-wrap:break-word}
.f{color:#F1A429;font-size:13px}.s{color:#C5CBD8;font-size:14px}a{color:#3BB8EE}
button{font:600 16px Montserrat,-apple-system,"Segoe UI",sans-serif;border:1px solid #F1A429;border-radius:10px;min-height:46px;padding:0 20px;background:#F1A429;color:#0A0C12;cursor:pointer;margin:4px 8px 4px 0}
button:hover{background:#F5B44A}button:disabled{opacity:.5}button.g{background:transparent;color:#EDEFF3;border-color:#2B3245}
.code{font:600 30px/1.2 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.06em;color:#F1A429}.box{background:#0A0C12;border:1px solid #2B3245;border-radius:10px;padding:14px 16px;margin:0 0 18px}
input[type=search]{font:inherit;padding:10px 12px;width:260px;border:1px solid #2B3245;border-radius:8px;background:#0A0C12;color:#EDEFF3}input[type=checkbox]{width:17px;height:17px;accent-color:#F1A429}
input[type=file]{font-size:14px;color:#C5CBD8}input[type=file]::file-selector-button{font:500 15px Montserrat,-apple-system,"Segoe UI",sans-serif;margin-right:12px;padding:10px 16px;border-radius:8px;border:1px solid #2B3245;background:transparent;color:#EDEFF3}
:focus-visible{outline:2px solid #F1A429;outline-offset:3px;border-radius:4px}"""
LOCAL_MARK = '''<svg class="mark" viewBox="0 0 761 761" width="36" height="36" aria-hidden="true"><path fill="#FFFFFF" fill-rule="evenodd" d="M232 739L232 664L253 684L508 684L684 510L684 484L738 432L739 533L532 740ZM169 678L142 652L142 275L279 138L482 138L620 275L620 370L566 421L565 299L459 193L302 193L197 299L196 706ZM95 605L23 533L23 229L230 22L532 22L739 228L739 258L684 310L684 252L508 77L253 77L78 252L78 510L106 539L107 542L106 614Z"/><path fill="#3BB8EE" fill-rule="evenodd" d="M232 740L232 664L253 684L509 684L684 510L684 484L739 432L739 533L532 740ZM536 735L739 533L738 432L684 484L684 510L508 684L253 684L232 664L232 739L532 740ZM169 679L142 651L142 274L279 138L483 138L620 275L620 370L565 422L565 299L459 193L303 193L197 298L197 705L196 705ZM197 502L197 299L302 193L459 193L565 299L566 421L620 370L620 275L482 138L279 138L142 275L142 652L196 706ZM268 624L300 457L284 438L276 425L269 409L264 391L263 376L264 352L269 333L273 321L285 300L301 282L320 268L339 259L364 253L389 252L408 255L429 262L451 275L464 286L473 296L482 308L490 322L497 348L499 359L499 381L493 409L482 432L462 457L495 624ZM95 605L23 532L22 229L230 22L532 22L738 227L739 258L684 311L683 252L508 78L253 78L78 252L78 510L107 539L106 615ZM106 614L106 539L78 510L78 252L253 77L508 77L684 252L684 310L739 258L739 228L532 22L230 22L23 229L23 533L99 608ZM429 569L404 431L419 422L425 416L432 407L438 398L444 376L444 366L442 352L437 340L430 330L420 321L412 315L401 310L388 307L366 309L349 315L334 327L323 346L318 362L319 384L326 402L333 412L339 418L358 431L332 568Z"/><path fill="#F1A429" fill-rule="evenodd" d="M563 546L493 477L509 457L523 432L565 471L739 308L739 382L566 547Z"/></svg>'''
LOCAL_TOP = '<header><div>' + LOCAL_MARK + '<b>PROCURATOR</b></div></header><main><p class="k">On this computer</p>'

REVIEW_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROCURATOR: import passwords</title><style>__STYLE__</style></head><body>__TOP__<h1>Import passwords into the PROCURATOR vault</h1>
<p class="s">Read on this computer only. Passwords are not shown here and are not sent anywhere until you approve on your phone; then they are sent sealed.
Banks, payment sites and entries without an https address are skipped.</p><div class="card"><p id="sum" style="margin-top:0"></p>
<p><input type="search" id="q" placeholder="Search sites"> <a href="#" id="all">Select all</a> · <a href="#" id="none">Select none</a></p>
<table><thead><tr><th></th><th>Site</th><th>Address</th><th>User</th><th></th></tr></thead><tbody id="rows"></tbody></table>
<p><button id="go">Ask my phone to approve</button> <button id="stop" class="g">Cancel</button></p><p id="msg" class="s"></p></div></main>
<script>const D=__DATA__;const T=__TOKEN__;const tb=document.getElementById('rows');
document.getElementById('sum').textContent=D.summary.total+' logins in the file · '+D.summary.importable+' can be imported · '+D.summary.authenticator_keys+' authenticator keys (not imported) · '+D.summary.passkeys+' passkeys (not in password exports)';
for(const r of D.rows){const tr=document.createElement('tr');tr.dataset.k=(r.site+' '+r.host+' '+r.label).toLowerCase();
 tr.innerHTML='<td><input type="checkbox" '+(r.importable?'':'disabled ')+(r.default?'checked ':'')+'data-n="'+r.n+'"></td><td></td><td class="s"></td><td class="s"></td><td class="f"></td>';
 tr.children[1].textContent=r.site||'—';tr.children[2].textContent=r.host||'';tr.children[3].textContent=r.user?'yes':'no';tr.children[4].textContent=r.flags.map(f=>D.words[f]).join(', ');tb.appendChild(tr);}
document.getElementById('q').oninput=e=>{const q=e.target.value.toLowerCase();for(const tr of tb.children)tr.hidden=q&&!tr.dataset.k.includes(q);};
const pick=v=>e=>{e.preventDefault();for(const c of tb.querySelectorAll('input:not([disabled])'))if(!c.closest('tr').hidden)c.checked=v;};
document.getElementById('all').onclick=pick(true);document.getElementById('none').onclick=pick(false);
const send=async body=>{await fetch('/'+T+'/choose',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});document.querySelector('main').innerHTML='<p class="k">On this computer</p><h1>Done here</h1><p>Go back to the terminal, then approve on your phone (dashboard › Vault).</p>';};
document.getElementById('go').onclick=()=>send({chosen:[...tb.querySelectorAll('input:checked')].map(c=>+c.dataset.n)});
document.getElementById('stop').onclick=()=>send({chosen:null});</script></body></html>"""

def review_in_browser(rows, summary, words, opener=None, timeout=900):
    """A page on 127.0.0.1 (this computer only, one random token) to tick what to import. Returns row numbers, or None."""
    import http.server, secrets as _s, threading as _t, webbrowser
    token, box = _s.token_urlsafe(24), {}
    page = page_words(REVIEW_PAGE.replace('__TOP__', LOCAL_TOP)).replace('__STYLE__', LOCAL_STYLE).replace('__DATA__', json.dumps({'rows': [{k: r[k] for k in ('n', 'site', 'host', 'label', 'user', 'flags', 'importable', 'default')} for r in rows],
                                                        'summary': summary, 'words': words}).replace('</', '<\\/')).replace('__TOKEN__', json.dumps(token))
    done = _t.Event()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path != '/' + token:
                self.send_response(404); self.end_headers(); return
            b = page.encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_POST(self):
            if self.path != '/%s/choose' % token or done.is_set():
                self.send_response(404); self.end_headers(); return
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 200000)))
                ch = d.get('chosen')
                box['chosen'] = None if ch is None else [int(n) for n in ch][:5000]
            except (ValueError, TypeError):
                self.send_response(400); self.end_headers(); return
            self.send_response(204); self.end_headers(); done.set()
    srv = http.server.HTTPServer((local_page_host(), 0), H)      # 1.8.1: under WSL, this Ubuntu's address (1.7.28 closed localhost)
    _t.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://%s:%d/%s' % (srv.server_address[0], srv.server_address[1], token)
    print(tr('Review page: %s') % url)
    try:
        (opener or (lambda u: subprocess.run(['cmd.exe', '/c', 'start', '', u], capture_output=True) if os.path.exists('/mnt/c/Windows') else webbrowser.open(u)))(url)
    except Exception:
        pass
    done.wait(timeout)
    srv.shutdown()
    return box.get('chosen') if done.is_set() else None

def cmd_vault_import(argv, ask=input):
    """Import passwords from an export file into the vault (sealed here for every paired computer, after one passkey approval)."""
    c = load_config()
    m = vault_machine()
    if not m:
        print(tr('The vault cannot run here: ') + VAULT_WHY[0]); return 1
    import vault_import as VI
    VI.TR = tr
    args = [a for a in argv if not a.startswith('--')]
    path = args[0] if args else None
    if not path:
        found = find_exports()
        if found:
            print(tr('Export file found: %s') % found[0])
            path = found[0] if says_yes(ask(tr('Use it? [Y/n] ')), default=True) else None
        if not path:
            path = ask(tr('Drag the export file here (or type its path), then Enter: ')).strip().strip("'").strip('"')
    path = os.path.expanduser(path or '')
    try:
        with open(path, 'rb') as fh:
            data = fh.read(VI.MAX_FILE + 1)
    except OSError as e:
        print(tr('Could not read the file: %s') % e); return 1

    def choose(rows, summ):
        print(tr('%d logins in the file; %d can be imported, %d selected. Skipped: %s.') % (summ['total'], summ['importable'], summ['selected'],
              ', '.join('%d %s' % (summ[k], tr(VI.FLAG_WORDS[k])) for k in VI.FLAG_WORDS if summ.get(k)) or tr('none')))
        if summ['authenticator_keys']:
            print(tr('%d authenticator keys are in the file. They are not imported (PROCURATOR does not type authenticator codes yet).') % summ['authenticator_keys'])
        if '--yes' in argv:
            return [r['n'] for r in rows if r['default']]
        return review_in_browser(rows, summ, flag_words(VI.FLAG_WORDS))
    try:
        out = VI.run_import(m, lambda cmd, d: relay(c, cmd, d), data, never=never_host, choose=choose)
    except (VI.ImportError_, ValueError) as e:
        print(tr('Not imported: %s') % tr(str(e))); return 1
    finally:
        data = None
    if out.get('stopped'):
        print(tr('Stopped. Nothing was imported.')); return 1
    if out.get('declined'):
        print(tr('Declined on the dashboard. Nothing was imported.')); return 1
    if not out.get('ok'):
        print(tr('No approval arrived from the dashboard in 10 minutes. Nothing was sealed; run vault-import again.')); return 1
    s = out.get('saved') or {}
    print(tr('Saved %s of %d logins in the vault.%s') % (s.get('saved', '?'), out['sent'], (tr(' Not saved: ') + '; '.join(s.get('errors') or [])) if s.get('errors') else ''))
    if says_yes(ask(tr('Delete the export file now (it holds every password in plain text)? [Y/n] ')), default=True):
        try:
            os.remove(path)
            print(tr('Deleted. Also empty the Trash / Recycle Bin if you moved a copy there.'))
        except OSError as e:
            print(tr('Could not delete it (%s). Delete it yourself.') % e)
    return 0

# ---------------------------------------------------------------- 1.8.1 (web 0.57.5): import and pairing started from the dashboard
def local_page_host():
    """Where a page on this computer listens: 127.0.0.1, or under WSL this Ubuntu's own address, because 1.7.28 turned off Windows'
    localhost pass-through to this Ubuntu (Windows' browser could not open a 127.0.0.1 page here). The token in the address
    is what admits a visitor."""
    if not os.path.exists('/mnt/c/Windows'):
        return '127.0.0.1'
    try:
        ips = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5).stdout.split()
    except Exception:
        ips = []
    v4 = [i for i in ips if re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', i) and not i.startswith('127.')]
    return v4[0] if v4 else '127.0.0.1'

def open_local(url):
    """Open a page of this computer in its own browser (the person's everyday one, not the assistant's Chrome profiles)."""
    try:
        if os.path.exists('/mnt/c/Windows'):
            subprocess.run(['cmd.exe', '/c', 'start', '', url], capture_output=True, timeout=20)
        elif sys.platform == 'darwin':
            subprocess.run(['open', url], capture_output=True, timeout=20)
        else:
            import webbrowser
            webbrowser.open(url)
    except Exception as e:
        log('could not open the local page: %s' % e)

IMPORT_PAGE2 = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROCURATOR: import passwords</title><style>__STYLE__</style></head><body>__TOP__<h1>Import passwords into the PROCURATOR vault</h1>
<p class="s">This page runs on this computer only. The export file is read here; passwords are never shown and leave this computer only sealed,
after you approve on your phone. Banks, payment sites and entries without an https address are skipped.</p><div id="app"></div></main>
<script>const T=__TOKEN__,W=__WORDS__;const app=document.getElementById('app');let last='',busy=false;
const post=(p,b,h)=>fetch('/'+T+p,{method:'POST',headers:h||{'Content-Type':'application/json'},body:b});
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function tick(){let j;try{j=await (await fetch('/'+T+'/state',{cache:'no-store'})).json();}catch(e){setTimeout(tick,3000);return;}
 const key=j.state+'|'+j.msgs.join('|')+'|'+(j.rows?j.rows.length:0);if(key!==last&&!busy){last=key;draw(j);}if(!['done','stopped','closed'].includes(j.state))setTimeout(tick,1500);}
function draw(j){let h='';
 if(j.msgs.length)h+='<div class="box">'+j.msgs.map(m=>'<div>'+esc(m).replace(/Code: ([A-Z0-9-]+)/,'Code: <span class="code">$1</span>')+'</div>').join('')+'</div>';
 if(j.state==='pick'){h+='<h2>1. Your export file</h2><p>Export your passwords from Chrome, Apple Passwords, 1Password, Bitwarden or another password manager as a file, then choose it here.</p>';
  for(const f of j.found)h+='<p><button data-use="'+f.n+'">Use '+esc(f.name)+'</button> <span class="s">'+esc(f.when)+'</span></p>';
  h+='<p><input type="file" id="file" accept=".csv,.json,.1pux,text/csv,application/json"> <button id="up">Read this file</button></p>';}
 if(j.state==='review'){h+='<h2>2. Choose what to import</h2><p>'+esc(j.summary)+'</p><p><input type="search" id="q" placeholder="Search sites"> <a href="#" id="all">Select all</a> · <a href="#" id="none">Select none</a></p>'+
  '<table><thead><tr><th></th><th>Site</th><th>Address</th><th>User</th><th></th></tr></thead><tbody id="rows">'+j.rows.map(r=>'<tr data-k="'+esc((r.site+' '+r.host+' '+r.label).toLowerCase())+'"><td><input type="checkbox" '+(r.importable?'':'disabled ')+(r.default?'checked ':'')+'data-n="'+r.n+'"></td><td>'+esc(r.site||'-')+'</td><td class="s">'+esc(r.host||'')+'</td><td class="s">'+(r.user?'yes':'no')+'</td><td class="f">'+esc(r.flags.map(f=>W[f]).join(', '))+'</td></tr>').join('')+
  '</tbody></table><p><button id="go">Ask my phone to approve</button> <button class="g" id="stop">Cancel</button></p>';}
 if(j.state==='approve')h+='<h2>3. Approve on your phone</h2><p>On your phone, open the dashboard › Vault. If it shows the same code as above, tap <b>Same code: approve</b> (Face ID). Keep this page open.</p>';
 if(j.state==='done'){h+='<h2>Done</h2>';if(j.can_delete)h+='<p><button id="del">Delete the export file now</button> <span class="s">It holds every password in plain text.</span></p>';
  else if(j.name)h+='<p><b>Delete '+esc(j.name)+'</b> from your Downloads now, and empty the Trash / Recycle Bin: it holds every password in plain text.</p>';h+='<p class="s">You can close this page.</p>';}
 if(j.state==='stopped'||j.state==='closed')h+='<p>Nothing more happens on this page. You can close it.</p>';
 app.innerHTML=h;
 for(const b of app.querySelectorAll('[data-use]'))b.onclick=async()=>{busy=true;await post('/use',JSON.stringify({n:+b.dataset.use}));busy=false;last='';tick();};
 const up=document.getElementById('up');if(up)up.onclick=async()=>{const f=document.getElementById('file').files[0];if(!f)return;busy=true;up.disabled=true;
  await post('/upload',await f.arrayBuffer(),{'Content-Type':'application/octet-stream','X-Name':encodeURIComponent(f.name)});busy=false;last='';tick();};
 const tb=document.getElementById('rows');if(tb){document.getElementById('q').oninput=e=>{const q=e.target.value.toLowerCase();for(const tr of tb.children)tr.hidden=q&&!tr.dataset.k.includes(q);};
  const pick=v=>e=>{e.preventDefault();for(const c of tb.querySelectorAll('input:not([disabled])'))if(!c.closest('tr').hidden)c.checked=v;};
  document.getElementById('all').onclick=pick(true);document.getElementById('none').onclick=pick(false);
  document.getElementById('go').onclick=async()=>{await post('/choose',JSON.stringify({chosen:[...tb.querySelectorAll('input:checked')].map(c=>+c.dataset.n)}));last='';tick();};
  document.getElementById('stop').onclick=async()=>{await post('/choose',JSON.stringify({chosen:null}));last='';tick();};}
 const del=document.getElementById('del');if(del)del.onclick=async()=>{await post('/delete','{}');last='';tick();};}
tick();</script></body></html>"""

class LocalPage:
    """A page on this computer for one task (import, pairing): one random token in its address, closed when the task ends."""
    def __init__(self, routes, page, host=None):
        import http.server, secrets as _s
        self.token, self.routes, self.page = _s.token_urlsafe(24), routes, page
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body=b'', ctype='application/json'):
                self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
                self.send_header('Referrer-Policy', 'no-referrer'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

            def route(self, method):
                pre = '/' + me.token
                if self.path == pre and method == 'GET':
                    return self.reply(200, me.page.replace('__TOKEN__', json.dumps(me.token)).encode(), 'text/html; charset=utf-8')
                if not self.path.startswith(pre + '/'):
                    return self.reply(404)
                fn = me.routes.get((method, self.path[len(pre):]))
                if not fn:
                    return self.reply(404)
                n = int(self.headers.get('Content-Length') or 0)
                if n > 26 * 1024 * 1024:
                    return self.reply(413)
                try:
                    out = fn(self.rfile.read(n) if n else b'', self.headers)
                except Exception as e:
                    out = {'ok': False, 'error': str(e)[:200]}
                self.reply(200, json.dumps(out).encode())

            def do_GET(self):
                self.route('GET')

            def do_POST(self):
                self.route('POST')
        self.srv = http.server.ThreadingHTTPServer((host or local_page_host(), 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = 'http://%s:%d/%s' % (self.srv.server_address[0], self.srv.server_address[1], self.token)

    def close(self):
        try:
            self.srv.shutdown(); self.srv.server_close()
        except Exception:
            pass

class ImportSession:
    """1.8.1: a password import the owner started from the dashboard's Vault page. A page opens on this computer: choose the export
    file (or one found in Downloads), tick the logins, approve on the phone. Same import as vault-import (vault_import.run_import);
    nothing is typed in a terminal."""
    def __init__(self, m, relay_call, finder=None, opener=open_local, host=None, timeout=1800, run=None, now=time.time):
        import vault_import as VI
        VI.TR = tr
        self.VI, self.m, self.relay_call, self.now = VI, m, relay_call, now
        self.found = (finder or find_exports)()[:5]
        self.state, self.msgs, self.rows, self.summ, self.result = 'pick', [], None, None, None
        self.data, self.name, self.path, self.chosen = None, None, None, None
        self.data_ev, self.choose_ev, self.ended = threading.Event(), threading.Event(), threading.Event()
        self.deadline, self.run = now() + timeout, run or VI.run_import
        page = page_words(IMPORT_PAGE2.replace('__TOP__', LOCAL_TOP)).replace('__STYLE__', LOCAL_STYLE).replace('__WORDS__', json.dumps(flag_words(VI.FLAG_WORDS)))
        self.page = LocalPage({('GET', '/state'): self.view, ('POST', '/use'): self.use, ('POST', '/upload'): self.upload,
                               ('POST', '/choose'): self.choose_post, ('POST', '/delete'): self.delete}, page, host=host)
        self.url, self.opener = self.page.url, opener

    def alive(self):
        return not self.ended.is_set() and self.now() < self.deadline

    def say(self, line):
        self.msgs.append(str(line)[:300]); del self.msgs[:-10]

    def view(self, body, headers):
        out = {'state': self.state, 'msgs': self.msgs, 'name': self.name, 'can_delete': bool(self.path and self.state == 'done' and os.path.exists(self.path)),
               'found': [{'n': i, 'name': os.path.basename(p), 'when': time.strftime('%b %d %H:%M', time.localtime(os.path.getmtime(p)))}
                         for i, p in enumerate(self.found) if os.path.exists(p)] if self.state == 'pick' else []}
        if self.state == 'review' and self.rows is not None:
            s = self.summ
            out['rows'] = [{k: r[k] for k in ('n', 'site', 'host', 'label', 'user', 'flags', 'importable', 'default')} for r in self.rows]
            out['summary'] = tr('%d logins in the file · %d can be imported · %d authenticator keys (not imported)') % (s['total'], s['importable'], s['authenticator_keys'])
        return out

    def _take(self, data, name, path=None):
        if self.state != 'pick':
            return {'ok': False, 'error': 'not choosing a file now'}
        if not data or len(data) > self.VI.MAX_FILE:
            return {'ok': False, 'error': 'that file is empty or too large'}
        self.data, self.name, self.path = data, name, path
        self.state = 'reading'; self.data_ev.set()
        return {'ok': True}

    def use(self, body, headers):
        try:
            n = int(json.loads(body or b'{}').get('n'))
            p = self.found[n]
        except (ValueError, TypeError, IndexError, AttributeError):
            return {'ok': False, 'error': 'no such file'}
        with open(p, 'rb') as fh:
            return self._take(fh.read(self.VI.MAX_FILE + 1), os.path.basename(p), p)

    def upload(self, body, headers):
        name = urllib.parse.unquote(str(headers.get('X-Name') or tr('the export file')))[:120]
        return self._take(body, os.path.basename(name))

    def choose(self, rows, summ):
        self.rows, self.summ, self.chosen = rows, summ, None
        self.choose_ev.clear(); self.state = 'review'
        if not self.choose_ev.wait(max(1, self.deadline - self.now())):
            return None
        self.rows = None
        if self.chosen is not None:
            self.state = 'approve'
        return self.chosen

    def choose_post(self, body, headers):
        if self.state != 'review':
            return {'ok': False}
        try:
            ch = json.loads(body or b'{}').get('chosen')
            self.chosen = None if ch is None else [int(n) for n in ch][:5000]
        except (ValueError, TypeError, AttributeError):
            return {'ok': False}
        self.choose_ev.set()
        return {'ok': True}

    def delete(self, body, headers):
        if self.state != 'done' or not self.path:
            return {'ok': False}
        try:
            os.remove(self.path)
            self.say(tr('Deleted %s. Also empty the Trash / Recycle Bin if a copy is there.') % self.name)
        except OSError as e:
            self.say(tr('Could not delete it (%s). Delete it yourself.') % e)
        self.path = None
        return {'ok': True}

    def work(self):
        VI = self.VI
        try:
            while self.alive() and self.state not in ('done', 'stopped'):
                if not self.data_ev.wait(5):
                    continue
                self.data_ev.clear()
                data, self.data = self.data, None
                try:
                    out = self.run(self.m, self.relay_call, data, never=never_host, choose=self.choose, say=self.say)
                except (VI.ImportError_, ValueError) as e:
                    self.say(tr('Not imported: %s Choose another file.') % tr(str(e))); self.state = 'pick'; continue
                finally:
                    data = None
                if out.get('stopped'):
                    self.say(tr('Cancelled. Nothing was imported.')); self.state = 'stopped'
                elif out.get('declined'):
                    self.say(tr('Declined on the dashboard. Nothing was imported.')); self.state = 'stopped'
                elif not out.get('ok'):
                    self.say(tr('No approval arrived from the dashboard in 10 minutes. Nothing was sealed; start the import again from the Vault page.')); self.state = 'stopped'
                else:
                    s = out.get('saved') or {}
                    self.say(tr('Saved %s of %d logins in the vault.%s') % (s.get('saved', '?'), out['sent'], (tr(' Not saved: ') + '; '.join(s.get('errors') or [])) if s.get('errors') else ''))
                    self.state = 'done'
                log('vault import from the dashboard: %s' % self.state)
        except Exception as e:
            log('vault import from the dashboard failed: %s' % e); self.say(tr('Stopped: %s') % str(e)[:200]); self.state = 'stopped'
        finally:
            if self.state not in ('done', 'stopped'):
                self.state = 'closed'
            self.ended.set()
            t = threading.Timer(600, self.page.close); t.daemon = True; t.start()   # the page still shows the result (and Delete) for 10 minutes

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()
        self.opener(self.url)
        return self

PAIR_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROCURATOR: pair this computer with the vault</title><style>__STYLE__</style></head><body>__TOP__<h1>Pair this computer with the PROCURATOR vault</h1>
<div id="app"></div></main><script>const T=__TOKEN__;const app=document.getElementById('app');
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function tick(){let j;try{j=await (await fetch('/'+T+'/state',{cache:'no-store'})).json();}catch(e){setTimeout(tick,3000);return;}
 app.innerHTML=(j.code?'<p>Pairing code for <b>'+esc(j.machine)+'</b>:</p><p class="code">'+esc(j.code)+'</p>':'')+'<p>'+esc(j.message)+'</p>';
 if(j.state==='waiting')setTimeout(tick,2000);}
tick();</script></body></html>"""

class PairSession:
    """1.8.1: pairing (again) started from the dashboard's Vault page, for a computer that is online but not paired, or whose owner
    passkeys changed. The pairing code shows on a page here, so the owner still compares it at the computer before approving."""
    def __init__(self, m, relay_call, opener=open_local, host=None, wait=time.sleep, tries=60):
        import vault_machine as VM
        VM.crypto()
        self.m, self.relay_call, self.wait, self.tries = m, relay_call, wait, tries
        first = relay_call('vpair', {})
        self.machine = first.get('machine')
        pub, fp = m.pair_offer(self.machine, first.get('owner'))
        relay_call('vpair', {'public_key': pub})
        self.code, self.state = VM.show(fp), 'waiting'
        self.message = tr('On your phone (dashboard › Vault) this computer shows the same code. If it does, tap Same code: approve. If it differs, do not approve.')
        self.page = LocalPage({('GET', '/state'): lambda b, h: {'state': self.state, 'code': self.code, 'machine': self.machine, 'message': self.message}},
                              page_words(PAIR_PAGE.replace('__TOP__', LOCAL_TOP)).replace('__STYLE__', LOCAL_STYLE), host=host)
        self.url, self.opener, self.ended = self.page.url, opener, threading.Event()

    def alive(self):
        return not self.ended.is_set()

    def work(self):
        try:
            for _ in range(self.tries):
                got = self.relay_call('vpaired', {})
                if got.get('approval'):
                    self.m.pair_finish(got['approval'])
                    self.state, self.message = 'done', tr('Paired. This computer now accepts sign-in approvals only from your current passkeys. You can close this page.')
                    log('vault paired from the dashboard'); return
                self.wait(3)
            self.state, self.message = 'stopped', tr('No approval arrived in 3 minutes. Start the pairing again from the Vault page.')
        except Exception as e:
            self.state, self.message = 'stopped', tr('Not paired: %s') % str(e)[:200]
            log('vault pairing from the dashboard failed: %s' % e)
        finally:
            self.ended.set(); t = threading.Timer(300, self.page.close); t.daemon = True; t.start()

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()
        self.opener(self.url)
        return self

LOCAL_TASKS = {}

# ---------------------------------------------------------------- 1.4.0: vault-passkey
def run_vault_driver(cfg, connect_url, op, payload, timeout=75):
    """The installed vault driver against a Chrome at connect_url. Used by vault-passkey (the worker uses Worker.vault_driver)."""
    path = cfg.get('vault_driver') or os.path.join(os.path.dirname(cfg.get('runner') or BASE), 'vault_driver.cjs')
    env = dict(os.environ, PROCURATOR_PLAYWRIGHT_PATH=cfg['playwright'])
    r = subprocess.run([cfg['node'], path], input=json.dumps({'op': op, 'connectUrl': connect_url, **payload}), capture_output=True, text=True, timeout=timeout, env=env)
    try:
        return json.loads((r.stdout.strip().splitlines() or ['{}'])[-1])
    except ValueError:
        return {'ok': False, 'reason': 'driver_error'}

def enroll_browser(cfg, url):
    """A visible Chrome with a fresh, throw-away profile, for adding a site passkey. Returns (connect URL, stop)."""
    import tempfile
    os.makedirs(os.path.join(BASE, 'vault'), mode=0o700, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='passkey-', dir=os.path.join(BASE, 'vault'))
    with socket.socket() as sk:
        sk.bind(('127.0.0.1', 0)); port = sk.getsockname()[1]
    proc = subprocess.Popen([cfg['chrome'], '--user-data-dir=' + tmp, '--remote-debugging-port=%d' % port, '--remote-debugging-address=127.0.0.1',
                             '--no-first-run', '--no-default-browser-check', '--window-size=1200,900', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        with socket.socket() as sk:
            if sk.connect_ex(('127.0.0.1', port)) == 0:
                break
        time.sleep(0.25)
    def stop():
        try:
            proc.terminate(); proc.wait(10)
        except Exception:
            try: proc.kill()
            except Exception: pass
        shutil.rmtree(tmp, ignore_errors=True)          # the site sign-in made in it goes too
    return 'http://127.0.0.1:%d' % port, stop

PK_ADD_WAIT_S = 180

def cmd_vault_passkey(argv, ask=input, wait=time.sleep):
    """vault-passkey add NAME ADDRESS [--label L] [--user U] | list | remove NAME. Run at the machine."""
    m = vault_machine()
    if not m:
        print('The vault cannot run here: ' + VAULT_WHY[0]); return 1
    import vault_machine as VM
    sub = argv[0] if argv else ''
    if sub == 'list':
        sp = m.site_passkeys()
        if not sp:
            print('No site passkeys on this machine yet. Add one: vault-passkey add NAME SIGN-IN-ADDRESS'); return 0
        for e, r in sorted(sp.items(), key=lambda x: x[1].get('site', '')):
            print('  %-14s %-24s %-22s %s%s' % (r.get('site'), r.get('label'), r.get('rp_id'), 'listed in the vault' if r.get('confirmed') else 'NOT confirmed (unused)',
                                                 ' · types %s first' % r['user_id'] if r.get('user_id') else ''))
        return 0
    if sub == 'remove' and len(argv) == 2:
        gone = [e for e, r in m.site_passkeys().items() if r.get('site') == argv[1].lower()]
        for e in gone:
            m.passkey_forget(e)
        if not gone:
            print('No site passkey named %s on this machine.' % argv[1]); return 1
        print('Deleted the %s passkey from this machine. Also: remove it on the dashboard (Vault), and delete the passkey named for PROCURATOR in the site\'s security settings.' % argv[1])
        return 0
    if sub != 'add' or len(argv) < 3:
        print('Use: vault-passkey add NAME SIGN-IN-ADDRESS [--label "Uber Eats"] [--user EMAIL]  |  vault-passkey list  |  vault-passkey remove NAME'); return 2
    site, url, opts, rest = argv[1].lower(), argv[2], {}, argv[3:]
    while rest:
        if rest[0] in ('--label', '--user') and len(rest) > 1:
            opts[rest[0][2:]] = rest[1]; rest = rest[2:]
        else:
            print('Unknown option: %s' % rest[0]); return 2
    if not VM.SITE.match(site):
        print('NAME must be a short name: letters, digits and hyphens (for example: ubereats).'); return 2
    if not re.match(r'^https://[^\s/]+', url) and VM.origin_of(url) not in VM.test_origins():
        print('SIGN-IN-ADDRESS must start with https:// (the page where you sign in to the site).'); return 2
    try:
        VM.crypto()
    except Exception as e:
        print(e); return 1
    if not m.paired():
        print('Pair this machine first: python3 %s vault-pair' % os.path.abspath(__file__)); return 1
    c = load_config()
    connect, stop = enroll_browser(c, url)
    entry = None
    try:
        print('A Chrome window opened on %s (a fresh one, only for this; it is deleted afterwards).' % url)
        print('1. Sign in there yourself, the way you usually do (for example: "Use a passkey", scan the QR code with your phone).')
        print('   If the site asks you to verify again later, use the e-mail or text code, not a passkey.')
        print('2. Go to the site\'s security or account page where "Create a passkey" / "Add a passkey" is (do not click it yet).')
        if ask('Press Enter when you are on that page (or type q to stop): ').strip().lower() == 'q':
            print('Stopped. Nothing was saved.'); return 1
        print('3. Now click "Create a passkey" on the site. Waiting up to 5 minutes...')
        out = run_vault_driver(c, connect, 'pk_capture', {'wait_s': 300}, timeout=340)
        if not out.get('ok'):
            print('No passkey was made (%s). Nothing was saved.' % str(out.get('reason') or 'unknown').replace('_', ' ')); return 1
        try:
            entry, record = m.passkey_store(site, opts.get('label') or site, url, out.get('credential'), out.get('origin'), opts.get('user', ''))
        except VM.VaultError as e:
            print('Not kept: %s' % e)
            print('Delete the passkey the site just made (its security page lists it).'); return 1
        finally:
            out = None
        rec = json.loads(record)
        code = VM.show(VM.sha(record))
        try:
            relay(c, 'vpasskey', {'record': record})
        except Exception as e:
            m.passkey_forget(entry)
            print('Could not reach the droplet (%s). Nothing was kept; delete the passkey the site just made.' % e); return 1
        print('Made a passkey for %s (%s) and kept it on this machine only.' % (rec['label'], rec['rp_id']))
        print('Code: %s' % code)
        print('On your phone open the dashboard > Vault: "New passkey login" shows the same code. Tap Approve (Face ID). Waiting up to 3 minutes...')
        for _ in range(PK_ADD_WAIT_S // 3):
            got = relay(c, 'vpasskeyed', {}).get('approval') or {}
            if got.get('record') == VM.sha(record) and got.get('declined'):
                m.passkey_forget(entry)
                print('Declined on the phone. Deleted here; also delete the passkey the site just made.'); return 1
            if got.get('record') == VM.sha(record):
                try:
                    m.passkey_confirm(entry, got)
                except VM.VaultError as e:
                    m.passkey_forget(entry)
                    print('Not listed: %s. Deleted here; also delete the passkey the site just made.' % e); return 1
                print('Done. The assistant can now sign in to %s on this machine with it; you approve each sign-in with Face ID.' % rec['label'])
                print('On the site, rename the new passkey to "PROCURATOR %s" if it lets you, so you can tell it apart.' % (c.get('label') or 'Mac'))
                return 0
            wait(3)
        m.passkey_forget(entry)
        print('No approval came from the phone. Deleted here; delete the passkey the site just made, then run this again.'); return 1
    finally:
        stop()

OWNER_CHROME_SAYS = (
    'In this profile Chrome itself may be signed in to your Google account, and Chrome\'s own password manager and passkeys',
    '(Google Password Manager) work on the pages PROCURATOR opens there. Know what changes:',
    '  1. Chrome fills a saved password by itself. There is NO approval on your phone for that sign-in.',
    '  2. Every login saved in that Google account can be used by the browser the assistant works in (the never-list still',
    '     keeps it away from banks and payment sites).',
    '  3. A passkey still asks for THIS computer\'s unlock (Touch ID, its password, Windows Hello). Only you, at this',
    '     computer, can answer that. PROCURATOR never does.',
    'The vault is unchanged: logins saved there still need your approval for every sign-in.')

def cmd_owner_chrome(argv, ask=input):
    """owner-chrome status | on PROFILE | off PROFILE. Run at the machine: only its own config file holds this switch."""
    c = load_config()
    names = [n for n in (c.get('owner_chrome') or []) if isinstance(n, str) and PROFILE.match(n)] if isinstance(c.get('owner_chrome'), list) else []
    sub = argv[0] if argv else 'status'
    if sub == 'status' and len(argv) <= 1:
        print('The owner\'s Chrome mode is %s.' % ('ON for: ' + ', '.join(sorted(names)) if names else 'off for every profile on this computer'))
        print('Turn it on for the shared profile:  owner-chrome on procurator      Turn it off:  owner-chrome off procurator')
        return 0
    if sub not in ('on', 'off') or len(argv) != 2 or not PROFILE.match(argv[1]):
        print('Use: owner-chrome status  |  owner-chrome on PROFILE  |  owner-chrome off PROFILE   (the shared profile is "procurator")'); return 2
    profile = argv[1]
    if sub == 'on':
        if profile in names:
            print('Already on for %s.' % profile); return 0
        print('\n'.join(OWNER_CHROME_SAYS))
        if ask('Turn the owner\'s Chrome mode ON for the profile "%s" on this computer? Type yes: ' % profile).strip().lower() != 'yes':
            print('Nothing changed.'); return 1
        c['owner_chrome'] = sorted(set(names + [profile])); save_config(c)
        print('On for %s, from the next time that browser starts. Then, in that browser window: sign in to Chrome with your Google' % profile)
        print('account (the person icon, "Turn on sync"), and enter your Google Password Manager PIN when a passkey first asks for it.')
        return 0
    if profile not in names:
        print('It was not on for %s.' % profile); return 0
    c['owner_chrome'] = sorted(n for n in names if n != profile); save_config(c)
    print('Off for %s. Chrome\'s password manager is off again from the next start of that browser. Chrome stays signed in to your' % profile)
    print('Google account until you sign out of Chrome there (chrome://settings/syncSetup); the worker\'s log reminds you at each start.')
    return 0

def cmd_webgl(argv):
    """webgl status | on | off. Run at the machine: only its own config file holds this switch; the server has no job for it."""
    c, sub = load_config(), argv[0] if argv else 'status'
    if sub not in ('status', 'on', 'off') or len(argv) > 1:
        print('Use: webgl status  |  webgl on  |  webgl off'); return 2
    if MAC:
        print('Nothing to do on a Mac: its Chrome has WebGL.'); return 0
    if sub != 'status':
        if sub == 'on':
            c['webgl'] = True
        else:
            c.pop('webgl', None)
        save_config(c)
    print('Software WebGL is %s%s.' % ('ON' if webgl_on(c) else 'off', ' from the next time that browser starts' if sub != 'status' else ''))
    if sub == 'on':
        print('Pages such as iCloud Notes need it here. Google calls software WebGL less safe than a graphics card: it builds machine code from what a page sends.')
    return 0

def cmd_vault_google(argv, ask=input, wait=time.sleep):
    """vault-google add NAME SIGN-IN-ADDRESS --account EMAIL [--label L] [--wait SECONDS] | list | remove NAME. Run at the machine.
    1.9.0: a site you enter with "Sign in with Google". Nothing secret is saved: the login names the site's sign-in page and the
    ONE Google account whose tile may be pressed. Google must already be signed in in this computer's PROCURATOR browser."""
    m = vault_machine()
    if not m:
        print('The vault cannot run here: ' + VAULT_WHY[0]); return 1
    import vault_machine as VM
    sub = argv[0] if argv else ''
    mine = {e: r for e, r in m.site_passkeys().items() if r.get('via') == 'google'}
    if sub == 'list':
        if not mine:
            print('No Google logins on this machine yet. Add one: vault-google add NAME SIGN-IN-ADDRESS --account EMAIL'); return 0
        for e, r in sorted(mine.items(), key=lambda x: x[1].get('site', '')):
            print('  %-14s %-24s %-30s %s' % (r.get('site'), r.get('label'), r.get('account'), 'listed in the vault' if r.get('confirmed') else 'NOT confirmed (unused)'))
        return 0
    if sub == 'remove' and len(argv) == 2:
        gone = [e for e, r in mine.items() if r.get('site') == argv[1].lower()]
        for e in gone:
            m.passkey_forget(e)
        print(('Deleted the %s Google login from this machine. Also remove it on the dashboard (Vault).' if gone else 'No Google login named %s on this machine.') % argv[1])
        return 0 if gone else 1
    if sub != 'add' or len(argv) < 3:
        print('Use: vault-google add NAME SIGN-IN-ADDRESS --account EMAIL [--label "a jobs site"] [--also OTHER-ADDRESS] [--wait SECONDS]  |  vault-google list  |  vault-google remove NAME'); return 2
    site, url, opts, rest = argv[1].lower(), argv[2], {}, argv[3:]
    while rest:
        if rest[0] in ('--label', '--account', '--wait') and len(rest) > 1:
            opts[rest[0][2:]] = rest[1]; rest = rest[2:]
        elif rest[0] == '--also' and len(rest) > 1:
            opts.setdefault('also', []).append(rest[1]); rest = rest[2:]
        else:
            print('Unknown option: %s' % rest[0]); return 2
    if never_host(url) or any(never_host(a) for a in opts.get('also') or []):
        print('That website is on the never-browsed list (banks, brokerages, payment apps). Nothing was saved.'); return 1
    try:
        VM.crypto()
        entry, record = m.google_store(site, opts.get('label') or site, url, opts.get('account'), int(opts.get('wait') or 0) if str(opts.get('wait') or '0').isdigit() else 0, opts.get('also') or [])
    except VM.VaultError as e:
        print('Not saved: %s' % e); return 1
    except Exception as e:
        print(e); return 1
    c = load_config()
    try:
        relay(c, 'vpasskey', {'record': record})
    except Exception as e:
        m.passkey_forget(entry)
        print('Could not reach the server (%s). Nothing was kept.' % e); return 1
    rec = json.loads(record)
    print('Google login for %s: sign-in page %s, Google account %s. Kept on this machine only; nothing secret is in it.' % (rec['label'], url, m.site_passkeys()[entry]['account']))
    print('Code: %s' % VM.show(VM.sha(record)))
    print('On your phone open the dashboard > Vault: the new login shows the same code. Tap Approve (Face ID). Waiting up to 3 minutes...')
    for _ in range(PK_ADD_WAIT_S // 3):
        got = relay(c, 'vpasskeyed', {}).get('approval') or {}
        if got.get('record') == VM.sha(record) and got.get('declined'):
            m.passkey_forget(entry)
            print('Declined on the phone. Deleted here.'); return 1
        if got.get('record') == VM.sha(record):
            try:
                m.passkey_confirm(entry, got)
            except VM.VaultError as e:
                m.passkey_forget(entry)
                print('Not listed: %s. Deleted here.' % e); return 1
            print('Done. The assistant can now ask to sign in to %s on this machine; you approve each sign-in with Face ID. It presses the' % rec['label'])
            print('site\'s Google button and your account\'s tile, and nothing else. If Google asks you to verify, it stops for you.')
            return 0
        wait(3)
    m.passkey_forget(entry)
    print('No approval came from the phone. Deleted here; run this again.'); return 1

def single_instance():
    """One worker per PC. 1.0.2 (Nov 6 QA): a PID number in the lock file is trusted only if that process really is a
    worker; WSL reuses PIDs quickly, and an unrelated process holding the old number made a new worker quit."""
    lock = os.path.join(BASE, 'worker.pid')
    try:
        with open(lock) as f:
            pid = int(f.read().strip())
        if pid != os.getpid():
            cmd = cmdline(pid)
            if b'browser_worker.py' in cmd and b' run' in cmd:
                print('browser worker already running (pid %d)' % pid); sys.exit(0)
    except (OSError, ValueError):
        pass
    with open(lock, 'w') as f:
        f.write(str(os.getpid()))

def pdf_reader(c):
    """1.7.6: the version of pdf.js that sits next to the Playwright driver (the browser driver reads PDFs with it), or None."""
    try:
        with open(os.path.join(os.path.dirname(str(c.get('playwright') or '')), 'pdfjs-dist', 'package.json')) as f:
            return str(json.load(f).get('version') or '') or None
    except Exception:
        return None

# ---------- 1.7.28: Windows' localhost and this Ubuntu (a Windows PC that more than one person uses) ----------
# With WSL's usual (NAT) networking, Windows passes its own localhost on to any port a program in Ubuntu listens on. Windows has
# one localhost for the whole PC: every signed-in Windows account reaches it. Chrome's control port has no password, so another
# account on the PC could drive this account's PROCURATOR browser through it. The worker never uses the pass-through (it talks to
# Chrome inside Ubuntu), so the installer turns it off for this Windows account: [wsl2] localhostForwarding=false in .wslconfig.
# WSL reads that file when it starts, so the change counts after the next `wsl --shutdown`.
WSLCONFIG_KEY = re.compile(r'^\s*([A-Za-z][A-Za-z0-9]*)\s*=\s*(.*?)\s*$')
WSLCONFIG_BACKUP = '.before-procurator'

def on_wsl():
    try:
        return not MAC and 'microsoft' in os.uname().release.lower()
    except Exception:
        return False

def wslconfig_wsl2(text):
    """The [wsl2] settings of a .wslconfig, keys in lower case. A later line wins."""
    out, section = {}, ''
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('[') and s.endswith(']'):
            section = s[1:-1].strip().lower()
            continue
        m = WSLCONFIG_KEY.match(line)
        if section == 'wsl2' and m:
            out[m.group(1).lower()] = m.group(2)
    return out

def wslconfig_fix(text):
    """(new text, changed): the same file with localhostForwarding=false under [wsl2]. Every other line, its order and the
    file's line endings are kept; a file without the section gets it at the end. A file that already says false is not touched."""
    if wslconfig_wsl2(text).get('localhostforwarding', '').lower() == 'false':
        return text, False
    nl = '\r\n' if '\r\n' in text else '\n'
    out, section, under, replaced = [], '', None, False
    for line in text.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        end = line[len(body):] or nl
        s = body.strip()
        if s.startswith('[') and s.endswith(']'):
            section = s[1:-1].strip().lower()
            out.append(body + end)
            if section == 'wsl2' and under is None:
                under = len(out)                       # the place just under the first [wsl2]
            continue
        m = WSLCONFIG_KEY.match(body)
        if section == 'wsl2' and m and m.group(1).lower() == 'localhostforwarding':
            out.append('localhostForwarding=false' + end); replaced = True
            continue
        out.append(line)
    if not replaced and under is not None:
        out.insert(under, 'localhostForwarding=false' + nl)
    elif not replaced:
        if out and not out[-1].endswith('\n'):
            out[-1] += nl
        out += ['[wsl2]' + nl, 'localhostForwarding=false' + nl]
    return ''.join(out), True

def wslconfig_apply(path, keep=False):
    """Read the .wslconfig at path and, unless keep, write localhostForwarding=false into it (the file as it was is copied once
    to <path>.before-procurator). Returns {'state': 'written' | 'already' | 'kept' | 'unreadable', 'why', 'mirrored', 'memory'}."""
    try:
        with open(path, 'rb') as f:
            raw = f.read()
    except FileNotFoundError:
        raw = None
    except OSError as e:
        return {'state': 'unreadable', 'why': str(e)[:160]}
    if raw and raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return {'state': 'unreadable', 'why': 'the file is saved as UTF-16; save it as UTF-8 and run the installer again'}
    bom = b'\xef\xbb\xbf' if raw and raw.startswith(b'\xef\xbb\xbf') else b''
    text = (raw or b'')[len(bom):].decode('utf-8', 'surrogateescape')
    new, changed = wslconfig_fix(text)
    if keep or not changed:
        new = text
    wsl2 = wslconfig_wsl2(new)
    res = {'state': 'already' if not changed else 'kept' if keep else 'written', 'why': '',
           'mirrored': wsl2.get('networkingmode', '').lower() == 'mirrored', 'memory': wsl2.get('memory') or None}
    if res['state'] != 'written':
        return res
    try:
        if raw is not None and not os.path.exists(path + WSLCONFIG_BACKUP):
            with open(path + WSLCONFIG_BACKUP, 'wb') as f:
                f.write(raw)
        data = bom + new.encode('utf-8', 'surrogateescape')
        tmp = path + '.procurator-tmp'
        try:
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, path)
        except OSError:                                 # a Windows folder may refuse the swap: write the file itself
            with open(path, 'wb') as f:
                f.write(data)
            try:
                os.remove(tmp)
            except OSError:
                pass
    except OSError as e:
        return dict(res, state='unreadable', why=str(e)[:160])
    return res

def localhost_probe(run=None, timeout=20):
    """Does Windows' own localhost reach a port this Ubuntu listens on? True, False, or None when it could not be tested.
    A listener is opened here on 127.0.0.1 (as Chrome's control port is) and Windows PowerShell is asked to connect to that
    port on its own 127.0.0.1 and ::1. Only a connection that arrives here counts: something else on Windows may hold the port."""
    try:
        srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(2); srv.settimeout(0.2)
    except OSError:
        return None
    port, hit, stop = srv.getsockname()[1], [], threading.Event()
    def accept():
        while not stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            hit.append(1); conn.close()
    t = threading.Thread(target=accept, daemon=True); t.start()
    ps = ("$r = 'closed'; foreach ($p in @(@('InterNetwork', '127.0.0.1'), @('InterNetworkV6', '::1'))) { try { "
          "$c = New-Object Net.Sockets.TcpClient([Net.Sockets.AddressFamily]$p[0]); "
          "if ($c.ConnectAsync($p[1], %d).Wait(1500) -and $c.Connected) { $r = 'reached' }; $c.Close() } catch { } }; $r" % port)
    asked = False
    try:
        r = (run or subprocess.run)(['powershell.exe', '-NoProfile', '-Command', ps], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        asked = (r.stdout or '').strip() in ('reached', 'closed')
    except Exception:
        asked = False
    time.sleep(0.3)
    stop.set(); t.join(1); srv.close()
    return True if hit else False if asked else None

def localhost_line(c, probe=None):
    """`check` and the installer, on Windows: one line on whether Windows' localhost reaches this Ubuntu, and what to do."""
    reached = (probe or localhost_probe)()
    if reached is None:
        return 'not tested (Windows PowerShell could not be run from Ubuntu)'
    if not reached:
        return "closed: Windows' localhost does not reach this Ubuntu, so another Windows account on this PC cannot reach this browser"
    info = wslconfig_apply(c['wslconfig'], keep=True) if c.get('wslconfig') else {}
    head = "OPEN: Windows' localhost reaches this Ubuntu, so another Windows account signed in on this PC could reach this browser's control port. "
    if info.get('mirrored'):
        return head + 'Your .wslconfig has networkingMode=mirrored, which shares every port with Windows. On a PC more than one person uses, remove that line, then run  wsl --shutdown  in PowerShell'
    if info.get('state') == 'already':
        return head + 'The setting that closes it is written, but WSL has not restarted since. In PowerShell run  wsl --shutdown  (the worker stops; the Windows task starts it again within 5 minutes)'
    if c.get('localhost_forwarding') == 'keep':
        return head + 'It was left on at install (PROCURATOR_LOCALHOST_FORWARDING=keep). Fine on a PC only you use'
    return head + 'Run the installer again (it turns this off), then  wsl --shutdown  in PowerShell'

def cmd_wslconfig(argv, probe=None):
    if not argv or argv[0].startswith('-'):
        print('usage: browser_worker.py wslconfig PATH [--keep]'); return 2
    path, keep = argv[0], '--keep' in argv[1:]
    res = wslconfig_apply(path, keep=keep)
    if res['state'] == 'unreadable':
        print('  .wslconfig  NOT changed: %s. On a PC more than one person uses, add localhostForwarding=false under [wsl2] yourself' % res['why'])
        return 1
    print('  .wslconfig  ' + {'written': "localhostForwarding=false written (Windows no longer passes its localhost on to this Ubuntu)",
                              'already': 'localhostForwarding is already false',
                              'kept': 'left as it is (PROCURATOR_LOCALHOST_FORWARDING=keep)'}[res['state']])
    if res['state'] == 'written' and os.path.exists(path + WSLCONFIG_BACKUP):
        print('              the file as it was: .wslconfig' + WSLCONFIG_BACKUP)
    if res['mirrored']:
        print('  NOTE: networkingMode=mirrored shares every port with Windows and its other accounts. On a PC more than one person uses, remove that line.')
    if not res['memory']:
        print('  NOTE: no memory= limit under [wsl2]. On a PC more than one person uses, give each Windows account one (for example memory=4GB).')
    try:
        c = load_config()
        c['wslconfig'], c['localhost_forwarding'] = path, 'keep' if keep else 'off'
        save_config(c)
    except Exception:
        c = {'wslconfig': path, 'localhost_forwarding': 'keep' if keep else 'off'}
    print('  localhost   ' + localhost_line(c, probe))
    return 0

def cmd_check():
    c = load_config(); ok = True
    for k in ('chrome', 'node', 'runner', 'playwright'):
        exists = os.path.exists(c.get(k, ''))
        print('  %-10s %s %s' % (k, c.get(k), 'ok' if exists else 'MISSING')); ok = ok and exists
    print('  chrome     ' + Chrome(c).version())
    if MAC:
        print('  windows    visible (macOS); Chrome starts %s' % ('in the background (open -g)' if c.get('mac_launch', 'open') == 'open' else 'directly (may take the focus)'))
    else:
        print('  windows    ' + ('visible (WSLg)' if headed() else 'hidden (no display; sign-in windows need WSLg)'))
    try:
        # Send the real profile list: an empty one would mark every home sign-in as not ready until the worker's next heartbeat.
        relay(c, 'bhello', {'version': reported_version(c), 'label': c.get('label', 'Home PC'), 'chrome': Chrome(c).version(), 'headed': headed(),
                            'profiles': [{'name': n, 'ready': bool(v.get('ready'))} for n, v in sorted(c['profiles'].items())][:100],
                            'sessions': [], 'vitals': vitals(), 'outages': OutageLog().recent()}); print('  relay      ok (droplet reached)')
    except Exception as e:
        print('  relay      FAILED: %s' % e); ok = False
    print('  profiles   ' + (', '.join('%s (%s)' % (n, 'signed in' if v.get('ready') else 'not signed in') for n, v in sorted(c['profiles'].items())) or 'none yet'))
    # 1.7.5: passwords Chrome itself keeps in the assistant's profiles (counts only): its own store + the Google-account store
    held = []
    for n in sorted(os.listdir(PROFILES)) if os.path.isdir(PROFILES) else []:
        a, b = saved_logins(os.path.join(PROFILES, n)) or 0, saved_logins(os.path.join(PROFILES, n), ACCOUNT_STORE) or 0
        if a or b:
            held.append('%s %d + %d' % (n, a, b))
    print('  chrome pw  ' + ('Chrome itself holds saved passwords (own store + Google-account store): ' + ', '.join(held) + '. The vault never uses them; see the worker log for how to remove them' if held else 'none kept by Chrome in any profile'))
    v = pdf_reader(c)   # 1.7.6
    print('  pdf reader ' + ('pdf.js %s' % v if v else 'MISSING: a PDF a site opens is named but not read. Run the installer again while online'))
    if on_wsl():   # 1.7.28
        print('  localhost  ' + localhost_line(c))
        print('  webgl      ' + ('on, in software (webgl on)' if webgl_on(c) else 'off (a page such as iCloud Notes needs it: python3 browser_worker.py webgl on)'))
    return 0 if ok else 1

def cmd_vault_any_address(args):
    """vault-any-address status | on | off. Run at the machine: only its own vault file holds this switch, and the server cannot set it.
    Off: a saved login is typed only on the addresses sealed with it. On: when the owner has the assistant sign in ON THE PAGE THAT IS
    OPEN, that page may be on another https address; the approval card names the address and says it is not saved, and the password is
    typed there only after the owner's passkey approved exactly that address."""
    m = vault_machine()
    if not m:
        print('The vault cannot run here: ' + VAULT_WHY[0]); return 1
    word = (args[0] if args else 'status').lower()
    if word not in ('status', 'on', 'off') or len(args) > 1:
        print('Use: vault-any-address status  |  vault-any-address on  |  vault-any-address off'); return 2
    if word != 'status':
        try:
            m.set_any_address(word == 'on')
        except Exception as e:
            print(str(e)); return 1
        log('vault: any address switched %s at this machine' % word)
    if m.any_address():
        print('Any address: ON. A sign-in on the page that is open may run on an address that is not saved with the login.')
        print('The approval card on your phone names that address and says it is not saved. Read it before you approve: a look-alike address gets the real password.')
    else:
        print('Any address: off. A saved login is typed only on the addresses saved with it.')
    return 0

def main(argv):
    if not argv or argv[0] not in ('run', 'check', 'profiles', 'vault-pair', 'vault-status', 'vault-passkey', 'wslconfig', 'vault-import', 'join', 'owner-chrome', 'vault-google', 'vault-any-address', 'webgl'):
        print(__doc__); return 2
    if argv[0] == 'webgl':                 # 1.9.9
        return cmd_webgl(argv[1:])
    if argv[0] == 'vault-any-address':     # 1.9.5
        return cmd_vault_any_address(argv[1:])
    if argv[0] == 'vault-google':          # 1.9.0
        return cmd_vault_google(argv[1:])
    if argv[0] == 'owner-chrome':          # 1.9.0
        return cmd_owner_chrome(argv[1:])
    if argv[0] == 'wslconfig':
        return cmd_wslconfig(argv[1:])
    if argv[0] == 'check':
        return cmd_check() or cmd_vault_status()
    if argv[0] == 'join':                  # 0.57.4: join a server with the dashboard's join line
        return cmd_join(argv[1:])
    if argv[0] == 'vault-import':          # 0.57.4
        return cmd_vault_import(argv[1:])
    if argv[0] == 'vault-pair':
        return cmd_vault_pair()
    if argv[0] == 'vault-status':
        return cmd_vault_status()
    if argv[0] == 'vault-passkey':
        return cmd_vault_passkey(argv[1:])
    if argv[0] == 'profiles':
        for n, v in sorted(load_config()['profiles'].items()):
            print('%s: %s' % (n, 'signed in' if v.get('ready') else 'not signed in'))
        return 0
    single_instance()
    log('browser worker %s starting' % VERSION)
    import signal
    signal.signal(signal.SIGTERM, lambda *_: (log('worker stopping: SIGTERM'), sys.exit(0)))
    try:
        Worker(load_config()).loop()
    except BaseException as e:
        # 1.0.2: say why it stopped (QA saw a worker vanish with no trace); run-worker.sh restarts it.
        log('worker stopping: %s: %s' % (type(e).__name__, str(e)[:300]))
        raise

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
