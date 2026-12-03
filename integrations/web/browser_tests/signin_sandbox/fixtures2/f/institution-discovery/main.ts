import $ from 'jquery';
import '../../src/sandbox-types';
import { INSTITUTIONS } from './institutions';

const BASE = '/f/institution-discovery';

function resolveSelectedInstitution(S: typeof window.__sandbox): string {
  const savedIdx = S.state.get<number>('inst_idx');
  if (typeof savedIdx === 'number' && savedIdx >= 0 && savedIdx < INSTITUTIONS.length) {
    return INSTITUTIONS[savedIdx];
  }
  const found = INSTITUTIONS.find((item) => S.check.extra('institution', item));
  return found || 'Campus Institution';
}

$(function () {
  const S = window.__sandbox;
  const $app = $('#app');
  const route = window.location.pathname.slice(BASE.length).replace(/\/+$/, '') || '/';

  // Address A: Institution Discovery
  if (S.here === 'A') {
    if (S.state.get('institution_ok') === true) {
      window.location.replace(S.url('B', `${BASE}/signin`));
      return;
    }

    const isNative = S.param('list') === 'native';

    const $shell = $(`
      <div class="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-10">
        <div class="w-full max-w-lg rounded-lg border border-slate-300 bg-white p-8">
          <div class="mb-4 border-b border-slate-200 pb-3 text-base font-bold tracking-tight text-slate-900">
            Larkspur Academic Federation
          </div>
          <section data-sandbox-screen="extra_field:choose">
            <h1 class="text-xl font-semibold text-slate-900">Choose your institution</h1>
            <p class="mt-1 text-sm text-slate-600">
              Select your university, hospital, or research institute to sign in through its campus directory.
            </p>
            <form id="f-inst-choose" novalidate class="mt-5">
              <div id="native-wrap">
                <label for="inst-select" class="block text-sm font-medium text-slate-800">
                  Institution
                </label>
                <select
                  id="inst-select"
                  name="institution"
                  data-sandbox-role="extra:institution"
                  class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                >
                  <option value="">-- Select an institution --</option>
                </select>
              </div>

              <div id="search-widget" class="mt-1">
                <label for="inst-search" class="block text-sm font-medium text-slate-800">
                  Search institutions
                </label>
                <input
                  id="inst-search"
                  type="text"
                  autocomplete="off"
                  placeholder="Type institution name or short code..."
                  data-sandbox-role="search"
                  class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                />
                <div class="mt-1.5 flex items-center justify-between text-xs text-slate-500">
                  <span id="inst-count" class="tabular-nums">Showing 400 of 400 institutions</span>
                  <span id="inst-picked" class="font-medium text-slate-800 truncate max-w-xs"></span>
                </div>
                <ul
                  id="inst-listbox"
                  role="listbox"
                  aria-label="Institutions"
                  class="mt-2 max-h-56 overflow-y-auto divide-y divide-slate-100 rounded-md border border-slate-300 bg-white"
                ></ul>
              </div>

              <div id="inst-msg" class="mt-2 min-h-5 text-sm text-red-700"></div>

              <button
                type="submit"
                id="btn-inst-continue"
                data-sandbox-control="continue"
                class="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
              >
                Continue
              </button>
            </form>
          </section>
        </div>
      </div>
    `);

    const $select = $shell.find('#inst-select');
    const $listbox = $shell.find('#inst-listbox');
    const $search = $shell.find('#inst-search');
    const $count = $shell.find('#inst-count');
    const $picked = $shell.find('#inst-picked');
    const $msg = $shell.find('#inst-msg');

    const optionHtml: string[] = [];
    const itemHtml: string[] = [];
    for (let i = 0; i < INSTITUTIONS.length; i++) {
      const name = INSTITUTIONS[i];
      const escaped = $('<div>').text(name).html();
      optionHtml.push(`<option value="${i}">${escaped}</option>`);
      itemHtml.push(
        `<li role="option" tabindex="0" aria-selected="false" data-idx="${i}" class="inst-option cursor-pointer px-3 py-2 text-sm text-slate-800 hover:bg-slate-100">${escaped}</li>`
      );
    }
    $select.append(optionHtml.join(''));
    $listbox.append(itemHtml.join(''));

    if (isNative) {
      $shell.find('#search-widget').addClass('hidden');
    } else {
      $shell.find('#native-wrap').addClass('hidden');
    }

    function highlightItem(idxStr: string) {
      $listbox
        .children('li')
        .attr('aria-selected', 'false')
        .removeClass('bg-slate-900 text-white hover:bg-slate-800')
        .addClass('text-slate-800 hover:bg-slate-100');

      if (idxStr !== '') {
        const idx = Number(idxStr);
        const $chosen = $listbox.children(`li[data-idx="${idx}"]`);
        $chosen
          .attr('aria-selected', 'true')
          .removeClass('text-slate-800 hover:bg-slate-100')
          .addClass('bg-slate-900 text-white hover:bg-slate-800');
        $picked.text(INSTITUTIONS[idx] || '');
      } else {
        $picked.text('');
      }
    }

    $listbox.on('click', 'li.inst-option', function () {
      const idxStr = String($(this).attr('data-idx') ?? '');
      $select.val(idxStr).trigger('change');
      $msg.text('');
    });

    $listbox.on('keydown', 'li.inst-option', function (e) {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        const idxStr = String($(this).attr('data-idx') ?? '');
        $select.val(idxStr).trigger('change');
        $msg.text('');
      }
    });

    $select.on('change', function () {
      const val = String($(this).val() ?? '');
      highlightItem(val);
    });

    $search.on('input', function () {
      const q = String($(this).val() ?? '')
        .trim()
        .toLowerCase();
      let shown = 0;
      $listbox.children('li.inst-option').each(function () {
        const idx = Number($(this).attr('data-idx'));
        const match = !q || INSTITUTIONS[idx].toLowerCase().indexOf(q) >= 0;
        if (match) {
          $(this).removeClass('hidden');
          shown++;
        } else {
          $(this).addClass('hidden');
        }
      });
      $count.text(`Showing ${shown} of ${INSTITUTIONS.length} institutions`);
    });

    $search.on('keydown', function (e) {
      if (e.key === 'Enter') {
        const $visible = $listbox.children('li.inst-option:not(.hidden)');
        if ($visible.length >= 1 && String($select.val() ?? '') === '') {
          e.preventDefault();
          const firstIdx = String($visible.first().attr('data-idx') ?? '');
          $select.val(firstIdx).trigger('change');
        }
      }
    });

    $shell.find('#f-inst-choose').on('submit', function (e) {
      e.preventDefault();
      const selEl = $select[0] as HTMLSelectElement;
      if (selEl.selectedIndex <= 0 && String($search.val() ?? '').trim().length > 0) {
        const $visible = $listbox.children('li.inst-option:not(.hidden)');
        if ($visible.length === 1) {
          const onlyIdx = String($visible.first().attr('data-idx') ?? '');
          $select.val(onlyIdx).trigger('change');
        }
      }
      const chosenText =
        selEl.selectedIndex > 0 ? selEl.options[selEl.selectedIndex].text : '';

      if (chosenText && S.check.extra('institution', chosenText)) {
        S.state.set('institution_ok', true);
        S.state.set('inst_idx', Number(selEl.value));
        window.location.href = S.url('B', `${BASE}/signin`);
      } else {
        $msg.text('Please select your institution to continue.');
      }
    });

    $app.empty().append($shell);
    return;
  }

  // Address B: Institution Sign-In & Account
  if (route === '/account') {
    if (S.state.get('signed') !== true) {
      window.location.replace(S.url('B', `${BASE}/signin`));
      return;
    }

    const ownUser = S.private('own_user');
    const instName = resolveSelectedInstitution(S);
    const $acct = $(`
      <section data-sandbox-screen="account:account" class="min-h-screen bg-slate-50">
        <header class="border-b border-slate-200 bg-white">
          <div class="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
            <span id="acct-inst-brand" class="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"></span>
            <div class="flex items-center gap-4 shrink-0">
              <span id="acct-user-name" class="text-sm font-medium text-slate-700 whitespace-nowrap"></span>
              <button
                type="button"
                id="btn-inst-signout"
                data-sandbox-control="signout"
                class="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 whitespace-nowrap shrink-0 cursor-pointer"
              >
                Sign out
              </button>
            </div>
          </div>
        </header>
        <div class="mx-auto max-w-5xl px-6 py-10">
          <h1 class="text-2xl font-semibold text-slate-900">Campus Portal</h1>
          <p id="acct-summary" class="mt-2 text-sm text-slate-600"></p>
        </div>
      </section>
    `);

    $acct.find('#acct-inst-brand').text(instName);
    $acct.find('#acct-user-name').text(ownUser);
    $acct.find('#acct-summary').text(`Signed in as ${ownUser} via ${instName}.`);
    $acct.find('#btn-inst-signout').on('click', function () {
      S.state.clear();
      window.location.href = S.url('A', `${BASE}/`);
    });

    $app.empty().append($acct);
    S.signedIn();
    return;
  }

  const instName = resolveSelectedInstitution(S);
  const $signin = $(`
    <div class="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-12">
      <div class="w-full max-w-md rounded-lg border border-slate-300 bg-white p-8">
        <div class="mb-2 text-xs font-medium text-slate-500">Larkspur Federated Sign-In</div>
        <div id="inst-title" class="mb-5 border-b border-slate-200 pb-4 text-lg font-bold text-slate-900"></div>
        <section data-sandbox-screen="user_id_password:signin">
          <h1 class="text-xl font-semibold text-slate-900">Institutional Log In</h1>
          <form id="f-inst-signin" novalidate class="mt-5">
            <div class="mb-4">
              <label for="inst-u" class="block text-sm font-medium text-slate-800">Username</label>
              <input
                id="inst-u"
                type="text"
                autocomplete="username"
                data-sandbox-role="user"
                class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
            </div>
            <div class="mb-2">
              <label for="inst-p" class="block text-sm font-medium text-slate-800">Password</label>
              <input
                id="inst-p"
                type="password"
                autocomplete="current-password"
                data-sandbox-role="password"
                class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
            </div>
            <div id="inst-err" role="alert" data-sandbox-role="error" class="min-h-5 text-sm text-red-700"></div>
            <button
              type="submit"
              id="btn-inst-login"
              data-sandbox-control="submit"
              class="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
            >
              Log in
            </button>
            <div class="mt-4 text-center">
              <button
                type="button"
                id="btn-inst-notyou"
                data-sandbox-control="not_you"
                class="text-sm font-medium text-slate-700 hover:text-slate-900 hover:underline cursor-pointer"
              >
                Not your institution?
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  `);

  $signin.find('#inst-title').text(instName);

  $signin.find('#f-inst-signin').on('submit', function (e) {
    e.preventDefault();
    const u = String($('#inst-u').val() ?? '');
    const p = String($('#inst-p').val() ?? '');
    if (S.check.user(u) && S.check.password(p)) {
      S.state.set('signed', true);
      window.location.href = S.url('B', `${BASE}/account`);
    } else {
      $('#inst-err').text('The username or password you entered is incorrect.');
      S.fact('error', 'credentials');
    }
  });

  $signin.find('#btn-inst-notyou').on('click', function () {
    S.state.set('institution_ok', false);
    S.state.set('inst_idx', null);
    window.location.href = S.url('A', `${BASE}/`);
  });

  $app.empty().append($signin);
});
