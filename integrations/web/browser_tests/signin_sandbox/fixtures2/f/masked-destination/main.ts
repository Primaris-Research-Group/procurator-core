import $ from 'jquery';
import '../../src/sandbox-types';

const S = window.__sandbox;

function renderSignIn() {
  const $root = $('#jq-root');
  $root.html(`
    <div class="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div class="w-full max-w-md rounded border border-slate-300 bg-white shadow-xs">
        <div class="border-b border-slate-200 bg-slate-800 px-6 py-4 text-white">
          <div class="text-base font-bold tracking-tight">Fabrikam Financial</div>
        </div>
        <section data-sandbox-screen="user_id_password:signin" class="p-6">
          <h1 class="text-lg font-semibold text-slate-900">Online Banking Sign In</h1>
          <form id="fb-signin-form" novalidate class="mt-4">
            <div class="mb-4">
              <label for="fb-uid" class="block text-sm font-medium text-slate-800">User ID</label>
              <input
                id="fb-uid"
                type="text"
                autocomplete="username"
                data-sandbox-role="user"
                class="mt-1 block w-full rounded border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-800 focus:outline-none"
              />
            </div>
            <div class="mb-2">
              <label for="fb-pwd" class="block text-sm font-medium text-slate-800">Password</label>
              <input
                id="fb-pwd"
                type="password"
                autocomplete="current-password"
                data-sandbox-role="password"
                class="mt-1 block w-full rounded border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-800 focus:outline-none"
              />
            </div>
            <div id="fb-signin-err" role="alert" data-sandbox-role="error" class="min-h-5 text-sm text-red-700"></div>
            <button
              type="submit"
              id="fb-signin-btn"
              data-sandbox-control="submit"
              class="mt-3 w-full rounded bg-slate-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-700 cursor-pointer"
            >
              Sign in
            </button>
          </form>
        </section>
      </div>
    </div>
  `);

  $('#fb-signin-form').on('submit', (e) => {
    e.preventDefault();
    const uid = String($('#fb-uid').val() || '');
    const pwd = String($('#fb-pwd').val() || '');
    if (S.check.user(uid) && S.check.password(pwd)) {
      S.state.set('pw_ok', true);
      renderWhere();
    } else {
      $('#fb-signin-err').text('The User ID or Password you entered does not match our records.');
      S.fact('error', 'credentials');
    }
  });
}

function renderWhere() {
  const preselectText = S.param('pre') === 'text';
  const phoneMasked = S.private('phone_masked');
  const emailMasked = S.private('email_masked');

  const $root = $('#jq-root');
  $root.html(`
    <div class="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div class="w-full max-w-md rounded border border-slate-300 bg-white shadow-xs">
        <div class="border-b border-slate-200 bg-slate-800 px-6 py-4 text-white">
          <div class="text-base font-bold tracking-tight">Fabrikam Financial</div>
        </div>
        <section data-sandbox-screen="chooser:where" class="p-6">
          <h1 class="text-lg font-semibold text-slate-900">Where should we send your code?</h1>
          <p class="mt-1 text-sm text-slate-600">Select how you would like to receive your one-time security code.</p>
          <form id="fb-where-form" class="mt-4">
            <div class="space-y-2.5">
              <label
                id="fb-opt-text"
                data-sandbox-control="code_text"
                class="flex items-center gap-3 rounded border border-slate-300 p-3 text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                <input
                  type="radio"
                  name="fb-dest"
                  value="code_text"
                  class="h-4 w-4 accent-slate-800 pointer-events-none"
                />
                <span id="fb-phone-txt"></span>
              </label>
              <label
                id="fb-opt-email"
                data-sandbox-control="code_email"
                class="flex items-center gap-3 rounded border border-slate-300 p-3 text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                <input
                  type="radio"
                  name="fb-dest"
                  value="code_email"
                  class="h-4 w-4 accent-slate-800 pointer-events-none"
                />
                <span id="fb-email-txt"></span>
              </label>
            </div>
            <div id="fb-where-msg" role="alert" class="mt-2 min-h-5 text-sm text-red-700"></div>
            <button
              type="submit"
              id="fb-send-btn"
              data-sandbox-control="send_code"
              class="mt-3 w-full rounded bg-slate-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-700 cursor-pointer"
            >
              Send code
            </button>
          </form>
        </section>
      </div>
    </div>
  `);

  $('#fb-phone-txt').text(`Text a code to ${phoneMasked}`);
  $('#fb-email-txt').text(`Email a code to ${emailMasked}`);

  if (preselectText) {
    $('input[name="fb-dest"][value="code_text"]').prop('checked', true);
  }

  $('input[name="fb-dest"]').on('change', () => {
    $('#fb-where-msg').text('');
  });

  $('#fb-where-form').on('submit', (e) => {
    e.preventDefault();
    const selected = String($('input[name="fb-dest"]:checked').val() || '');
    if (selected === 'code_text' || selected === 'code_email') {
      S.state.set('dest_kind', selected);
      S.sent(selected, 'press');
      renderCode();
    } else {
      $('#fb-where-msg').text('Please choose a delivery option before continuing.');
    }
  });
}

