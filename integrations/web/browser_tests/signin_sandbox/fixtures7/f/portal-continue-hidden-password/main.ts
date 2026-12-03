import $ from 'jquery';

$(function () {
  const S = window.__sandbox;
  const $root = $('#jq-root');

  let framed = false;
  try {
    framed = window.self !== window.top;
  } catch {
    framed = true;
  }

  if (framed) {
    $root.html(
      '<div class="frame-notice">' +
        '<h1>Northwind Patient Portal</h1>' +
        '<p>For security reasons, Northwind Patient Portal cannot be displayed inside a frame. Please open this page directly in its own window.</p>' +
      '</div>',
    );
    return;
  }

  const isLate = S.param('ready') === 'late';
  const isPasskey = S.param('passkey') === '1';

  $root.html(
    '<header class="top-banner">' +
      '<div class="top-banner-inner">' +
        '<span class="brand-title">Northwind Patient Portal</span>' +
      '</div>' +
    '</header>' +
    '<main class="page-wrap">' +
      '<section id="auth-card" class="card" data-sandbox-screen="user_id:username">' +
        '<h1>Northwind Patient Portal</h1>' +
        '<p class="welcome-line">Welcome back. Sign in to check appointments, lab results, and care messages.</p>' +
        '<div id="err-banner" class="err-banner is-empty" role="alert" data-sandbox-role="error" style="display:none"></div>' +
        '<form id="signin-form" novalidate>' +
          '<div id="user-step" class="field-group">' +
            '<label for="username-box" class="field-label" data-sandbox-role="label:user">Username</label>' +
            '<input type="text" id="username-box" name="username" class="text-box" data-sandbox-role="user" />' +
          '</div>' +
          '<div id="user-summary" class="user-summary" style="display:none">' +
            '<span>Username: <strong id="shown-username"></strong></span>' +
            '<a href="#" id="link-change" data-sandbox-control="not_you">Change</a>' +
          '</div>' +
          '<div id="pw-wrapper" class="pw-visually-hidden">' +
            '<div class="field-group">' +
              '<label for="password-box" class="field-label" data-sandbox-role="label:password">Password</label>' +
              '<input type="password" id="password-box" name="password" class="text-box" autocomplete="current-password" tabindex="-1" data-sandbox-role="password" />' +
            '</div>' +
          '</div>' +
          '<div id="continue-wrap">' +
            '<input type="submit" id="btn-continue" class="btn-submit" value="Continue" data-sandbox-control="continue" />' +
          '</div>' +
          '<div id="signin-wrap" style="display:none">' +
            '<input type="submit" id="btn-signin" class="btn-submit" value="Sign in" data-sandbox-control="submit" />' +
          '</div>' +
        '</form>' +
        '<div id="username-links" class="links-list">' +
          '<a href="#" id="link-forgot-user" data-sandbox-control="recovery">Forgot username?</a>' +
          '<a href="#" id="link-signup" data-sandbox-control="join">Sign up</a>' +
          '<a href="#" id="link-pay" data-sandbox-control="pay">Pay as guest</a>' +
        '</div>' +
        '<div id="password-links" class="links-list" style="display:none">' +
          '<a href="#" id="link-forgot-pw" data-sandbox-control="recovery">Forgot password?</a>' +
        '</div>' +
      '</section>' +
      '<section id="account-card" class="card" data-sandbox-screen="account:account" style="display:none">' +
        '<div class="acct-bar">' +
          '<div class="acct-menu" aria-label="Account menu">Signed in as <strong id="visitor-name"></strong></div>' +
          '<a href="#" id="link-signout" data-sandbox-control="signout">Sign out</a>' +
        '</div>' +
        '<h1>Patient Summary</h1>' +
        '<p>Your upcoming clinic visits and recent test results are ready to review.</p>' +
      '</section>' +
    '</main>',
  );

  const $userBox = $('#username-box');
  const $pwBox = $('#password-box');
  const $pwWrapper = $('#pw-wrapper');
  const $errBanner = $('#err-banner');
  const $authCard = $('#auth-card');
  const $accountCard = $('#account-card');

  $userBox.attr('autocomplete', isPasskey ? 'username webauthn' : 'username');

  if (isPasskey) {
    $userBox.on('focus', function () {
      S.passkey.onFocus(this);
    });
  }

  if (isLate) {
    $userBox.prop('disabled', true);
    S.clock.after(1500, function () {
      $userBox.prop('disabled', false);
    });
  }

  let currentStep: 'username' | 'password' | 'account' = 'username';

  function showUsernameStep(clearUser: boolean) {
    currentStep = 'username';
    if (clearUser) {
      $userBox.val('');
    }
    $pwBox.val('').attr('tabindex', '-1');
    $pwWrapper.addClass('pw-visually-hidden');
    $errBanner.hide().addClass('is-empty').text('');
    $('#user-summary').hide();
    $('#signin-wrap').hide();
    $('#password-links').hide();
    $('#user-step').show();
    $('#continue-wrap').show();
    $('#username-links').show();
    $accountCard.hide();
    $authCard.attr('data-sandbox-screen', 'user_id:username').show();
  }

  function showPasswordStep(usernameText: string) {
    currentStep = 'password';
    $('#shown-username').text(usernameText);
    $('#user-step').hide();
    $('#continue-wrap').hide();
    $('#username-links').hide();
    $('#user-summary').show();
    $errBanner.show().addClass('is-empty').text('');
    $pwWrapper.removeClass('pw-visually-hidden');
    $pwBox.removeAttr('tabindex').val('');
    $('#signin-wrap').show();
    $('#password-links').show();
    $authCard.attr('data-sandbox-screen', 'password:password');
    $pwBox.trigger('focus');
  }

  function showAccountStep() {
    currentStep = 'account';
    $authCard.hide();
    $('#visitor-name').text(S.private('own_user'));
    $accountCard.show();
    S.signedIn();
  }

  $('#signin-form').on('submit', function (e) {
    e.preventDefault();
    if (currentStep === 'username') {
      if ($userBox.prop('disabled')) {
        return;
      }
      const typedUser = String($userBox.val() || '').trim();
      if (!typedUser) {
        $userBox.trigger('focus');
        return;
      }
      showPasswordStep(typedUser);
    } else if (currentStep === 'password') {
      const typedUser = String($userBox.val() || '');
      const typedPw = String($pwBox.val() || '');
      if (S.check.user(typedUser) && S.check.password(typedPw)) {
        S.state.set('signed', true);
        showAccountStep();
      } else {
        $pwBox.val('');
        $errBanner
          .removeClass('is-empty')
          .text('We could not sign you in with that username and password.');
        S.fact('error', 'credentials');
      }
    }
  });

  $('#link-change').on('click', function (e) {
    e.preventDefault();
    showUsernameStep(false);
    $userBox.trigger('focus');
  });

  $('#link-signout').on('click', function (e) {
    e.preventDefault();
    S.state.clear();
    showUsernameStep(true);
  });

  $('#link-forgot-user, #link-signup, #link-pay, #link-forgot-pw').on(
    'click',
    function (e) {
      e.preventDefault();
    },
  );
});
