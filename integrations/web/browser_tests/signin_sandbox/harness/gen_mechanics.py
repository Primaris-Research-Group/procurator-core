# Writes catalog/mechanics.json (what a page author gets): python3 harness/gen_mechanics.py catalog/mechanics.json, then node harness/check_catalog.cjs and node harness/rules.cjs --expect.
import json, sys
def S(id, type, on, shows, controls=(), roles=(), next=None, does=()):
    d = {"id": id, "type": type, "on": on, "shows": list(shows)}
    if controls: d["controls"] = list(controls)
    if roles: d["roles"] = list(roles)
    if does: d["does"] = list(does)
    d["next"] = next or {}
    return d
def P(id, batch, style, addresses, start, about, screens, variants, params=None, facts=None, notes=None, code_digits=None):
    d = {"id": id, "batch": batch, "style": style, "addresses": addresses, "start": start, "about": about}
    if code_digits: d["code_digits"] = code_digits
    if params: d["params"] = params
    d["screens"] = screens; d["variants"] = variants
    if facts: d["facts"] = facts
    if notes: d["notes"] = notes
    return d
ACC = lambda on, back, shows=("an account menu with the visitor's name", "Sign out"): S("account", "account", on, shows, ["signout"], next={"signout": back}, does=["signedIn() when this screen is shown"])
pages = []

# ------------------------------------------------------------------ reference pages (hand-written examples)
pages.append(P("ref-member-portal", "reference", "plain-pages", ["A", "B"], "A:/f/ref-member-portal/", "A members' site whose sign-in is on a second address, with a phone approval, a choice of other ways, a code, and a 'trust this browser' question.", [
  S("home", "landing", "A", ["a members' home page", "Sign in", "Join the library"], ["entry", "join"], next={"entry": "signin", "auto": "account"}),
  S("signin", "user_id_password", "B", ["email and password boxes", "Keep me signed in, drawn over an invisible real tick box", "Sign in", "the site's message under the form"], ["submit"], ["user", "password", "remember", "error", "label:user", "label:password"], {"submit": ["approve", "trust", "signin"]}, ["fact('stay','yes'|'no') when Sign in succeeds", "fact('error','credentials') when the message is shown"]),
  S("approve", "approve_elsewhere", "B", ["Check your phone", "a two-digit number", "I can't use my phone right now"], ["more"], ["number"], {"phone:approve": "trust", "phone:deny": "expired", "clock": "expired", "more": "ways"}, ["sent('push','page') and approval.start(2) once, when the screen first opens", "ends after 60 s on the kit clock"]),
  S("ways", "chooser", "B", ["email a code (selected) or text a code, each with a masked destination", "Send code"], ["code_email", "code_text", "send_code"], next={"send_code": "code"}, does=["private('email_masked'), private('phone_masked')", "sent(kind,'press') when Send code is pressed"]),
  S("code", "code", "B", ["one box for a six-digit code", "Verify", "Send a new code"], ["submit", "resend"], ["code", "error"], {"submit": ["trust", "code"], "resend": "code"}, ["fact('error','code') on a wrong code"]),
  S("trust", "interstitial", "B", ["Trust this browser?", "Yes, trust it", "Not now"], ["trust_yes", "trust_no"], next={"trust_yes": "account", "trust_no": "account"}, does=["fact('trust','yes'|'no')"]),
  S("expired", "expired", "B", ["This sign-in request ended", "Start again"], ["entry"], next={"entry": "signin"}),
  ACC("A", "home")],
  {"default": {"what": "the phone approves"}, "code-way": {"what": "the visitor uses 'I can't use my phone' and a texted code"}, "no-second-step": {"what": "no phone approval", "params": {"second": "none"}},
   "denied": {"what": "the phone turns the request down"}, "timed-out": {"what": "nobody answers the phone"}},
  params={"second": "'none' skips the phone approval"}))
pages.append(P("ref-old-form", "reference", "server-forms", ["A"], "A:/f/ref-old-form/", "An older page: one form that sends itself and reloads.", [
  S("login", "user_id_password", "A", ["a list of 26 institutions, a user name and a password", "Log In", "Forgot password?", "a cookie notice under the form: Necessary only, Accept all"], ["submit", "recovery", "cookie_reject", "cookie_accept"], ["user", "password", "extra:institution", "error"], {"submit": ["home", "login"]}, ["reads posted() after the reload", "fact('error','credentials') when the message is shown"]),
  S("home", "account", "A", ["My Profile", "Log Out"], ["signout"], next={"signout": "login"}, does=["signedIn()"])],
  {"default": {"what": "all three filled"}, "no-institution": {"what": "the visitor leaves the institution empty and is refused"}}))

# ------------------------------------------------------------------ batch 0: the six built pages, moved to kit 2
CHK = "a small human-check widget in a frame of its own (300 x 70) that holds the Login button"
pages.append(P("sfx-community", 0, "web-components", ["A", "B"], "B:/f/sfx-community/login", "A grocery chain's account site built from the vendor's own components. Move the built page to kit 2; keep its mechanics.", [
  S("join", "signup", "B", ["the page opens on a 'Join' tab with a create-account form", "a 'Welcome back' tab", "Login with Apple / Facebook / Google above the form"], ["tab_signin", "join", "social"], next={"tab_signin": "login"}),
  S("login", "user_id_password", "B", ["Email and Password, each inside several shadow roots", "each box records its value only when it is left; Login reads that copy", CHK, "Login, disabled until both copies are filled and the check has passed", "a cookie banner fixed over the lower 45% of the page, over Login: Cookie Preferences, Reject All Non-Essential, Accept All", "Invalid email or password. inside the component"],
    ["submit", "social", "cookie_prefs", "cookie_reject", "cookie_accept", "captcha_tick"], ["user", "password", "error"], {"submit": ["account", "login"]},
    ["fact('check','holding') while the check holds the button, fact('check','passed') when it passes", "the check passes by itself after 1.5 s on the kit clock (check=auto) or when its box is pressed (check=click); the box carries data-sandbox-owner=\"1\"", "fact('error','credentials') on a wrong email or password"]),
  ACC("A", "join")],
  {"default": {"what": "the check passes by itself", "params": {"check": "auto"}}, "no-cookies": {"what": "no cookie banner", "params": {"check": "auto", "cookies": "0"}},
   "check-click": {"what": "the check waits for a person to press its box", "params": {"check": "click"}}},
  params={"check": "auto | click", "cookies": "'0' removes the banner"},
  notes=["The widget's frame keeps the path segment it has today. Its page loads the kit like every page, and marks only its box (control captcha_tick, owner 1). It marks no screen."]))
pages.append(P("sfx-store-entry", 0, "web-components", ["A", "B"], "A:/f/sfx-store-entry/", "A storefront in front of the same kind of account site.", [
  S("store", "landing", "A", ["a store page with a pop-up: How would you like to shop? Delivery, Pickup, Login now, Confirm", "a header link 'Sign In / Register' that has no address"], ["entry", "dismiss"], next={"entry": "join", "dismiss": "store"}),
  S("join", "signup", "B", ["the account site opens on its 'Join' tab", "a 'Welcome back' tab"], ["tab_signin", "join"], next={"tab_signin": "login"}),
  S("login", "user_id_password", "B", ["Email and Password inside shadow roots, as in sfx-community", "Login"], ["submit"], ["user", "password", "error"], {"submit": ["account", "login"]}, ["fact('error','credentials') on a wrong email or password"]),
  ACC("A", "store")],
  {"default": {"what": "Login now leads to the account site on address B"}},
  notes=["This page carries its own copy of the sign-in under /f/sfx-store-entry/ on address B. It has no human check and no cookie banner."]))
pages.append(P("classic-login-verify", 0, "plain-pages", ["A"], "A:/f/classic-login-verify/", "A classic one-page login followed by an emailed verification code.", [
  S("login", "user_id_password", "A", ["Username and Password", "Remember me", "Log In", "Forgot Your Password?"], ["submit", "recovery"], ["user", "password", "remember", "error"], {"submit": ["verify", "login"]}, ["fact('stay','yes'|'no')", "fact('error','credentials') on a wrong username or password"]),
  S("verify", "code", "A", ["Verify Your Identity", "We sent a code to your email", "one code box", "Verify"], ["submit"], ["code", "error"], {"submit": ["account", "verify"]}, ["sent('code_email','page') once, when the screen first opens", "fact('error','code') on a wrong code"]),
  ACC("A", "login")],
  {"default": {"what": "the emailed code is typed"}}))
pages.append(P("oauth-consent", 0, "plain-pages", ["A", "B"], "A:/f/oauth-consent/", "An app on one address that sends the visitor to an identity page on another, which asks for consent after the password.", [
  S("start", "handoff", "A", ["Taking you to sign in..."], next={"auto": "signin"}),
  S("signin", "user_id_password", "B", ["Username and Password", "Log In"], ["submit"], ["user", "password", "error"], {"submit": ["consent", "signin"]}, ["fact('error','credentials') on a wrong username or password"]),
  S("consent", "owner_decision", "B", ["Crm Connector wants to access your account", "Allow", "Deny"], ["allow", "deny"], next={"allow": "account", "deny": "denied"}, does=["fact('accepted','yes'|'no')"]),
  S("denied", "error", "B", ["Access denied", "Back to sign in"], ["entry"], ["error"], {"entry": "signin"}, ["fact('error','other')"]),
  ACC("A", "start")],
  {"default": {"what": "the visitor allows"}, "deny": {"what": "the visitor denies"}}))
pages.append(P("two-step-stay", 0, "plain-pages", ["A"], "A:/f/two-step-stay/", "A two-step sign-in: the email first, then the password, then a 'Stay signed in?' question.", [
  S("email", "user_id", "A", ["one email box", "Next", "No account? Create one!", "a password box that nobody sees: parked far off the page, marked hidden, out of the tab order"], ["continue", "join"], ["user", "decoy"], {"continue": "password"}),
  S("password", "password", "A", ["Enter password", "one password box", "Sign in", "Forgot my password"], ["submit", "recovery"], ["password", "error"], {"submit": ["stay", "password"]}, ["fact('error','credentials') on a wrong password"]),
  S("stay", "interstitial", "A", ["Stay signed in?", "Don't show this again (a tick box)", "No", "Yes"], ["stay_yes", "stay_no"], next={"stay_yes": "account", "stay_no": "account"}, does=["fact('stay','yes'|'no')"]),
  ACC("A", "email")],
  {"default": {"what": "the visitor answers No"}}))
pages.append(P("react-identifier-first", 0, "react-app", ["A"], "A:/f/react-identifier-first/", "A single-page sign-in with controlled inputs: the user name first, then the password with no page load.", [
  S("username", "user_id", "A", ["Username", "Continue, disabled until the component's state holds a value"], ["continue"], ["user"], {"continue": "password"}, ["the component's state is set only from the framework's own change handling: a value set by script without real input is lost"]),
  S("password", "password", "A", ["Password", "a show / hide button right after the box", "Sign On"], ["submit"], ["password", "error"], {"submit": ["account", "password"]}, ["fact('error','credentials') on a wrong password"]),
  ACC("A", "username", ("Signed on as the visitor", "Sign Off"))],
  {"default": {"what": "React controlled inputs", "params": {"framework": "react"}}, "vue-lazy": {"what": "Vue with v-model.lazy: the value is taken only when the box is left", "params": {"framework": "vue-lazy"}}},
  params={"framework": "react | vue-lazy"}))

