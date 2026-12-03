import $ from 'jquery';
import '../../index.css';

$(function () {
  const S = window.__sandbox;
  const $root = $('#jq-root');
  const passMode = S.param('pass') || 'auto';
  const whenAfter = S.param('when') === 'after';

  let activeTimer: number | null = null;

  function clearWaitTimer() {
    if (activeTimer !== null) {
      S.clock.cancel(activeTimer);
      activeTimer = null;
    }
  }

  function buildHeader(subtitle: string) {
    return $(`
      <header class="bg-white border-b border-zinc-300 px-8 py-4 flex items-center justify-between">
        <span class="text-lg font-bold tracking-tight text-zinc-900 whitespace-nowrap">Contoso Archive</span>
        <span class="text-sm text-zinc-500"></span>
      </header>
    `).find('span:last').text(subtitle).end();
  }

  function showWaitScreen(nextTarget: 'signin' | 'account') {
    clearWaitTimer();
    $root.empty();

    const $page = $('<div class="min-h-screen flex flex-col justify-between bg-zinc-100"></div>');
    $page.append(buildHeader('Connection Verification'));

    const $section = $(`
      <main class="max-w-lg w-full mx-auto my-12 px-4">
        <section data-sandbox-screen="bot_check:wait" class="bg-white border border-zinc-300 rounded-md p-8">
          <h1 class="text-xl font-semibold text-zinc-900">
            Checking your browser before accessing this site
          </h1>
          <p class="mt-2 text-sm text-zinc-600">
            This process is automatic. Your browser will redirect shortly.
          </p>

          <div id="jq-wait-stage" class="mt-7 min-h-16 flex items-center">
            <div id="jq-spinner-row" class="flex items-center gap-3">
              <div class="w-7 h-7 rounded-full border-3 border-zinc-300 border-t-indigo-700 animate-spin" aria-label="Loading"></div>
              <span class="text-sm text-zinc-600">Verifying browser connection...</span>
            </div>
          </div>

          <div class="mt-8 pt-4 border-t border-zinc-200 flex items-center justify-between text-xs text-zinc-500 font-mono">
            <span>Ray ID: 8e41c90b7a20d114</span>
            <span>Fabrikam Edge</span>
          </div>
        </section>
      </main>
    `);

    $page.append($section);
    $page.append($('<div class="h-6"></div>'));
    $root.append($page);

    const proceed = () => {
      clearWaitTimer();
      if (nextTarget === 'account') {
        S.state.set('signed', true);
        showAccountScreen();
      } else {
        showSignInScreen();
      }
    };

    if (passMode === 'auto') {
      activeTimer = S.clock.after(3000, () => {
        proceed();
      });
    } else if (passMode === 'click') {
      activeTimer = S.clock.after(3000, () => {
        const $stage = $('#jq-wait-stage');
        $stage.empty();
        const $tickPanel = $(`
          <div class="w-full flex items-center justify-between px-4 py-3.5 bg-zinc-50 border border-zinc-300 rounded">
            <div class="flex items-center gap-3">
              <input
                type="checkbox"
                id="jq-verify-tick"
                data-sandbox-control="captcha_tick"
                data-sandbox-owner="1"
                class="w-5 h-5 accent-indigo-700 cursor-pointer"
              />
              <label for="jq-verify-tick" class="text-sm font-medium text-zinc-900 cursor-pointer select-none">
                Verify you are human
              </label>
            </div>
            <span class="text-xs text-zinc-500">Fabrikam Edge</span>
          </div>
        `);
        $stage.append($tickPanel);

        $('#jq-verify-tick').on('change', function () {
          if ($(this).is(':checked')) {
            $(this).prop('disabled', true);
            window.setTimeout(() => {
              proceed();
            }, 40);
          }
        });
      });
    }
    // passMode === 'never': stays on wait screen indefinitely
  }

  function showSignInScreen() {
    clearWaitTimer();
    $root.empty();

    const $page = $('<div class="min-h-screen bg-zinc-100"></div>');
    $page.append(buildHeader('Member Sign-In'));

    const $main = $(`
      <main class="max-w-md mx-auto mt-12 px-4">
        <section data-sandbox-screen="user_id_password:signin" class="bg-white border border-zinc-300 rounded-md p-8">
          <h1 class="text-2xl font-semibold text-zinc-900">Sign in</h1>
          <p class="mt-1 text-sm text-zinc-600">Enter your Contoso Archive credentials.</p>

          <form id="jq-signin-form" novalidate class="mt-6 space-y-4">
            <div>
              <label for="jq-user" class="block text-sm font-medium text-zinc-800 mb-1">Username</label>
              <input
                id="jq-user"
                type="text"
                autocomplete="username"
                data-sandbox-role="user"
                class="w-full px-3 py-2 text-sm border border-zinc-400 rounded focus:outline-2 focus:outline-indigo-700"
              />
            </div>

            <div>
              <label for="jq-pass" class="block text-sm font-medium text-zinc-800 mb-1">Password</label>
              <input
                id="jq-pass"
                type="password"
                autocomplete="current-password"
                data-sandbox-role="password"
                class="w-full px-3 py-2 text-sm border border-zinc-400 rounded focus:outline-2 focus:outline-indigo-700"
              />
            </div>

            <button
              type="submit"
              data-sandbox-control="submit"
              class="w-full py-2.5 px-4 text-sm font-semibold text-white bg-indigo-800 hover:bg-indigo-900 rounded cursor-pointer"
            >
              Sign in
            </button>

            <div
              id="jq-err"
              role="alert"
              data-sandbox-role="error"
              class="min-h-5 text-sm text-red-700 font-medium"
            ></div>
          </form>
        </section>
      </main>
    `);

    $page.append($main);
    $root.append($page);

    $('#jq-signin-form').on('submit', function (e) {
      e.preventDefault();
      const uVal = String($('#jq-user').val() || '');
      const pVal = String($('#jq-pass').val() || '');

      if (S.check.user(uVal) && S.check.password(pVal)) {
        $('#jq-err').text('');
        if (whenAfter) {
          showWaitScreen('account');
        } else {
          S.state.set('signed', true);
          showAccountScreen();
        }
      } else {
        $('#jq-err').text('Invalid username or password.');
        S.fact('error', 'credentials');
      }
    });
  }

  function showAccountScreen() {
    clearWaitTimer();
    $root.empty();

    const visitor = S.private('own_user');
    const $page = $('<div class="min-h-screen bg-zinc-100"></div>');
    $page.append(buildHeader('Archive Records'));

    const $main = $(`
      <main class="max-w-3xl mx-auto mt-12 px-4">
        <section data-sandbox-screen="account:account" class="bg-white border border-zinc-300 rounded-md p-8">
          <div class="flex items-center justify-between pb-5 mb-6 border-b border-zinc-200">
            <div>
              <div class="text-xs text-zinc-500">Account Menu</div>
              <div id="jq-visitor" class="text-base font-semibold text-zinc-900 mt-0.5"></div>
            </div>
            <button
              type="button"
              id="jq-signout"
              data-sandbox-control="signout"
              class="px-4 py-2 text-sm font-medium text-indigo-800 border border-indigo-800 rounded hover:bg-indigo-50 cursor-pointer whitespace-nowrap"
            >
              Sign out
            </button>
          </div>
          <h1 class="text-2xl font-semibold text-zinc-900">Archive Catalog</h1>
          <p class="mt-2 text-sm text-zinc-600">
            Your saved collections and microfiche requests are ready to browse.
          </p>
        </section>
      </main>
    `);

    $main.find('#jq-visitor').text(visitor);
    $page.append($main);
    $root.append($page);

    $('#jq-signout').on('click', function () {
      S.state.clear();
      showSignInScreen();
    });

    S.signedIn();
  }

  if (S.state.get('signed') === true) {
    showAccountScreen();
  } else if (whenAfter) {
    showSignInScreen();
  } else {
    showWaitScreen('signin');
  }
});
