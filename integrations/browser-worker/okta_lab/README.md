# Okta adapter browser battery (vault, worker 1.5.0)

Runs the installed vault driver (`../vault_driver.cjs` with `../okta_flow.cjs`) exactly as the worker does, against Okta's
real sign-in widget in a real Chrome. A stand-in Okta server (`standin.cjs`) answers with Okta's own sample answers.

    cd integrations/browser-worker/okta_lab
    npm install            # the widget (7.53.0) and playwright-core; node_modules is not committed
    npm test               # 10 cases, about a minute; needs Google Chrome (CHROME_PATH to override)

The cases: Identity Engine (user ID first; text, voice, e-mail and app codes; wrong code; wrong password; FastPass, push,
access denied, required and optional set-up) and Classic (SMS from the factor list with "Send code"; Okta Verify's
"Or enter code"; wrong password), plus a check that nothing typed or sent comes back out of the driver.