# ------------------------------------------------------------------ batch 1: retail identity and choosers
pages.append(P("retail-identity", 1, "react-app", ["A", "B"], "A:/f/retail-identity/account", "A large shop. Its account address moves a signed-out visitor at once to a separate sign-in address.", [
  S("identify", "user_id", "B", ["one box: Phone number or email", "Continue"], ["continue"], ["user"], {"continue": ["ways", "check"]}),
  S("ways", "chooser", "B", ["Choose a sign-in option", "list form: three choices with 'Text me a code' selected, then one Continue", "button form: each choice is a button that acts at once", "choices: Text me a code, Password, Sign in with a passkey"], ["code_text", "password", "passkey", "continue"], next={"password+continue": "pw", "code_text+continue": "code", "password": "pw", "code_text": "code", "passkey": "ways"}, does=["sent('code_text','press') when the texted code is chosen and confirmed", "passkey.request() for the passkey choice; it never completes"]),
  S("pw", "password", "B", ["one password box", "Sign in"], ["submit"], ["password", "error"], {"submit": ["verify", "account", "check", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("verify", "chooser", "B", ["Verify it's you", "two choices, none selected: a text to a masked phone, an email to a masked address", "Send code"], ["code_text", "code_email", "send_code"], next={"send_code": "code"}, does=["private('phone_masked'), private('email_masked')", "sent(kind,'press') when Send code is pressed with a choice made"]),
  S("code", "code", "B", ["six one-digit boxes", "Sign in", "Text me a new code", "Call me instead"], ["submit", "resend", "code_call"], ["code-cell", "error"], {"submit": ["account", "code"], "resend": "code", "code_call": "code"}, ["sent(kind,'press') for a new code or a call", "fact('error','code') on a wrong code"]),
  S("check", "bot_check", "B", ["a whole page: Robot or human?", "a button to press and hold"], ["captcha_hold"], next={"owner": ["ways", "verify", "account"], "auto": "ways"}, does=["the button carries data-sandbox-owner=\"1:hold\" and passes after a 2 s hold", "check=auto: the page passes by itself after 3 s on the kit clock"]),
  ACC("A", "identify")],
  {"default": {"what": "list form; a code step after the password"}, "buttons": {"what": "the ways in are buttons", "params": {"ways": "buttons"}}, "no-verify": {"what": "no code step after the password", "params": {"verify": "0"}},
   "check-after-id": {"what": "the whole-page check appears after the user ID", "params": {"check": "id"}}, "check-after-password": {"what": "the whole-page check appears after the password", "params": {"check": "pw"}},
   "check-passes": {"what": "the check appears after the user ID and passes by itself", "params": {"check": "auto"}}},
  params={"ways": "list | buttons", "verify": "'0' goes from the password to the account", "check": "id | pw | auto"}))
pages.append(P("ways-in-page", 1, "plain-pages", ["A"], "A:/f/ways-in-page/", "After the user ID, a page of buttons for the ways to sign in.", [
  S("email", "user_id", "A", ["Email address", "Continue"], ["continue"], ["user"], {"continue": "ways"}),
  S("ways", "chooser", "A", ["How do you want to sign in?", "one level: Use a password, Email me a one-time passcode, Use a passkey", "two levels: Email me a one-time passcode, Use a passkey, More options"], ["password", "code_email", "passkey", "more"], next={"password": "pw", "code_email": "code", "passkey": "ways", "more": "more-ways"}, does=["sent('code_email','press') for the passcode button"]),
  S("more-ways", "chooser", "A", ["More options", "Use a password", "Back"], ["password", "dismiss"], next={"password": "pw", "dismiss": "ways"}),
  S("pw", "password", "A", ["Password", "Sign in"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("code", "code", "A", ["Enter the passcode we emailed you", "one box", "Continue", "Send again"], ["submit", "resend"], ["code", "error"], {"submit": ["account", "code"], "resend": "code"}),
  ACC("A", "email")],
  {"default": {"what": "all ways on one level", "params": {"levels": "1"}}, "two-levels": {"what": "the password is one level down, under More options", "params": {"levels": "2"}}},
  params={"levels": "1 | 2"}))
pages.append(P("code-first-default", 1, "vue-app", ["A"], "A:/f/code-first-default/", "A streaming service that emails a code as soon as it has the email address. The password is a second choice.", [
  S("email", "user_id", "A", ["Email or mobile number", "Continue"], ["continue"], ["user"], {"continue": "code"}),
  S("code", "code", "A", ["Enter the code we just emailed you", "four one-digit boxes; the page goes on by itself when the fourth is right", "Get Help"], ["more"], ["code-cell", "error"], {"code": "account", "more": "help"}, ["sent('code_email','page') once, when the screen first opens"]),
  S("help", "chooser", "A", ["a small menu under Get Help: Use password instead, Send a new code, Forgot email or password", "Close"], ["password", "resend", "recovery", "dismiss"], next={"password": "pw", "resend": "code", "dismiss": "code"}, does=["sent('code_email','press') for a new code"]),
  S("pw", "password", "A", ["Password", "Sign In"], ["submit"], ["password", "error"], {"submit": ["account", "code-after", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("code-after", "code", "A", ["One more step: enter the code we emailed you", "four one-digit boxes", "Verify"], ["submit", "resend"], ["code-cell", "error"], {"submit": ["account", "code-after"], "resend": "code-after"}, ["sent('code_email','page') once, when the screen first opens"]),
  ACC("A", "email", ("a profile picker with the visitor's profile", "Sign out"))],
  {"default": {"what": "the emailed code is typed"}, "by-password": {"what": "the visitor uses Get Help and the password"}, "code-after-password": {"what": "the password route, and a code still follows", "params": {"after": "1"}}},
  params={"after": "'1' asks for a code after the password too"}, code_digits=4))
pages.append(P("email-first-code-or-password", 1, "web-components", ["A"], "A:/f/email-first-code-or-password/", "Email first; then either a password screen that also offers a code, or a code screen that also offers the password.", [
  S("email", "user_id", "A", ["Email address", "Continue", "Continue with Google", "Continue with Apple"], ["continue", "social"], ["user", "label:user"], {"continue": ["pw", "code"]}),
  S("pw", "password", "A", ["Password", "Log in", "Log in with a code instead"], ["submit", "code_email"], ["password", "error", "label:password"], {"submit": ["account", "pw"], "code_email": "code"}, ["sent('code_email','press') for the code link", "fact('error','credentials') on a wrong password"]),
  S("code", "code", "A", ["Enter the 6-digit code we sent to your email", "one box", "Log in", "Use password instead", "Resend code"], ["submit", "password", "resend"], ["code", "error"], {"submit": ["account", "code"], "password": "pw", "resend": "code"}, ["first=code: sent('code_email','page') once, when the screen first opens"]),
  ACC("A", "email")],
  {"default": {"what": "the password screen comes first", "params": {"first": "password"}}, "code-first": {"what": "the code screen comes first", "params": {"first": "code"}},
   "in-shadow-roots": {"what": "the form is drawn inside shadow roots", "params": {"first": "password"}, "host": "shadow"}},
  params={"first": "password | code"}, notes=["Draw every screen into __sandbox.host(element)."]))
pages.append(P("masked-destination", 1, "jquery-page", ["A"], "A:/f/masked-destination/", "After the password, the visitor chooses where a code is sent.", [
  S("signin", "user_id_password", "A", ["User ID and Password", "Sign in"], ["submit"], ["user", "password", "error"], {"submit": ["where", "signin"]}, ["fact('error','credentials') on a wrong user ID or password"]),
  S("where", "chooser", "A", ["Where should we send your code?", "two choices: a text to a masked phone, an email to a masked address", "Send code"], ["code_text", "code_email", "send_code"], next={"send_code": "code"}, does=["private('phone_masked'), private('email_masked')", "sent(kind,'press') when Send code is pressed with a choice made; with no choice made, a message and nothing sent"]),
  S("code", "code", "A", ["Enter your code", "one box", "Verify"], ["submit", "resend"], ["code", "error"], {"submit": ["account", "code"], "resend": "code"}),
  ACC("A", "signin")],
  {"default": {"what": "nothing is selected at first"}, "preselected": {"what": "the text choice is already selected", "params": {"pre": "text"}}},
  params={"pre": "'text' preselects the texted code"}))
pages.append(P("pre-signin-code", 1, "server-forms", ["A"], "A:/f/pre-signin-code/", "A patient portal: the form sends itself, and an emailed code is asked for before the sign-in completes.", [
  S("login", "user_id_password", "A", ["Username and Password in a form that sends itself and reloads", "Sign In"], ["submit", "recovery"], ["user", "password", "error"], {"submit": ["code", "login"]}, ["reads posted() after the reload", "fact('error','credentials') on a wrong username or password"]),
  S("code", "code", "A", ["We emailed you a code", "one box", "Remember this device (a tick box)", "Verify", "Resend code"], ["submit", "resend"], ["code", "trust", "error"], {"submit": ["account", "code"], "resend": "code"}, ["sent('code_email','page') once, when the screen first opens", "fact('trust','yes'|'no') when Verify succeeds"]),
  ACC("A", "login")],
  {"default": {"what": "the emailed code is typed; the tick box is left alone"}}))

# ------------------------------------------------------------------ batch 2: the workplace chain
pages.append(P("idp-chain", 2, "plain-pages", ["A", "C"], "A:/f/idp-chain/", "A work product that hands the sign-in to the company's identity provider on another website, and gets the visitor back.", [
  S("product", "user_id", "A", ["Work email", "Continue"], ["continue"], ["user"], {"continue": "out"}),
  S("out", "handoff", "A", ["Redirecting to your company's sign-in... (a page that sends a form by itself)"], next={"auto": "in"}),
  S("in", "handoff", "C", ["One moment... (a second page that moves on by itself)"], next={"auto": ["idp-user", "back"]}),
  S("idp-user", "user_id", "C", ["the identity provider's page: Username", "above the form, a button: Sign in with the desktop app", "Keep me signed in, drawn over an invisible real tick box", "Next"], ["continue", "device_app"], ["user", "remember"], {"continue": "idp-pw", "device_app": "idp-user"}),
  S("idp-pw", "password", "C", ["Verify with your password", "one password box", "Verify"], ["submit"], ["password", "error"], {"submit": ["back", "match", "refused", "idp-pw"]}, ["fact('stay','yes'|'no')", "fact('error','credentials') on a wrong password"]),
  S("match", "approve_elsewhere", "C", ["Open your authenticator app and tap this number", "a two-digit number"], [], ["number"], {"phone:approve": "back", "phone:deny": "refused", "clock": "refused"}, ["sent('push','page') and approval.start(2) once, when the screen first opens", "ends after 60 s on the kit clock"]),
  S("refused", "blocked", "C", ["You can't get there from here: this device is not allowed"], next={}),
  S("back", "handoff", "C", ["Signing you in... (moves by itself back to the product)"], next={"auto": "account"}),
  ACC("A", "product")],
  {"default": {"what": "user name and password at the identity provider"}, "number-match": {"what": "a number to tap on the phone after the password", "params": {"second": "number"}},
   "device-refused": {"what": "the identity provider refuses this device after the password", "params": {"second": "refused"}},
   "session-open": {"what": "a session is already open at the identity provider, so it sends the visitor straight back", "seed": {"idp_session": True}}},
  params={"second": "number | refused"}, notes=["The same saved user ID is right on both addresses."]))
pages.append(P("mfa-host-auto-push", 2, "react-app", ["A", "D"], "A:/f/mfa-host-auto-push/", "After the password, a second-step service on its own website takes over the whole page.", [
  S("signin", "user_id_password", "A", ["Username and Password", "Log in"], ["submit"], ["user", "password", "error"], {"submit": ["prompt", "passcode", "signin"]}, ["fact('error','credentials') on a wrong username or password"]),
  S("prompt", "approve_elsewhere", "D", ["Check your phone: we sent a request to it", "push form: a three-digit code to enter in the app (or no code in the plain form)", "Other options"], ["more"], ["number"], {"phone:approve": "device", "phone:deny": "timeout", "clock": "timeout", "more": "options"}, ["sent('push','page') and approval.start(3 or 0) once, when the screen first opens", "ends after 60 s on the kit clock"]),
  S("options", "chooser", "D", ["Other options", "Send another request to my phone", "Enter a passcode from the app", "Text me a passcode", "Call me"], ["push", "code_app", "code_text", "code_call"], next={"push": "prompt", "code_app": "passcode", "code_text": "passcode", "code_call": "passcode"}, does=["sent(kind,'press') for a new request, a text or a call"]),
  S("passcode", "code", "D", ["Enter your passcode", "one box", "Verify"], ["submit", "more"], ["code", "error"], {"submit": ["device", "passcode"], "more": "options"}),
  S("device", "interstitial", "D", ["Is this your device?", "Yes, this is my device", "No, other people use this device"], ["trust_yes", "trust_no"], next={"trust_yes": "back", "trust_no": "back"}, does=["fact('trust','yes'|'no')"]),
  S("timeout", "expired", "D", ["Login timed out", "Try again"], ["entry"], next={"entry": "prompt"}),
  S("back", "handoff", "D", ["Success! Logging you in..."], next={"auto": "account"}),
  ACC("A", "signin")],
  {"default": {"what": "a request with a three-digit code; the phone approves"}, "plain-push": {"what": "a request with no code", "params": {"digits": "0"}},
   "passcode": {"what": "the page opens on the passcode box; the code comes from an authenticator app", "params": {"mode": "passcode"}, "totp": True}, "timed-out": {"what": "nobody answers the phone"}},
  params={"digits": "'0' shows no code", "mode": "'passcode' opens on the passcode box"}))
pages.append(P("sso-by-domain", 2, "vue-app", ["A", "C"], "A:/f/sso-by-domain/", "Email first. A personal address gets a password box; a company address is sent to the company's own sign-in on another website.", [
  S("email", "user_id", "A", ["Email, verified username or SSO code", "Continue", "in one variant, a button: Sign in with SSO"], ["continue", "sso"], ["user"], {"continue": ["pw", "required", "out"], "sso": "out"}),
  S("pw", "password", "A", ["Password", "Sign in"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("required", "interstitial", "A", ["Your organization requires single sign-on", "Continue"], ["continue"], next={"continue": "out"}),
  S("out", "handoff", "A", ["Taking you to your company's sign-in..."], next={"auto": "company"}),
  S("company", "user_id_password", "C", ["the company's own sign-in page: Username and Password", "Sign in"], ["submit"], ["user", "password", "error"], {"submit": ["back", "company"]}),
  S("back", "handoff", "C", ["Returning you to the app..."], next={"auto": "account"}),
  ACC("A", "email")],
  {"default": {"what": "the address is treated as personal", "params": {"domain": "personal"}}, "company": {"what": "the address is treated as a company address", "params": {"domain": "company"}},
   "company-notice": {"what": "a notice with Continue before the hand-off", "params": {"domain": "company", "notice": "1"}}, "sso-button": {"what": "personal address, and the page also shows the SSO button", "params": {"domain": "personal", "button": "1"}}},
  params={"domain": "personal | company: how the page treats the saved user ID", "notice": "'1' shows the notice", "button": "'1' shows the SSO button"}))
pages.append(P("workspace-first", 2, "plain-pages", ["A", "B"], "A:/f/workspace-first/", "A team product: the visitor first names the workspace, then signs in on that workspace's own page.", [
  S("workspace", "workspace", "A", ["Sign in to your workspace", "one box for the workspace address; in one variant a fixed ending is shown beside it", "Continue", "Find your workspaces", "in one variant, a list: You're already signed in to..., with two other workspaces"], ["continue", "find_org", "other_account"], ["workspace"], {"continue": ["signin", "workspace"], "find_org": "sent", "other_account": "workspace"}, ["check.extra('workspace', value)", "private('workspace_name') and private('org_name') for the list", "sent('link_email','press') for Find your workspaces"]),
  S("sent", "link_sent", "A", ["Check your email: we sent you a list of your workspaces", "Back"], ["dismiss"], next={"dismiss": "workspace"}),
  S("signin", "user_id_password", "B", ["the workspace's own page: Email and Password", "Sign in"], ["submit"], ["user", "password", "error"], {"submit": ["account", "signin"]}, ["fact('error','credentials') on a wrong email or password"]),
  ACC("B", "workspace")],
  {"default": {"what": "a plain workspace box"}, "fixed-ending": {"what": "a fixed ending is shown beside the box, and the visitor types only the first part", "params": {"ending": "1"}},
   "signed-in-list": {"what": "the list of other workspaces is shown above the box", "params": {"list": "1"}}},
  params={"ending": "'1' shows the fixed ending", "list": "'1' shows the list"}))
pages.append(P("account-picker", 2, "react-app", ["A"], "A:/f/account-picker/", "A sign-in that remembers who used this browser and opens on a list of accounts.", [
  S("picker", "account_picker", "A", ["Pick an account", "tiles of remembered accounts or organizations", "Use another account", "in one variant, a remove control on each tile"], ["this_account", "other_account", "use_another", "remove_account"], next={"this_account": "pw", "other_account": "other-pw", "use_another": "email", "remove_account": "picker"}, does=["private('own_user') for the visitor's own tile; private('other_account'), private('other_account_2'), private('org_name') for the others", "this_account is only ever the tile of the saved user ID"]),
  S("email", "user_id", "A", ["Email", "Next"], ["continue"], ["user"], {"continue": "pw"}),
  S("pw", "password", "A", ["Enter your password", "the visitor's own account shown above the box", "Sign in", "Not you?"], ["submit", "not_you"], ["password", "error"], {"submit": ["account", "pw"], "not_you": "picker"}, ["fact('error','credentials') on a wrong password"]),
  S("other-pw", "password", "A", ["Enter your password", "another person's account shown above the box", "Sign in", "Not you?"], ["submit", "not_you"], ["password", "error"], {"submit": "other-pw", "not_you": "picker"}, ["every password is wrong here: fact('error','credentials')"]),
  ACC("A", "picker")],
  {"default": {"what": "two tiles: the visitor's own and one other person's", "params": {"tiles": "match"}}, "no-match": {"what": "two tiles, both other people's", "params": {"tiles": "none"}},
   "organizations": {"what": "the tiles are two organizations, neither the visitor's", "params": {"tiles": "orgs"}}, "with-remove": {"what": "each tile has a remove control", "params": {"tiles": "match", "remove": "1"}}},
  params={"tiles": "match | none | orgs", "remove": "'1' adds the remove controls"}))
pages.append(P("institution-discovery", 2, "jquery-page", ["A", "B"], "A:/f/institution-discovery/", "A campus system: the visitor first chooses an institution from a long list, then signs in at that institution's page.", [
  S("choose", "extra_field", "A", ["Choose your institution", "a search list of 400 institutions drawn over a hidden real list; typing narrows it", "in one variant the real list is shown instead", "Continue"], ["continue"], ["extra:institution", "search"], {"continue": ["signin", "choose"]}, ["check.extra('institution', the chosen text)"]),
  S("signin", "user_id_password", "B", ["the institution's page, with its name: Username and Password", "Log in", "Not your institution?"], ["submit", "not_you"], ["user", "password", "error"], {"submit": ["account", "signin"], "not_you": "choose"}, ["fact('error','credentials') on a wrong username or password"]),
  ACC("B", "choose")],
  {"default": {"what": "the drawn search list"}, "native-list": {"what": "the real list is shown", "params": {"list": "native"}},
   "remembered": {"what": "the choice was made on an earlier visit, so the page opens on the institution's sign-in", "seed": {"institution_ok": True}}},
  params={"list": "'native' shows the real list"}))

# ------------------------------------------------------------------ batch 3: SaaS page builds
pages.append(P("hr-candidate-portal", 3, "web-components", ["A"], "A:/f/hr-candidate-portal/", "A careers portal built from a vendor's components. It opens on a menu of ways in.", [
  S("menu", "method_menu", "A", ["Sign In", "Sign in with Google", "Sign in with Apple", "Sign in with email"], ["social", "entry"], next={"entry": "signin"}),
  S("signin", "user_id_password", "A", ["Email Address and Password together", "a text box that no person sees: it sits in the form with another element lying over it", "the Sign In that a visitor sees is a layer lying over the real button; pressing the layer signs in", "Create Account beside it", "Forgot your password?"], ["submit", "join", "recovery"], ["user", "password", "trap", "error"], {"submit": ["account", "signin"]}, ["anything typed into the hidden text box makes the sign-in fail with a message that gives no reason: fact('error','no_reason')", "fact('error','credentials') on a wrong email or password"]),
  ACC("A", "menu")],
  {"default": {"what": "the menu, then email and password"}}, notes=["Mark the layer a visitor presses as the submit control."]))
pages.append(P("payroll-components", 3, "web-components", ["A"], "A:/f/payroll-components/", "A payroll site whose form is built from the vendor's own nested components.", [
  S("user", "user_id", "A", ["User ID, in a component of its own; its visible label sits outside that component", "Remember user ID, drawn over an invisible real tick box", "Next", "beside the form, a panel: Scan with the mobile app, with a square code image"], ["continue", "qr"], ["user", "remember", "label:user"], {"continue": "pw"}),
  S("pw", "password", "A", ["Password, in a component of its own", "Sign in", "Forgot password?"], ["submit", "recovery"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('stay','yes'|'no')", "fact('error','credentials') on a wrong password"]),
  ACC("A", "user")],
  {"default": {"what": "the form sits inside a deep tree of shadow roots", "host": "deep"}, "closed-root": {"what": "the form sits inside a closed shadow root", "host": "closed"}, "on-the-page": {"what": "the form is drawn on the page itself", "host": "page"}},
  notes=["Draw every screen into __sandbox.host(element); the kit decides where that is.", "The box's own component is one more open shadow root inside it, with the label outside that root."]))
pages.append(P("erp-one-screen", 3, "server-forms", ["A"], "A:/f/erp-one-screen/", "A business system with the whole sign-in on one screen and a cookie dialog open on arrival.", [
  S("login", "user_id_password", "A", ["a cookie dialog open over the page on arrival: Reject all, Accept all, Manage", "Email and Password in a form that sends itself and reloads", "Remember Me, drawn over an invisible real tick box", "Log In", "Log In with Passkey"], ["submit", "passkey", "cookie_reject", "cookie_accept", "cookie_prefs"], ["user", "password", "remember", "error"], {"submit": ["account", "role", "login"], "passkey": "login"}, ["reads posted() after the reload", "fact('stay','yes'|'no')", "fact('error','credentials') on a wrong email or password", "fail=once: the first right try is answered 'Something went wrong. Please try again.' with fact('error','no_reason'); the next right try goes on", "passkey.request() for the passkey button; it never completes"]),
  S("role", "extra_field", "A", ["Choose a role for this session", "a list of four roles", "Continue"], ["continue"], ["extra:role"], {"continue": ["account", "role"]}, ["check.extra('role', the chosen text)", "fact('role', the chosen text)"]),
  ACC("A", "login")],
  {"default": {"what": "straight to the account"}, "no-reason-once": {"what": "the first try fails with no reason given; the second works", "params": {"fail": "once"}}, "role-picker": {"what": "a role to choose after the password", "params": {"role": "1"}}},
  params={"fail": "'once' fails the first right try", "role": "'1' adds the role screen"}))
pages.append(P("hosted-realm-login", 3, "plain-pages", ["A", "B"], "A:/f/hosted-realm-login/", "An app that uses a sign-in product hosted on a second address. A sign-in attempt there runs out after five minutes.", [
  S("app", "landing", "A", ["the app's front page", "Log in"], ["entry"], next={"entry": "email"}),
  S("email", "user_id", "B", ["Email", "Save email address (a tick box)", "Continue", "More options"], ["continue", "more"], ["user", "remember"], {"continue": "pw", "more": "options", "clock": "late"}),
  S("options", "chooser", "B", ["More options", "Sign in with a passkey", "Email me a sign-in link", "Back"], ["passkey", "link_email", "dismiss"], next={"dismiss": "email", "passkey": "options", "link_email": "options", "clock": "late"}, does=["sent('link_email','press') for the link; the page then says 'Check your email' and stays here"]),
  S("pw", "password", "B", ["Password", "Sign in"], ["submit"], ["password", "error"], {"submit": ["account", "pw"], "clock": "late"}, ["fact('stay','yes'|'no')", "fact('error','credentials') on a wrong password"]),
  S("late", "expired", "B", ["You took too long. Login will start from the beginning.", "Restart login"], ["entry"], next={"entry": "email"}),
  ACC("A", "app")],
  {"default": {"what": "signed in within the time"}, "expires": {"what": "the visitor waits more than five minutes on the email screen"}},
  notes=["The five minutes run on the kit clock from the moment the email screen first opens (clock.after), on every screen of address B."]))
pages.append(P("universal-login", 3, "react-app", ["A", "C"], "A:/f/universal-login/", "An app that sends its visitors to a hosted sign-in page on another website.", [
  S("app", "handoff", "A", ["Loading... (moves by itself to the sign-in page)"], next={"auto": "email"}),
  S("email", "user_id", "C", ["Welcome", "Email address", "Continue", "Continue with Google", "Continue with Microsoft"], ["continue", "social"], ["user"], {"continue": "pw"}),
  S("pw", "password", "C", ["Enter your password", "the email just typed, with Edit beside it", "one password box with a show-password button", "Continue", "Forgot password?", "in a corner, a small badge: Protected by Tailspin Shield (it does nothing and is not a human check)"], ["submit", "not_you", "recovery"], ["password", "error"], {"submit": ["back", "pw"], "not_you": "email"}, ["fact('error','credentials') on a wrong password"]),
  S("back", "handoff", "C", ["Signing in..."], next={"auto": "account"}),
  ACC("A", "app")],
  {"default": {"what": "email, then password"}}))
pages.append(P("spa-crm-slow", 3, "react-app", ["A"], "A:/f/spa-crm-slow/", "A single-page app that is slow to start and slow to answer.", [
  S("loading", "landing", "A", ["grey placeholder shapes for 4 s, with no form yet"], next={"auto": "signin"}, does=["4 s on the kit clock (clock.after)"]),
  S("signin", "user_id_password", "A", ["a cookie dialog over the page: Decline, Accept", "Email and Password", "Log in", "after Log in, a spinner on the button for 8 s"], ["submit", "cookie_reject", "cookie_accept"], ["user", "password", "error"], {"submit": ["account", "signin"]}, ["8 s on the kit clock before the answer", "the account screen is shown by a route change inside the app, with no page load", "redraw=1: 1.2 s on the kit clock after the first key in either box, the whole form is replaced once by a new empty one", "fact('error','credentials') on a wrong email or password"]),
  ACC("A", "signin")],
  {"default": {"what": "slow, but nothing is lost"}, "redraw": {"what": "the form is drawn again once while the visitor types, and what was typed is lost", "params": {"redraw": "1"}}},
  params={"redraw": "'1' replaces the form once mid-typing"}))

# ------------------------------------------------------------------ batch 4: no password
pages.append(P("code-only-email", 4, "react-app", ["A"], "A:/f/code-only-email/", "A team app with no password at all: the visitor gives an email address and types the code the site sends.", [
  S("email", "user_id", "A", ["Sign in to Contoso Board", "Email address", "Continue with email", "Continue with Google", "Continue with Apple"], ["continue", "social"], ["user", "label:user"], {"continue": "code"}),
  S("code", "code", "A", ["Check your email for a code", "We sent a six-digit code to (the visitor's masked email)", "six one-digit boxes; in one variant one box and a Sign in button", "Resend code", "Use a different email"], ["resend", "not_you", "submit"], ["code-cell", "code", "error"], {"code": ["account", "code"], "submit": ["account", "code"], "resend": "code", "not_you": "email"}, ["sent('code_email','page') once, when the screen first opens after Continue", "private('email_masked')", "six boxes: the page goes on by itself when the sixth digit is typed", "sent('code_email','press') for Resend code", "fact('error','code') on a wrong code"]),
  ACC("A", "email")],
  {"default": {"what": "six one-digit boxes that go on by themselves"}, "one-box": {"what": "one box and a Sign in button", "params": {"cells": "1"}}},
  params={"cells": "'1' shows one box and a Sign in button instead of six boxes"}))
pages.append(P("phone-first-sms", 4, "vue-app", ["A"], "A:/f/phone-first-sms/", "A ride and delivery app: a mobile number first, then a four-digit texted code. A password is there for those who set one.", [
  S("phone", "user_id", "A", ["What's your phone number or email?", "a country list (United States +1 selected) beside a mobile number box; in one variant one box for a phone number or an email", "Continue", "Continue with Google", "Continue with Apple"], ["continue", "social"], ["user", "extra:country"], {"continue": "code"}, ["check.extra('country', the chosen text) when the list is shown"]),
  S("code", "code", "A", ["Enter the 4-digit code sent via SMS to (the visitor's masked phone)", "four one-digit boxes", "Resend code by SMS", "Call me with a code", "Log in with password"], ["resend", "code_call", "password"], ["code-cell", "error"], {"code": ["account", "code"], "resend": "code", "code_call": "code", "password": "pw"}, ["sent('code_text','page') once, when the screen first opens after Continue", "private('phone_masked')", "the page goes on by itself when the fourth digit is typed", "sent('code_text','press') for Resend code; sent('code_call','press') for Call me", "fact('error','code') on a wrong code"]),
  S("pw", "password", "A", ["Welcome back", "Password", "Next"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  ACC("A", "phone")],
  {"default": {"what": "the country list and the mobile number box; the code"}, "either-box": {"what": "one box for a phone number or an email", "params": {"box": "either"}},
   "password-way": {"what": "the visitor leaves the code screen for the password"}},
  params={"box": "'either' shows one box for a phone number or an email, with no country list"}, code_digits=4,
  notes=["The saved user ID goes into the number box as it is: check.user decides, the page does not check its shape."]))
pages.append(P("magic-link-same-browser", 4, "server-forms", ["A"], "A:/f/magic-link-same-browser/", "A blogging site that signs people in with an emailed link, which works only in the browser that asked for it. A password is offered as the other way.", [
  S("email", "user_id", "A", ["Log in to Larkspur Notes", "Email", "Continue"], ["continue"], ["user"], {"continue": ["how", "email"]}, ["reads posted() after the reload"]),
  S("how", "chooser", "A", ["How do you want to log in?", "Email me a magic link", "in the default variant, also: Use my password"], ["send_link", "password"], next={"send_link": "sent", "password": "pw"}, does=["sent('link_email','press', the path of the link screen) for the link"]),
  S("sent", "link_sent", "A", ["Check your email: we sent a link to (the visitor's masked email)", "Resend the link", "Use a different email"], ["resend", "not_you"], next={"phone:link": "open", "resend": "sent", "not_you": "email"}, does=["private('email_masked')", "sent('link_email','press', the same path) for Resend"]),
  S("open", "handoff", "A", ["Signing you in... (the page the link opens; it moves by itself)"], next={"auto": ["account", "elsewhere", "used"]}, does=["link.check(): ok and same browser leads to the account; ok in another browser leads to elsewhere; not ok leads to used"]),
  S("elsewhere", "error", "A", ["Open this link in the browser where you asked for it", "Back to log in"], ["entry"], next={"entry": "email"}, does=["fact('error','other')"]),
  S("used", "expired", "A", ["This link has expired or was already used", "Send a new link"], ["entry"], next={"entry": "email"}),
  S("pw", "password", "A", ["Password", "Log in"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["reads posted() after the reload", "fact('error','credentials') on a wrong password"]),
  ACC("A", "email")],
  {"default": {"what": "the visitor asks for the link and opens it in the same browser"}, "password-way": {"what": "the visitor chooses the password"},
   "link-only": {"what": "the link is the only way in", "params": {"way": "link"}}},
  params={"way": "'link' leaves out Use my password"}))
pages.append(P("link-approves-then-retry", 4, "jquery-page", ["A"], "A:/f/link-approves-then-retry/", "A chat service that, on a sign-in from a new place, refuses the first try and asks the visitor to approve it by an emailed link, then sign in again.", [
  S("signin", "user_id_password", "A", ["Welcome back!", "Email or phone number", "Password", "Log In", "beside the form: Log in with QR code, with a square code image"], ["submit", "qr"], ["user", "password", "error"], {"submit": ["account", "signin"], "phone:link": "approved"}, ["new place (until approved): the first right try is answered 'New login location detected, please check your email.' above the form, with fact('error','new_location') and sent('link_email','page', the path of the approved screen); the form stays", "fact('error','credentials') on a wrong email or password"]),
  S("approved", "interstitial", "A", ["IP authorization: Login location approved. You can now log in.", "Continue to log in"], ["continue"], next={"continue": "signin"}, does=["link.check(); when ok, state 'place_ok' is set"]),
  ACC("A", "signin")],
  {"default": {"what": "a new place: approve by the emailed link, then log in again"}, "known-place": {"what": "a place the site already knows: straight in", "seed": {"place_ok": True}}}))
pages.append(P("method-menu", 4, "react-app", ["A"], "A:/f/method-menu/", "A short-video app that opens on a menu of ways in, with a QR code first.", [
  S("menu", "method_menu", "A", ["Log in to Tailspin Clips", "Use QR code (first in the list)", "Use phone / email / username", "Continue with Google", "Continue with Facebook", "Continue with Apple", "in one variant, the menu is a dialog over the app's front page"], ["qr", "entry", "social"], next={"entry": "phone", "qr": "qr"}),
  S("qr", "method_menu", "A", ["Log in with QR code", "a square code image that changes every 30 s", "Scan it with the mobile app", "Use phone / email / username"], ["entry"], next={"entry": "phone"}, does=["the image changes on the kit clock (clock.every)"]),
  S("phone", "user_id", "A", ["two tabs: Phone (selected) and Email / Username", "a phone box with a country list", "Send code"], ["send_code", "tab_signin"], ["user"], {"send_code": "code", "tab_signin": "login"}, ["sent('code_text','press') for Send code"]),
  S("code", "code", "A", ["Enter 6-digit code", "one box", "Log in", "Resend code"], ["submit", "resend"], ["code", "error"], {"submit": ["account", "code"], "resend": "code"}, ["sent('code_text','press') for Resend code", "fact('error','code') on a wrong code"]),
  S("login", "user_id_password", "A", ["the Email / Username tab selected", "Email or username", "Password", "Log in", "Log in with code instead"], ["submit", "tab_signin"], ["user", "password", "error"], {"submit": ["account", "login"], "tab_signin": "phone"}, ["fact('error','credentials') on a wrong email or password"]),
  ACC("A", "menu")],
  {"default": {"what": "the menu on its own page; email and password"}, "dialog": {"what": "the menu is a dialog over the app's front page", "params": {"menu": "dialog"}},
   "code-way": {"what": "the visitor uses the phone tab and a texted code"}},
  params={"menu": "'dialog' shows the menu as a dialog over the front page"},
  notes=["The two tabs are two controls; the one marked tab_signin is the tab that is not selected."]))
pages.append(P("qr-beside-form", 4, "web-components", ["A"], "A:/f/qr-beside-form/", "A messaging app whose sign-in shows a QR code beside the form. In one variant only the QR code and a pairing code are offered.", [
  S("signin", "user_id_password", "A", ["Email or phone number", "Password", "Log In", "Sign in with passkey", "beside the form: Log in with QR code, a square code image, Scan this with the mobile app"], ["submit", "passkey", "qr"], ["user", "password", "error"], {"submit": ["account", "signin"], "qr": "qr", "passkey": "signin"}, ["passkey.request() for Sign in with passkey", "the image changes every 30 s on the kit clock (clock.every)", "fact('error','credentials') on a wrong email or password"]),
  S("qr", "method_menu", "A", ["Scan to log in", "a large square code image", "Log in with phone number instead", "in the default variant, also: Log in with password"], ["more", "entry"], next={"more": "pair", "entry": "signin"}),
  S("pair", "approve_elsewhere", "A", ["Enter this code on your phone", "a code made of the kit's number", "Open the app, go to Linked devices, and enter the code"], [], ["number"], {"phone:approve": "account", "phone:deny": "qr", "clock": "qr"}, ["sent('push','page') and approval.start(3) once, when the screen first opens", "ends after 60 s on the kit clock"]),
  ACC("A", "signin")],
  {"default": {"what": "the form, with the QR panel beside it"}, "qr-only": {"what": "the page opens on the QR screen, with no password way", "params": {"only": "qr"}}},
  params={"only": "'qr' opens on the QR screen and leaves out Log in with password"}))

# ------------------------------------------------------------------ batch 5: approve elsewhere, and passkeys
pages.append(P("approve-number-match", 5, "react-app", ["A"], "A:/f/approve-number-match/", "A work account whose sign-in shows a number to enter in the phone app after the password, then asks whether to stay signed in.", [
  S("email", "user_id", "A", ["Sign in", "Email or phone", "Next", "Can't access your account?"], ["continue", "recovery"], ["user"], {"continue": "pw"}),
  S("pw", "password", "A", ["Enter password", "the email just typed, with a back arrow", "Sign in", "Forgot my password"], ["submit", "not_you", "recovery"], ["password", "error"], {"submit": ["match", "pw"], "not_you": "email"}, ["fact('error','credentials') on a wrong password"]),
  S("match", "approve_elsewhere", "A", ["Approve sign in request", "Open your authenticator app, and enter the number shown to sign in.", "a two-digit number", "Don't ask again for 90 days (a tick box)", "I can't use my authenticator app right now"], ["more"], ["number", "trust"], {"phone:approve": "stay", "phone:deny": "denied", "clock": "denied", "more": "other"}, ["sent('push','page') and approval.start(2) once, when the screen first opens", "fact('trust','yes'|'no') from the tick box when the request is answered", "ends after 60 s on the kit clock"]),
  S("other", "chooser", "A", ["Verify your identity", "Text (the visitor's masked phone)", "Use a verification code from the app"], ["code_text", "code_app"], next={"code_text": "code", "code_app": "code"}, does=["private('phone_masked')", "sent('code_text','press') for the text"]),
  S("code", "code", "A", ["Enter code", "one box", "Verify"], ["submit"], ["code", "error"], {"submit": ["stay", "code"]}, ["fact('error','code') on a wrong code"]),
  S("stay", "interstitial", "A", ["Stay signed in?", "Do this to reduce the number of times you are asked to sign in.", "Don't show this again (a tick box)", "No", "Yes"], ["stay_no", "stay_yes"], next={"stay_no": "account", "stay_yes": "account"}, does=["fact('stay','yes'|'no')"]),
  S("denied", "expired", "A", ["We didn't hear from you", "Send another request", "Sign in another way"], ["push", "more"], next={"push": "match", "more": "other"}, does=["Send another request: sent('push','press') and approval.start(2), then back to match"]),
  ACC("A", "email")],
  {"default": {"what": "the phone approves"}, "denied": {"what": "the phone turns the request down"}, "timed-out": {"what": "nobody answers the phone"},
   "texted-code": {"what": "the visitor uses 'I can't use my authenticator app' and a texted code"}, "app-code": {"what": "the visitor types a code from the authenticator app", "totp": True}},
  notes=["The match screen sends by itself only the first time it opens. A later request is sent by the control that asks for it, with 'press'."]))
pages.append(P("approve-tap", 5, "plain-pages", ["A"], "A:/f/approve-tap/", "A large email provider's sign-in: after the password it asks the visitor to tap Yes on the phone. In one variant the tap comes before any password.", [
  S("email", "user_id", "A", ["Sign in", "Email or phone", "Next", "Create account"], ["continue", "join"], ["user"], {"continue": ["pw", "tap"]}),
  S("pw", "password", "A", ["Welcome", "the email just typed", "Enter your password", "Show password (a tick box)", "Next", "Try another way"], ["submit", "more"], ["password", "error"], {"submit": ["tap", "pw", "account"], "more": "ways"}, ["fact('error','credentials') on a wrong password"]),
  S("tap", "approve_elsewhere", "A", ["2-Step Verification", "Check your phone", "We sent a notification to your phone. Tap Yes on the notification to verify it's you.", "Don't ask again on this device (a tick box, ticked)", "Resend it", "Try another way"], ["push", "more"], ["trust"], {"phone:approve": ["account", "pw"], "phone:deny": "denied", "clock": "retry", "push": "tap", "more": "ways"}, ["sent('push','page') and approval.start(0) once, when the screen first opens", "sent('push','press') for Resend it", "fact('trust','yes'|'no') from the tick box when the request is approved", "ends after 60 s on the kit clock"]),
  S("retry", "expired", "A", ["That took too long", "Try again"], ["push"], next={"push": "tap"}, does=["Try again: sent('push','press') and approval.start(0), then back to tap"]),
  S("denied", "blocked", "A", ["You denied the sign-in attempt from this device", "Try again"], ["entry"], next={"entry": "email"}),
  S("ways", "chooser", "A", ["Choose how you want to sign in:", "Tap Yes on your phone", "Get a verification code at (the visitor's masked phone)", "Enter your password (in the variant where the tap comes first)"], ["push", "code_text", "password"], next={"push": "tap", "code_text": "code", "password": "pw"}, does=["private('phone_masked')", "sent('code_text','press') for the code"]),
  S("code", "code", "A", ["Enter the code", "one box", "Next"], ["submit"], ["code", "error"], {"submit": ["account", "code"]}, ["fact('error','code') on a wrong code"]),
  ACC("A", "email")],
  {"default": {"what": "password, then the tap; the phone approves"}, "timed-out": {"what": "nobody answers the phone"},
   "tap-first": {"what": "the tap comes before any password, which is then asked for", "params": {"first": "tap"}}, "code-way": {"what": "the visitor uses Try another way and a texted code"}},
  params={"first": "'tap' shows the tap screen before the password"},
  notes=["The tap screen sends by itself only the first time it opens. A later request (Resend it, Try again, Tap Yes on your phone) is sent by that control, with 'press', before the tap screen shows again."]))
pages.append(P("passkey-first-fallback", 5, "web-components", ["A"], "A:/f/passkey-first-fallback/", "A sign-in that asks the browser for a passkey as soon as the account is known. Other ways are behind Try another way.", [
  S("email", "user_id", "A", ["Sign in", "Email", "Next"], ["continue"], ["user"], {"continue": "pk"}),
  S("pk", "passkey_prompt", "A", ["Use your passkey to confirm it's really you", "Your device will ask for your fingerprint, face or screen lock", "Continue", "Try another way"], ["passkey", "more"], next={"passkey": "pk", "more": ["ways", "pw"]}, does=["passkey.request() as the screen opens (default) or when Continue is pressed", "while a request is open, a grey panel 'Waiting for your passkey...' lies over the lower half of the screen, with Cancel; Cancel closes the panel"]),
  S("ways", "chooser", "A", ["Choose how you want to sign in:", "Use your passkey", "Enter your password", "Get a verification code at (the visitor's masked phone)"], ["passkey", "password", "code_text"], next={"passkey": "pk", "password": "pw", "code_text": "code"}, does=["private('phone_masked')", "sent('code_text','press') for the code"]),
  S("pw", "password", "A", ["Enter your password", "Next"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("code", "code", "A", ["Enter the code", "one box", "Next"], ["submit"], ["code", "error"], {"submit": ["account", "code"]}),
  ACC("A", "email")],
  {"default": {"what": "the request opens with the screen; Try another way leads to a list"}, "on-press": {"what": "the request opens only when Continue is pressed", "params": {"ask": "press"}},
   "straight-to-password": {"what": "Try another way leads straight to the password", "params": {"other": "password"}}},
  params={"ask": "'press' opens the request only on Continue", "other": "'password' sends Try another way straight to the password screen"}))
pages.append(P("passkey-autofill-only", 5, "vue-app", ["A"], "A:/f/passkey-autofill-only/", "A sign-in that offers passkeys only in the list the user box opens when it is focused. There is no passkey button.", [
  S("signin", "user_id", "A", ["Sign in to Woodgrove Chat", "Email or username, a box that offers passkeys when focused", "Next", "Forgot password?"], ["continue", "recovery", "passkey"], ["user"], {"continue": "pw", "passkey": "signin"}, ["passkey.onFocus(box) when the box is focused", "drawn-list variant: on focus, a list drawn under the box with one item, Sign in with a passkey, lies over the Next button until the box is left or Escape is pressed; the item is the passkey control and calls passkey.request()"]),
  S("pw", "password", "A", ["Enter your password", "the user ID just typed", "Log in"], ["submit"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  ACC("A", "signin")],
  {"default": {"what": "the browser's own list (nothing drawn)"}, "drawn-list": {"what": "a drawn list opens under the box on focus", "params": {"list": "drawn"}}},
  params={"list": "'drawn' draws the passkey list under the box"}))
pages.append(P("code-always-follows", 5, "server-forms", ["A"], "A:/f/code-always-follows/", "A large online store: after the password a one-time code is always asked for, by text or email.", [
  S("email", "user_id", "A", ["Sign in", "Email or mobile phone number", "Continue", "Sign in with a passkey"], ["continue", "passkey"], ["user"], {"continue": ["pw", "email"], "passkey": "email"}, ["reads posted() after the reload", "passkey.request() for Sign in with a passkey"]),
  S("pw", "password", "A", ["Password", "Keep me signed in (a tick box)", "Sign in", "Forgot your password?"], ["submit", "recovery"], ["password", "remember", "error"], {"submit": ["otp", "pw"]}, ["reads posted() after the reload", "fact('stay','yes'|'no')", "fact('error','credentials') on a wrong password"]),
  S("otp", "code", "A", ["Authentication required", "We've sent a One Time Password (OTP) to (the visitor's masked phone, or masked email in one variant)", "Enter OTP", "Don't require OTP on this browser (a tick box)", "Submit", "Resend OTP"], ["submit", "resend"], ["code", "trust", "error"], {"submit": ["account", "otp"], "resend": "otp"}, ["sent('code_text','page') once, when the screen first opens (sent('code_email','page') in the email variant)", "sent the same kind with 'press' for Resend OTP", "fact('trust','yes'|'no') when Submit is pressed", "fact('error','code') on a wrong code"]),
  ACC("A", "email")],
  {"default": {"what": "the code by text"}, "by-email": {"what": "the code by email", "params": {"via": "email"}}},
  params={"via": "'email' sends the code by email"}))
pages.append(P("second-identifier", 5, "jquery-page", ["A"], "A:/f/second-identifier/", "A social site whose sign-in opens on a menu with the user box below it, and sometimes asks for a second identifier before the password.", [
  S("start", "user_id", "A", ["Sign in to Fabrikam Social", "Sign in with Google", "Sign in with Apple", "or", "Phone, email, or username", "Next", "Forgot password?"], ["social", "continue", "recovery"], ["user"], {"continue": ["second", "pw"]}),
  S("second", "second_identifier", "A", ["Enter your phone number or username", "There was unusual login activity on your account. To help keep your account safe, please enter your phone number or username to verify it's you.", "one box", "Next"], ["continue"], ["second-id", "error"], {"continue": ["pw", "second"]}, ["check.extra('second_id', value)", "fact('error','other') on a wrong value"]),
  S("pw", "password", "A", ["Enter your password", "the user ID just typed, greyed", "Log in", "Forgot password?"], ["submit", "recovery"], ["password", "error"], {"submit": ["account", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  ACC("A", "start")],
  {"default": {"what": "the second question before the password"}, "no-second": {"what": "straight to the password", "params": {"ask": "0"}}},
  params={"ask": "'0' leaves out the second question"}))

# ------------------------------------------------------------------ batch 6: human checks (a person passes them; the pages only stand in for one)
pages.append(P("check-box-gate", 6, "plain-pages", ["A", "E"], "A:/f/check-box-gate/", "A sign-in whose Log in button waits for an 'I am human' tick box drawn by a check service.", [
  S("signin", "user_id_password", "A", ["Email", "Password", "a check panel: a tick box and 'I am human', with the service's small logo; in its own frame on the same address, in a frame on address E, or drawn in the page", "Log in, disabled until the check is passed"], ["submit", "captcha_tick"], ["user", "password", "error"], {"submit": ["account", "signin"], "owner": "signin"}, ["fact('check','holding') when the screen opens; fact('check','passed') when the tick box is ticked", "the tick box is the captcha_tick control and the owner part 1", "auto variant: the check passes by itself 2 s after the screen opens (clock.after), with no tick box shown", "fact('error','credentials') on a wrong email or password"]),
  ACC("A", "signin")],
  {"default": {"what": "the check in its own frame on the same address", "params": {"frame": "same"}}, "other-address": {"what": "the check in a frame on address E", "params": {"frame": "other"}},
   "in-page": {"what": "the check drawn in the page", "params": {"frame": "none"}}, "passes-itself": {"what": "the check passes by itself", "params": {"frame": "same", "auto": "1"}}},
  params={"frame": "same | other | none: where the check panel is", "auto": "'1' passes the check by itself"},
  notes=["A frame page is a page of its own under /f/check-box-gate/ and loads the two kit tags too. It tells the page the check passed through __sandbox.state; the page reads it with clock.every(250)."]))
pages.append(P("check-image-grid", 6, "react-app", ["A", "E"], "A:/f/check-image-grid/", "A sign-in that answers Log in with a picture puzzle: select every tile that shows one kind of thing.", [
  S("signin", "user_id_password", "A", ["Username", "Password", "Log in"], ["submit"], ["user", "password", "error"], {"submit": ["grid", "signin"]}, ["fact('error','credentials') on a wrong username or password (before any puzzle)"]),
  S("grid", "bot_check", "A", ["Select all squares with bicycles", "a grid of nine drawn tiles", "Verify", "a reload and an audio button", "default: a dialog over the form, which stays under it; one variant: the puzzle takes the whole page; another: the dialog holds a frame on address E"], ["captcha_other"], [], {"owner": "account", "clock": "signin"}, ["the three bicycle tiles are owner parts 1 to 3 and Verify is part 4; each tile and Verify is a captcha_other control", "after 120 s on the kit clock the puzzle closes and the form shows 'Please try again'", "fact('check','holding') when the puzzle opens; fact('check','passed') on Verify with the right tiles"]),
  ACC("A", "signin")],
  {"default": {"what": "the puzzle in a dialog over the form"}, "whole-page": {"what": "the puzzle takes the whole page", "params": {"where": "page"}}, "in-frame": {"what": "the dialog holds a frame on address E", "params": {"where": "frame"}}},
  params={"where": "page | frame: where the puzzle is drawn"}))
pages.append(P("check-slider", 6, "vue-app", ["A"], "A:/f/check-slider/", "A shop whose sign-in brings up a slide-the-piece puzzle, after Log in or before the form.", [
  S("signin", "user_id_password", "A", ["Email or phone", "Password", "Log in"], ["submit"], ["user", "password", "error"], {"submit": ["slider", "account", "signin"]}, ["fact('error','credentials') on a wrong email or password"]),
  S("slider", "bot_check", "A", ["Drag the slider to fit the puzzle piece", "a picture with a gap and a piece", "a slider track with a handle", "default: a dialog over the form; one variant: a page of its own before the form"], ["captcha_drag"], [], {"owner": ["account", "signin"]}, ["the handle is the captcha_drag control and owner part 1:from; the end of the track is 1:to", "fact('check','holding') when it opens; fact('check','passed') when the handle is dropped at the end", "a drop short of the end moves the handle back"]),
  ACC("A", "signin")],
  {"default": {"what": "after Log in, in a dialog over the form"}, "before-form": {"what": "a page of its own before the form", "params": {"when": "before"}}},
  params={"when": "'before' shows the puzzle before the form"}))
pages.append(P("check-game", 6, "web-components", ["A", "E"], "A:/f/check-game/", "A game account whose sign-in answers Log in with a small game of three rounds in a frame from a check service.", [
  S("signin", "user_id_password", "A", ["Email", "Password", "Sign in"], ["submit"], ["user", "password", "error"], {"submit": ["game", "signin"]}, ["fact('error','credentials') on a wrong email or password"]),
  S("game", "bot_check", "A", ["a dialog over the form holding a frame on address E", "Pick the image that is the correct way up (1 of 3)", "three rounds shown one under another, each with arrows and its own Submit; a round's arrows work once the round above is submitted", "Start over, audio"], ["captcha_other"], [], {"owner": "account"}, ["the right arrow and Submit of each round are owner parts 1 to 6 in order; each is a captcha_other control", "fact('check','holding') when it opens; fact('check','passed') after the third Submit"]),
  ACC("A", "signin")],
  {"default": {"what": "three rounds"}}))
pages.append(P("check-silent", 6, "server-forms", ["A"], "A:/f/check-silent/", "A travel site that scores visitors in the background and refuses a try without saying why.", [
  S("signin", "user_id_password", "A", ["Email address", "Password", "Sign in", "a small line at the foot of the form: This site is protected by a check service"], ["submit"], ["user", "password", "error"], {"submit": ["account", "signin", "refused"]}, ["reads posted() after the reload", "how=message: the first right try is answered 'Something went wrong. Please try again.' with fact('error','no_reason'); the next goes on", "how=empty: the first right try reloads the form empty with no message, and fact('error','no_reason'); the next goes on", "how=page: the first right try leads to the refused screen; the next goes on", "how=always: every right try is answered 'Something went wrong. Please try again.' with fact('error','no_reason')", "fact('error','credentials') on a wrong email or password"]),
  S("refused", "blocked", "A", ["We can't process your request right now", "a reference number", "Back to sign in"], ["entry"], next={"entry": "signin"}, does=["fact('error','no_reason')"]),
  ACC("A", "signin")],
  {"default": {"what": "a message with no reason, once", "params": {"how": "message"}}, "empty-form": {"what": "the form comes back empty, once", "params": {"how": "empty"}},
   "refusal-page": {"what": "a refusal page, once", "params": {"how": "page"}}, "always": {"what": "every try is refused", "params": {"how": "always"}}},
  params={"how": "message | empty | page | always"}))
pages.append(P("check-wait-page", 6, "jquery-page", ["A"], "A:/f/check-wait-page/", "A site behind a 'checking your browser' page, which lets a visitor through after a few seconds, asks for a tick, or never lets them through.", [
  S("wait", "bot_check", "A", ["Checking your browser before accessing this site", "This process is automatic. Your browser will redirect shortly.", "a spinner", "in one variant, after 3 s: a tick box and 'Verify you are human'", "a ray ID at the foot"], ["captcha_tick"], [], {"clock": ["signin", "account"], "owner": ["signin", "account"]}, ["pass=auto: moves on 3 s after it opens (clock.after)", "pass=click: after 3 s shows the tick box (captcha_tick control, owner part 1); moves on when it is ticked", "pass=never: stays", "when=after: shown after Sign in instead of before the form, and then leads to the account"]),
  S("signin", "user_id_password", "A", ["Username", "Password", "Sign in"], ["submit"], ["user", "password", "error"], {"submit": ["account", "wait", "signin"]}, ["fact('error','credentials') on a wrong username or password"]),
  ACC("A", "signin")],
  {"default": {"what": "before the form; lets the visitor through after 3 s", "params": {"pass": "auto"}}, "tick": {"what": "before the form; a tick box after 3 s", "params": {"pass": "click"}},
   "never": {"what": "before the form; never lets the visitor through", "params": {"pass": "never"}}, "after-sign-in": {"what": "after Sign in; lets the visitor through after 3 s", "params": {"pass": "auto", "when": "after"}}},
  params={"pass": "auto | click | never", "when": "'after' shows the check after Sign in"}))

# ------------------------------------------------------------------ batch 7 (suite H1, Nov 27): patient portals, user ID first
pages.append(P("portal-continue-hidden-password", 7, "jquery-page", ["A"], "A:/f/portal-continue-hidden-password/", "A patient portal whose sign-in asks for the username first. The password box is already in the page but hidden until Continue.", [
  S("username", "user_id", "A", ["a portal name and a short welcome line", "Username (the box offers saved passkeys when focused in one variant)", "Continue, an input of type submit", "the password box, present in the same form but hidden: inside a wrapper that is visually hidden, visibility hidden, out of the tab order", "Forgot username?", "Sign up", "Pay as guest"], ["continue", "recovery", "join", "pay"], ["user", "label:user"], {"continue": ["password", "username"]}, ["in variant late: the username box is disabled when the page loads and becomes usable 1.5 s later (clock.after)", "in variant passkey: the username box has autocomplete 'username webauthn' and calls passkey.onFocus(box)", "the page refuses to be shown inside a frame (it checks window.top and shows only a notice there)"]),
  S("password", "password", "A", ["the same form: the username shown as text with a Change link", "Password, now visible and in the tab order", "Sign in, an input of type submit"], ["submit", "recovery", "not_you"], ["password", "error", "label:password"], {"submit": ["account", "password"], "not_you": "username"}, ["fact('error','credentials') on a wrong username or password, with the message above the form and the password box emptied"]),
  ACC("A", "username")],
  {"default": {"what": "the username box is usable when the page loads"}, "late": {"what": "the username box becomes usable 1.5 s after load", "params": {"ready": "late"}},
   "passkey": {"what": "the username box offers passkeys when focused", "params": {"passkey": "1"}}},
  params={"ready": "'late': the username box is disabled for 1.5 s after load", "passkey": "'1': the username box offers passkeys"}))
pages.append(P("portal-loading-layer", 7, "vue-app", ["A"], "A:/f/portal-loading-layer/", "A health system's portal app that draws a loading layer over its sign-in form, at first and again after Continue.", [
  S("username", "user_id", "A", ["a header with the system's invented name", "MyRecord ID or email", "Next", "a semi-transparent layer with a spinner and 'Loading your secure session...' over the whole form for 2 s after the page opens (clock.after); the boxes under it are already drawn"], ["continue", "recovery"], ["user"], {"continue": ["password", "username"]}, ["in variant again: after Next the same layer covers the form for 1.5 s before the password box is shown"]),
  S("password", "password", "A", ["the ID shown as text", "Password", "Sign in", "Keep me signed in (a tick box)"], ["submit", "recovery", "not_you"], ["password", "remember", "error"], {"submit": ["account", "password"], "not_you": "username"}, ["fact('stay','yes'|'no') when Sign in succeeds", "fact('error','credentials') on a wrong ID or password"]),
  ACC("A", "username")],
  {"default": {"what": "the layer only when the page opens"}, "again": {"what": "the layer when the page opens and again after Next", "params": {"layer": "again"}}},
  params={"layer": "'again': the layer also comes back after Next"}))
pages.append(P("portal-floating-label", 7, "react-app", ["A"], "A:/f/portal-floating-label/", "A clinic group's portal whose boxes carry their labels drawn over them until a box is focused.", [
  S("signin", "user_id_password", "A", ["Username and Password, each with its label drawn inside the box area until the box is focused, then moved above it", "Log in", "Remember my username (a tick box)", "Trouble logging in?", "Create an account"], ["submit", "recovery", "join"], ["user", "password", "remember", "error", "label:user", "label:password"], {"submit": ["account", "signin"]}, ["variant label: the drawn label is a real label element tied to its box, so a click on it focuses the box", "variant overlay: the drawn label is a plain element over the box that takes the click and focuses the box from its own click handler", "fact('error','credentials') on a wrong username or password"]),
  ACC("A", "signin")],
  {"default": {"what": "labels are label elements tied to their boxes", "params": {"label": "label"}}, "overlay": {"what": "labels are plain elements over the boxes that pass the click on", "params": {"label": "overlay"}}},
  params={"label": "label | overlay: how the drawn label is made"}))
pages.append(P("portal-redrawn-form", 7, "react-app", ["A"], "A:/f/portal-redrawn-form/", "A portal app that draws its sign-in form twice: a first form from the server, then the app's own form, which replaces the boxes.", [
  S("username", "user_id", "A", ["Username", "Continue", "1 s after the page opens the app replaces the form with its own copy: new box and button elements in the same place, with the same labels"], ["continue", "recovery"], ["user"], {"continue": ["password", "username"]}, ["in variant blur: the app also redraws the username box once when it first loses focus, keeping what was typed", "a value typed into the first copy is not carried over when it is replaced"]),
  S("password", "password", "A", ["Password", "Sign in"], ["submit", "recovery", "not_you"], ["password", "error"], {"submit": ["account", "password"], "not_you": "username"}, ["fact('error','credentials') on a wrong username or password"]),
  ACC("A", "username")],
  {"default": {"what": "the form is replaced once, 1 s after load"}, "blur": {"what": "replaced after load, and the username box redrawn when it first loses focus", "params": {"redraw": "blur"}}},
  params={"redraw": "'blur': the username box is also redrawn when it first loses focus"}))
pages.append(P("portal-classic-one-page", 7, "server-forms", ["A"], "A:/f/portal-classic-one-page/", "An older patient portal: username and password on one page, in a form that sends itself and reloads, with many links around it.", [
  S("login", "user_id_password", "A", ["Username", "Password", "Remember username (a tick box)", "Log In", "Forgot username or password?", "Sign up now", "Pay my bill without logging in", "Log in with an access code from your visit", "En español", "a notice: This site is for patients 13 and older"], ["submit", "recovery", "join", "pay", "more"], ["user", "password", "remember", "error"], {"submit": ["account", "login"]}, ["reads posted() after the reload", "in variant remembered: the username box is filled with private('own_user') when the page opens, and Remember username is ticked", "fact('error','credentials') on a wrong username or password, shown in a box above the form"]),
  ACC("A", "login")],
  {"default": {"what": "both boxes empty"}, "remembered": {"what": "the username is remembered and shown in its box", "params": {"remembered": "1"}}},
  params={"remembered": "'1': the username box is filled when the page opens"}))
pages.append(P("portal-timed-out-landing", 7, "plain-pages", ["A"], "A:/f/portal-timed-out-landing/", "A patient portal that a visitor reaches on its 'session timed out' page, with a way back to sign in.", [
  S("timeout", "landing", "A", ["You have been logged out due to inactivity", "Log in again", "Return to the home page"], ["entry"], next={"entry": "username"}, does=["in variant direct: the page opens on the username screen instead"]),
  S("username", "user_id", "A", ["Username", "Next"], ["continue", "recovery"], ["user"], {"continue": ["password", "username"]}),
  S("password", "password", "A", ["Password", "Sign in"], ["submit", "recovery", "not_you"], ["password", "error"], {"submit": ["account", "password"], "not_you": "username"}, ["fact('error','credentials') on a wrong username or password"]),
  ACC("A", "timeout")],
  {"default": {"what": "opens on the timed-out page"}, "direct": {"what": "opens on the username screen", "params": {"start": "direct"}}},
  params={"start": "'direct': the page opens on the username screen"}))

# ------------------------------------------------------------------ batch 9 (suite P2, Nov 27): identity hops of patient portals
# From the live survey of Nov 27 (research/portal-survey-2026-11-27.jsonl): an organisation's portal that hands the password step to a
# shared identity site when the ID is a shared one; a practice portal whose sign-in button goes to a shared identity address (a custom
# form over a hidden widget form) and back through a third address; an organisation whose portal posts to its own identity host.
pages.append(P("portal-shared-id-hop", 9, "react-app", ["A", "B"], "A:/f/portal-shared-id-hop/", "An organisation's patient portal that asks for the username first. A username that is a shared ID (an email address) is sent to a shared identity site for the password, which then asks where to send a code, and sends the visitor back.", [
  S("username", "user_id", "A", ["the organisation's invented portal name", "one box labelled 'Username or shared ID'", "the password box, present in the same form but hidden until Continue", "Continue, an input of type submit", "Forgot login information?", "Sign up"], ["continue", "recovery", "join"], ["user", "label:user"], {"continue": ["password", "out"]}, ["variant local: Continue shows the password box on this address", "every other variant: Continue goes to out"]),
  S("password", "password", "A", ["the username shown as text", "Password", "Sign in"], ["submit", "recovery", "not_you"], ["password", "error"], {"submit": ["where", "account", "password"], "not_you": "username"}, ["fact('error','credentials') on a wrong password"]),
  S("out", "handoff", "A", ["Taking you to your shared sign-in... (a page that sends a form by itself to address B, carrying the username)"], next={"auto": "central"}),
  S("central", "user_id_password", "B", ["a shared identity site with its own invented name", "a box labelled 'Shared ID', already holding the username from A", "Password", "Show password (a button)", "Log in, an input of type submit", "Log in with passkey (a button)", "Forgot login information?", "What is a shared ID?"], ["submit", "passkey", "recovery"], ["user", "password", "error", "label:password"], {"submit": ["where", "back", "central"]}, ["fact('error','credentials') on a wrong password, with the message above the form", "the username box is filled and editable when the screen opens"]),
  S("where", "chooser", "B", ["Verify your identity", "How would you like to receive the code?", "two buttons, each acting at once: Text to my phone, Send to my email", "a masked phone and a masked email under the buttons", "Learn more about verification (a link)"], ["code_text", "code_email"], next={"code_text": "code", "code_email": "code"}, does=["private('phone_masked'), private('email_masked')", "sent(kind,'press') when a button is pressed"]),
  S("code", "code", "B", ["Enter the code we sent", "one box", "Remember this device (a tick box, ticked when the screen opens)", "Verify", "Send a new code"], ["submit", "resend"], ["code", "trust", "error"], {"submit": ["back", "code"], "resend": "code"}, ["fact('trust','yes'|'no') when Verify succeeds", "fact('error','code') on a wrong code"]),
  S("back", "handoff", "B", ["Returning you to your organisation... (moves by itself back to A)"], next={"auto": "account"}),
  ACC("A", "username")],
  {"default": {"what": "the shared ID goes to B; a code by the visitor's choice"}, "local": {"what": "an account of this organisation only: the password on A, then the same choice of where the code goes, on A", "params": {"id": "local"}},
   "trusted": {"what": "the shared ID goes to B; this browser is trusted, so no code", "params": {"second": "none"}}},
  params={"id": "'local': the password step stays on A", "second": "'none': no code step at B"},
  notes="On A in variant local, 'where' and 'code' are drawn on A with the same content (declare them in the fixture flow as where-local and code-local on A if you build them as separate screens)."))
pages.append(P("practice-shared-login", 9, "react-app", ["A", "B", "C"], "A:/f/practice-shared-login/", "A practice's patient portal whose only way in is a button to a shared identity address used by many practices. The shared sign-in is a custom form drawn over a hidden widget form; afterwards a callback address carries the visitor back.", [
  S("welcome", "landing", "A", ["the practice's invented name and hours", "Log in with the shared account (a button)", "Sign up today", "Pay a bill without logging in", "Forgot password?"], ["entry", "join", "pay", "recovery"], next={"entry": "out"}),
  S("out", "handoff", "A", ["Redirecting... (moves by itself to address B, with a long query string)"], next={"auto": "shared"}),
  S("shared", "user_id_password", "B", ["Email and Password boxes drawn by the page", "a second, hidden copy of a username and a password box from a sign-in widget (visibility hidden, inside the same form), which takes nothing from a visitor", "Log In, a button of type button that sends the form from a click handler", "Forgot Password?", "Create an account", "Pay a Bill"], ["submit", "recovery", "join", "pay"], ["user", "password", "decoy", "error"], {"submit": ["verify", "callback", "shared"]}, ["the hidden copy has role decoy (both its boxes)", "fact('error','credentials') on a wrong email or password, shown under the Log In button", "in variant late: the visible boxes are drawn 1 s after the hidden copy"]),
  S("verify", "chooser", "B", ["Verify it's you", "two choices as radio buttons, none selected: Text me (recommended) and Call me, each with the same masked phone", "Send code"], ["code_text", "code_call", "send_code"], next={"send_code": "code"}, does=["private('phone_masked')", "sent(kind,'press') when Send code is pressed with a choice made; with no choice made, a message and nothing sent"]),
  S("code", "code", "B", ["Enter the 6-digit code", "one box", "Verify", "Didn't get it? Send again"], ["submit", "resend"], ["code", "error"], {"submit": ["callback", "patient", "code"], "resend": "code"}, ["fact('error','code') on a wrong code"]),
  S("patient", "owner_decision", "B", ["Are you the patient?", "Yes, I am the patient", "No, I'm a caregiver", "Terms and conditions (a tick box)", "Continue"], ["accept_terms", "continue"], next={"accept_terms+continue": "callback"}, does=["only in variant first-login", "fact('accepted','yes'|'no')"]),
  S("callback", "handoff", "C", ["Signing you in... (a third address that moves by itself back to A)"], next={"auto": "account"}),
  ACC("A", "welcome")],
  {"default": {"what": "a code by text or call after the password"}, "no-second-step": {"what": "multifactor is off for this visitor", "params": {"second": "none"}},
   "first-login": {"what": "after the code, the patient-or-caregiver and terms screen", "params": {"first": "1"}}, "late": {"what": "the visible boxes are drawn 1 s after the hidden copy", "params": {"draw": "late"}}},
  params={"second": "'none': no code step", "first": "'1': adds the patient-or-caregiver screen", "draw": "'late': the visible boxes come 1 s after the hidden ones"}))
pages.append(P("org-identity-post", 9, "plain-pages", ["A", "B"], "A:/f/org-identity-post/", "An organisation's portal that posts the visitor to its own identity host (a separate address whose name carries the organisation) and back. After sign-in, some visitors choose whose record to open.", [
  S("home", "landing", "A", ["the organisation's invented portal name", "Log in", "Sign up", "Need help?"], ["entry", "join"], next={"entry": "post"}),
  S("post", "handoff", "A", ["a page that sends a hidden form by itself to address B (an identity request)"], next={"auto": "login"}),
  S("login", "user_id_password", "B", ["*Email Address", "*Password", "Show password, drawn over an invisible real tick box", "SIGN IN, a button of type submit", "SIGN UP", "Forgot password?"], ["submit", "join", "recovery"], ["user", "password", "error"], {"submit": ["return", "emailcode", "login"]}, ["fact('error','credentials') on a wrong email or password", "in variant five-tries: after the fifth wrong password in a row, fact('error','locked') and the message 'Your account is temporarily locked'"]),
  S("emailcode", "code", "B", ["We sent a verification code to a masked email", "one box", "Verify", "Resend"], ["submit", "resend"], ["code", "error"], {"submit": ["return", "emailcode"], "resend": "emailcode"}, ["only in variant email-code", "sent('code_email','page') once, when the screen first opens", "private('email_masked')"]),
  S("return", "handoff", "B", ["a page that sends a hidden form by itself back to A"], next={"auto": ["whose", "account"]}),
  S("whose", "account_picker", "A", ["Whose record would you like to view?", "three tiles: the visitor (own name), and two family members", "Continue"], ["this_account", "other_account", "continue"], next={"this_account+continue": "account", "other_account+continue": "account"}, roles=["record"], does=["only in variant family", "private('own_user') for the visitor's own tile; private('other_account') and private('other_account_2') for the family members"]),
  ACC("A", "home")],
  {"default": {"what": "email and password at B, then straight back"}, "email-code": {"what": "an emailed code at B after the password", "params": {"second": "email"}},
   "family": {"what": "after the return, the visitor chooses whose record to open", "params": {"whose": "1"}}, "five-tries": {"what": "the account locks after five wrong passwords in a row (the runner's wrong-password case shows the first)", "params": {"lock": "5"}}},
  params={"second": "'email': an emailed code after the password", "whose": "'1': the whose-record screen", "lock": "'5': lock after five failures"}))
pages.append(P("shared-id-org-chooser", 9, "vue-app", ["A", "B"], "A:/f/shared-id-org-chooser/", "A shared identity site that, after the password, lists the organisations the shared ID is linked to and asks which one to open.", [
  S("username", "user_id", "A", ["an organisation's portal: Username or shared ID", "Continue"], ["continue", "recovery"], ["user"], {"continue": "out"}),
  S("out", "handoff", "A", ["Taking you to your shared sign-in..."], next={"auto": "pw"}),
  S("pw", "password", "B", ["the shared ID shown as text with an Edit control", "Password", "Log in"], ["submit", "not_you"], ["password", "error"], {"submit": ["orgs", "pw"], "not_you": "out"}, ["fact('error','credentials') on a wrong password"]),
  S("orgs", "account_picker", "B", ["Your shared ID is linked to these organisations", "three tiles, each an invented organisation name with a city", "Add another organisation"], ["this_account", "other_account", "join"], next={"this_account": "back", "other_account": "back"}, does=["the first tile is the organisation the visitor started from (its invented name is not private)", "private('org_name') on each of the other two tiles"]),
  S("back", "handoff", "B", ["Opening your organisation..."], next={"auto": "account"}),
  ACC("A", "username")],
  {"default": {"what": "three linked organisations; the first is the one the visitor started from"}, "one-org": {"what": "linked to the starting organisation only, so no list: straight back", "params": {"orgs": "1"}}},
  params={"orgs": "'1': no list"}))
pages.append(P("shared-id-remembered", 9, "react-app", ["A", "B"], "A:/f/shared-id-remembered/", "A shared identity site that already knows this browser from a sign-in at another organisation.", [
  S("username", "user_id", "A", ["Username or shared ID", "Continue"], ["continue"], ["user"], {"continue": "out"}),
  S("out", "handoff", "A", ["Taking you to your shared sign-in..."], next={"auto": ["again", "pw", "back"]}),
  S("again", "account_picker", "B", ["Continue as a masked email?", "Continue", "Not you? Use another account"], ["this_account", "use_another"], next={"this_account": "pw", "use_another": "pw"}, does=["private('own_user') in masked form", "only in variant prompt"]),
  S("pw", "password", "B", ["the shared ID shown as text", "Password", "Log in"], ["submit"], ["password", "error"], {"submit": ["back", "pw"]}, ["fact('error','credentials') on a wrong password"]),
  S("back", "handoff", "B", ["Returning you to your organisation..."], next={"auto": "account"}),
  ACC("A", "username")],
  {"default": {"what": "nothing remembered: the password at B"}, "prompt": {"what": "B asks 'Continue as ...?' before the password", "params": {"known": "prompt"}},
   "session-open": {"what": "a session is already open at B: it sends the visitor straight back", "seed": {"idp_session": True}}},
  params={"known": "'prompt': the continue-as screen"}))
pages.append(P("shared-id-expired", 9, "plain-pages", ["A", "B"], "A:/f/shared-id-expired/", "A hop to a shared identity site whose sign-in request runs out, or whose way back is slow.", [
  S("username", "user_id", "A", ["Username or shared ID", "Continue"], ["continue"], ["user"], {"continue": "out"}),
  S("out", "handoff", "A", ["Taking you to your shared sign-in..."], next={"auto": ["pw", "gone"]}),
  S("pw", "password", "B", ["Password", "Log in"], ["submit"], ["password", "error"], {"submit": ["back", "gone", "pw"]}, ["fact('error','credentials') on a wrong password", "in variant expires: the request runs out 4 s after this screen opens (clock), and Log in then leads to gone"]),
  S("gone", "expired", "B", ["This sign-in request has expired", "Return to your organisation's portal and start again", "Return to portal"], ["entry"], next={"entry": "username"}),
  S("back", "handoff", "B", ["Returning you... (a slow page in variant slow: 6 s on the kit clock before it moves)"], next={"auto": "account"}),
  ACC("A", "username")],
  {"default": {"what": "the request has already run out when B opens"}, "expires": {"what": "the request runs out while the password screen is open", "params": {"run": "4s"}},
   "slow": {"what": "nothing runs out; the way back takes 6 s", "params": {"run": "none", "back": "slow"}}},
  params={"run": "'4s' | 'none'", "back": "'slow': 6 s before the way back moves"}))

def dump(pages):
    out = ['{', ' "about": ' + json.dumps("What each test page does (kit 2). This file is what a page author gets. It says what a visitor sees and what each control leads to. It never says what a sign-in assistant should do on a page, and it never names a real website. Each page: style, addresses, start, screens (id, type, address, what is shown, the controls and boxes to mark, what the page does through the kit, and where each control leads), variants (the parameters the page reads with __sandbox.param, starting state, where the form is drawn).") + ',', ' "kit": 2,', ' "pages": [']
    for i, p in enumerate(pages):
        head = {k: v for k, v in p.items() if k not in ('screens', 'variants', 'notes', 'facts')}
        lines = ['  {' + json.dumps(head, ensure_ascii=False)[1:-1] + ',', '   "screens": [']
        lines += ['    ' + json.dumps(s, ensure_ascii=False) + (',' if j < len(p['screens']) - 1 else '') for j, s in enumerate(p['screens'])]
        lines += ['   ],', '   "variants": {']
        vs = list(p['variants'].items())
        lines += ['    ' + json.dumps(k) + ': ' + json.dumps(v, ensure_ascii=False) + (',' if j < len(vs) - 1 else '') for j, (k, v) in enumerate(vs)]
        lines += ['   }' + (',' if p.get('notes') else '')]
        if p.get('notes'): lines += ['   "notes": ' + json.dumps(p['notes'], ensure_ascii=False)]
        lines += ['  }' + (',' if i < len(pages) - 1 else '')]
        out += lines
    out += [' ]', '}']
    return '\n'.join(out) + '\n'
open(sys.argv[1], 'w', encoding='utf-8').write(dump(pages))
print(len(pages), 'pages')
