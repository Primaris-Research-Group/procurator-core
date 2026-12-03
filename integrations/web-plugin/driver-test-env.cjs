// Test-only helper (0.38.6). runner.cjs loads the Playwright driver on its first line, from
// PROCURATOR_PLAYWRIGHT_PATH or the container's own /app path. A test that only reads the driver's source, or
// exercises a pure function in it, should not need a real browser library — and on a Mac with no such variable
// set it would fail to load at all. That is how runner.scope.test.cjs broke the deploy gate on 2026-11-19.
//
// Require this BEFORE requiring runner.cjs. It leaves a real driver path alone and otherwise points at a stub.
// Tests that actually drive a browser (runner.test.cjs) still need the real thing and a Chromium.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const set = process.env.PROCURATOR_PLAYWRIGHT_PATH;
if (!set || !fs.existsSync(set)) {
  const home = path.join(os.homedir(), 'Procurator/browser/node/node_modules/playwright-core');
  if (fs.existsSync(home)) {
    process.env.PROCURATOR_PLAYWRIGHT_PATH = home;            // the real driver, where the worker keeps it
  } else {
    const stub = path.join(os.tmpdir(), 'procurator-driver-stub');
    fs.mkdirSync(stub, { recursive: true });
    fs.writeFileSync(path.join(stub, 'index.js'), 'module.exports={chromium:{}};\n');
    fs.writeFileSync(path.join(stub, 'package.json'), '{"name":"playwright-core-stub","main":"index.js"}\n');
    process.env.PROCURATOR_PLAYWRIGHT_PATH = stub;
  }
}
// 0.39.0: tests that drive a real browser (runner.identity.test.cjs) ask here for a Chrome. PROCURATOR_TEST_CHROME wins;
// otherwise the Chrome the owner's machines already have. None found: those tests skip and say so.
function chromePath() {
  if (process.env.PROCURATOR_SKIP_BROWSER_TESTS) return null;   // the owner's way past them: PROCURATOR_SKIP_BROWSER_TESTS=1 bash bin/deploy-procurator-web.sh
  const candidates = [process.env.PROCURATOR_TEST_CHROME,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  return candidates.find(p => p && fs.existsSync(p)) || null;
}
module.exports = { driverPath: process.env.PROCURATOR_PLAYWRIGHT_PATH, chromePath };