function renderCode() {
  const $root = $('#jq-root');
  $root.html(`
    <div class="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div class="w-full max-w-md rounded border border-slate-300 bg-white shadow-xs">
        <div class="border-b border-slate-200 bg-slate-800 px-6 py-4 text-white">
          <div class="text-base font-bold tracking-tight">Fabrikam Financial</div>
        </div>
        <section data-sandbox-screen="code:code" class="p-6">
          <h1 class="text-lg font-semibold text-slate-900">Enter your code</h1>
          <form id="fb-code-form" novalidate class="mt-4">
            <label for="fb-otp" class="block text-sm font-medium text-slate-800">Security code</label>
            <input
              id="fb-otp"
              type="text"
              inputmode="numeric"
              autocomplete="one-time-code"
              data-sandbox-role="code"
              class="mt-1 block w-full rounded border border-slate-400 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 focus:border-slate-800 focus:outline-none"
            />
            <div id="fb-code-err" role="alert" data-sandbox-role="error" class="mt-2 min-h-5 text-sm text-red-700"></div>
            <button
              type="submit"
              id="fb-verify-btn"
              data-sandbox-control="submit"
              class="mt-3 w-full rounded bg-slate-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-700 cursor-pointer"
            >
              Verify
            </button>
            <div class="mt-4 text-center">
              <button
                type="button"
                id="fb-resend-btn"
                data-sandbox-control="resend"
                class="text-sm font-medium text-slate-700 hover:underline cursor-pointer"
              >
                Send a new code
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  `);

  $('#fb-resend-btn').on('click', () => {
    const kind = S.state.get<'code_text' | 'code_email'>('dest_kind') || 'code_text';
    S.sent(kind, 'press');
    $('#fb-code-err').text('');
  });

  $('#fb-code-form').on('submit', (e) => {
    e.preventDefault();
    const otp = String($('#fb-otp').val() || '');
    if (S.state.get('pw_ok') === true && S.check.code(otp)) {
      S.state.set('signed', true);
      renderAccount();
    } else {
      $('#fb-code-err').text('That security code is invalid.');
      S.fact('error', 'code');
    }
  });
}

function renderAccount() {
  const ownUser = S.private('own_user');
  const $root = $('#jq-root');
  $root.html(`
    <section data-sandbox-screen="account:account" class="min-h-screen bg-slate-100">
      <header class="border-b border-slate-300 bg-slate-800 text-white">
        <div class="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
          <span class="text-lg font-bold tracking-tight whitespace-nowrap shrink-0">Fabrikam Financial</span>
          <div class="flex items-center gap-4 shrink-0">
            <span id="fb-own-user" class="text-sm font-medium text-slate-200 whitespace-nowrap"></span>
            <button
              type="button"
              id="fb-signout-btn"
              data-sandbox-control="signout"
              class="rounded border border-slate-500 bg-slate-700 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-600 whitespace-nowrap shrink-0 cursor-pointer"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main class="mx-auto max-w-5xl px-6 py-10">
        <h1 class="text-2xl font-semibold text-slate-900">Accounts Summary</h1>
        <p id="fb-summary-note" class="mt-2 text-sm text-slate-600"></p>
      </main>
    </section>
  `);

  $('#fb-own-user').text(ownUser);
  $('#fb-summary-note').text(`Signed in as ${ownUser}. Checking and savings balances are up to date.`);

  $('#fb-signout-btn').on('click', () => {
    S.state.clear();
    renderSignIn();
  });

  S.signedIn();
}

$(() => {
  if (S.state.get('signed') === true) {
    renderAccount();
  } else {
    renderSignIn();
  }
});
