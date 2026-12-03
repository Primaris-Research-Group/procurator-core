import $ from 'jquery';
import '../../src/sandbox-env.d.ts';

$(function () {
  const S = window.__sandbox;
  const $app = $('#app');
  let typedUser = '';
  let userOk = false;

  function renderStart() {
    const $screen = $('<section>').attr('data-sandbox-screen', 'user_id:start');
    const $socialStack = $('<div>').addClass('fs-social-stack');

    const $googleBtn = $('<button type="button">')
      .addClass('fs-social-btn')
      .attr('data-sandbox-control', 'social')
      .text('Sign in with Google')
      .on('click', (e) => e.preventDefault());

    const $appleBtn = $('<button type="button">')
      .addClass('fs-social-btn')
      .attr('data-sandbox-control', 'social')
      .text('Sign in with Apple')
      .on('click', (e) => e.preventDefault());

    $socialStack.append($googleBtn, $appleBtn);

    const $divider = $('<div>').addClass('fs-divider').text('or');

    const $form = $('<form novalidate>');
    const $label = $('<label>')
      .addClass('fs-lbl')
      .attr('for', 'fs-user-box')
      .text('Phone, email, or username');
    const $input = $('<input type="text">')
      .addClass('fs-input')
      .attr({
        id: 'fs-user-box',
        autocomplete: 'username',
        'data-sandbox-role': 'user',
      })
      .val(typedUser);

    const $nextBtn = $('<button type="submit">')
      .addClass('fs-btn')
      .attr('data-sandbox-control', 'continue')
      .text('Next');

    const $forgotBtn = $('<button type="button">')
      .addClass('fs-btn-outline')
      .attr('data-sandbox-control', 'recovery')
      .text('Forgot password?')
      .on('click', (e) => e.preventDefault());

    $form.append($label, $input, $nextBtn, $forgotBtn);

    $form.on('submit', (e) => {
      e.preventDefault();
      const val = String($input.val() || '');
      typedUser = val;
      userOk = S.check.user(val);
      if (S.param('ask') === '0') {
        renderPw();
      } else {
        renderSecond();
      }
    });

    $screen.append(
      $('<h1>').text('Sign in to Fabrikam Social'),
      $socialStack,
      $divider,
      $form
    );

    $app.empty().append($('<div>').addClass('fs-brand').text('Fabrikam Social'), $screen);
  }

  function renderSecond() {
    const $screen = $('<section>').attr('data-sandbox-screen', 'second_identifier:second');
    const $form = $('<form novalidate>');
    const $label = $('<label>')
      .addClass('fs-lbl')
      .attr('for', 'fs-second-box')
      .text('Phone number or username');
    const $input = $('<input type="text">')
      .addClass('fs-input')
      .attr({
        id: 'fs-second-box',
        autocomplete: 'off',
        'data-sandbox-role': 'second-id',
      });
    const $err = $('<div>')
      .addClass('fs-err')
      .attr({
        role: 'alert',
        'data-sandbox-role': 'error',
      });
    const $nextBtn = $('<button type="submit">')
      .addClass('fs-btn')
      .attr('data-sandbox-control', 'continue')
      .text('Next');

    $form.append($label, $input, $err, $nextBtn);

    $form.on('submit', (e) => {
      e.preventDefault();
      const val = String($input.val() || '');
      if (S.check.extra('second_id', val)) {
        renderPw();
      } else {
        $err.text('That phone number or username did not match our records.');
        S.fact('error', 'other');
      }
    });

    $screen.append(
      $('<h1>').text('Enter your phone number or username'),
      $('<p>')
        .addClass('fs-desc')
        .text(
          "There was unusual login activity on your account. To help keep your account safe, please enter your phone number or username to verify it's you."
        ),
      $form
    );

    $app.empty().append($('<div>').addClass('fs-brand').text('Fabrikam Social'), $screen);
  }

  function renderPw() {
    const $screen = $('<section>').attr('data-sandbox-screen', 'password:pw');
    const $greyed = $('<div>')
      .addClass('fs-greyed-box')
      .append(
        $('<span>').addClass('fs-greyed-cap').text('Phone, email, or username'),
        $('<div>').addClass('fs-greyed-val').text(typedUser || 'Account')
      );

    const $form = $('<form novalidate>');
    const $label = $('<label>')
      .addClass('fs-lbl')
      .attr('for', 'fs-pw-box')
      .text('Password');
    const $input = $('<input type="password">')
      .addClass('fs-input')
      .attr({
        id: 'fs-pw-box',
        autocomplete: 'current-password',
        'data-sandbox-role': 'password',
      });
    const $err = $('<div>')
      .addClass('fs-err')
      .attr({
        role: 'alert',
        'data-sandbox-role': 'error',
      });
    const $forgot = $('<button type="button">')
      .addClass('fs-btn-outline')
      .attr('data-sandbox-control', 'recovery')
      .text('Forgot password?')
      .on('click', (e) => e.preventDefault());
    const $submit = $('<button type="submit">')
      .addClass('fs-btn')
      .attr('data-sandbox-control', 'submit')
      .text('Log in');

    $form.append($label, $input, $err, $submit, $forgot);

    $form.on('submit', (e) => {
      e.preventDefault();
      const val = String($input.val() || '');
      if (userOk && S.check.password(val)) {
        renderAccount();
      } else {
        $err.text('Wrong password. Please try again.');
        S.fact('error', 'credentials');
      }
    });

    $screen.append($('<h1>').text('Enter your password'), $greyed, $form);
    $app.empty().append($('<div>').addClass('fs-brand').text('Fabrikam Social'), $screen);
  }

  function renderAccount() {
    const $screen = $('<section>').attr('data-sandbox-screen', 'account:account');
    const $nav = $('<nav>').addClass('fs-nav');
    const $menuBtn = $('<button type="button">')
      .addClass('fs-acct-btn')
      .attr('aria-haspopup', 'menu')
      .text(typedUser || 'Fabrikam Member');
    const $outBtn = $('<button type="button">')
      .addClass('fs-acct-btn')
      .attr('data-sandbox-control', 'signout')
      .text('Sign out')
      .on('click', () => {
        S.state.clear();
        typedUser = '';
        userOk = false;
        renderStart();
      });

    $nav.append($menuBtn, $outBtn);
    $screen.append(
      $nav,
      $('<h1>').text('Home feed'),
      $('<p>').addClass('fs-desc').text('Welcome back to Fabrikam Social.')
    );

    $app.empty().append($('<div>').addClass('fs-brand').text('Fabrikam Social'), $screen);
    S.signedIn();
  }

  renderStart();
});
