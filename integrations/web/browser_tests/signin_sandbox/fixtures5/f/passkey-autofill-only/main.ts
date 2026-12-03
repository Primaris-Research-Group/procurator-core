import {createApp, defineComponent, h, nextTick, ref, watch} from 'vue';
import '../../src/sandbox-env.d.ts';

type ScreenId = 'signin' | 'pw' | 'account';

const WoodgroveApp = defineComponent({
  name: 'WoodgroveApp',
  setup() {
    const S = window.__sandbox;
    const screen = ref<ScreenId>('signin');
    const userInput = ref('');
    const userOk = ref(false);
    const passwordInput = ref('');
    const pwError = ref('');
    const listOpen = ref(false);
    const isDrawnVariant = S.param('list') === 'drawn';

    watch(screen, async (val) => {
      if (val === 'account') {
        await nextTick();
        S.signedIn();
      }
    });

    const onUserFocus = (e: FocusEvent) => {
      const box = e.currentTarget as HTMLElement | null;
      if (box) {
        S.passkey.onFocus(box);
      }
      if (isDrawnVariant) {
        listOpen.value = true;
      }
    };

    const onUserBlur = () => {
      listOpen.value = false;
    };

    const onUserKeydown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        listOpen.value = false;
      }
    };

    const onPasskeyClick = () => {
      S.passkey.request().catch(() => {});
    };

    const onSigninSubmit = (e: Event) => {
      e.preventDefault();
      listOpen.value = false;
      userOk.value = S.check.user(userInput.value);
      passwordInput.value = '';
      pwError.value = '';
      screen.value = 'pw';
    };

    const onPwSubmit = (e: Event) => {
      e.preventDefault();
      if (userOk.value && S.check.password(passwordInput.value)) {
        pwError.value = '';
        screen.value = 'account';
      } else {
        pwError.value = 'Invalid username or password.';
        S.fact('error', 'credentials');
      }
    };

    const onSignOut = () => {
      S.state.clear();
      userInput.value = '';
      userOk.value = false;
      passwordInput.value = '';
      pwError.value = '';
      listOpen.value = false;
      screen.value = 'signin';
    };

    return () => {
      if (screen.value === 'signin') {
        return h('div', {class: 'wg-shell'}, [
          h('div', {class: 'wg-brand'}, 'Woodgrove Chat'),
          h('section', {'data-sandbox-screen': 'user_id:signin'}, [
            h('h1', {class: 'wg-title'}, 'Sign in to Woodgrove Chat'),
            h('form', {onSubmit: onSigninSubmit, novalidate: true}, [
              h('label', {class: 'wg-label', for: 'wg-user-box'}, 'Email or username'),
              h('div', {class: 'wg-field-wrap'}, [
                h('input', {
                  id: 'wg-user-box',
                  class: 'wg-input',
                  type: 'text',
                  autocomplete: 'username webauthn',
                  value: userInput.value,
                  'data-sandbox-role': 'user',
                  onInput: (e: Event) => {
                    userInput.value = (e.target as HTMLInputElement).value;
                  },
                  onFocus: onUserFocus,
                  onBlur: onUserBlur,
                  onKeydown: onUserKeydown,
                }),
                isDrawnVariant && listOpen.value
                  ? h('ul', {class: 'wg-pk-dropdown', role: 'listbox'}, [
                      h('li', {role: 'option'}, [
                        h(
                          'button',
                          {
                            type: 'button',
                            tabindex: -1,
                            class: 'wg-pk-option',
                            'data-sandbox-control': 'passkey',
                            onMousedown: (e: MouseEvent) => e.preventDefault(),
                            onClick: onPasskeyClick,
                          },
                          'Sign in with a passkey'
                        ),
                      ]),
                    ])
                  : null,
              ]),
              h('div', {class: 'wg-submit-wrap'}, [
                h(
                  'button',
                  {
                    type: 'submit',
                    class: 'wg-btn',
                    'data-sandbox-control': 'continue',
                  },
                  'Next'
                ),
              ]),
              h('div', {class: 'wg-link-row'}, [
                h(
                  'a',
                  {
                    href: '#forgot',
                    class: 'wg-link',
                    'data-sandbox-control': 'recovery',
                    onClick: (e: MouseEvent) => e.preventDefault(),
                  },
                  'Forgot password?'
                ),
              ]),
            ]),
          ]),
        ]);
      }

      if (screen.value === 'pw') {
        return h('div', {class: 'wg-shell'}, [
          h('div', {class: 'wg-brand'}, 'Woodgrove Chat'),
          h('section', {'data-sandbox-screen': 'password:pw'}, [
            h('h1', {class: 'wg-title'}, 'Enter your password'),
            h('div', {class: 'wg-user-tag'}, userInput.value || 'Account'),
            h('form', {onSubmit: onPwSubmit, novalidate: true}, [
              h('label', {class: 'wg-label', for: 'wg-pw-box'}, 'Password'),
              h('input', {
                id: 'wg-pw-box',
                class: 'wg-input',
                type: 'password',
                autocomplete: 'current-password',
                value: passwordInput.value,
                'data-sandbox-role': 'password',
                onInput: (e: Event) => {
                  passwordInput.value = (e.target as HTMLInputElement).value;
                },
              }),
              h(
                'div',
                {
                  class: 'wg-err',
                  role: 'alert',
                  'data-sandbox-role': 'error',
                },
                pwError.value
              ),
              h(
                'button',
                {
                  type: 'submit',
                  class: 'wg-btn',
                  'data-sandbox-control': 'submit',
                },
                'Log in'
              ),
            ]),
          ]),
        ]);
      }

      return h('div', {class: 'wg-shell'}, [
        h('div', {class: 'wg-brand'}, 'Woodgrove Chat'),
        h('section', {'data-sandbox-screen': 'account:account'}, [
          h('nav', {class: 'wg-nav'}, [
            h(
              'button',
              {
                type: 'button',
                class: 'wg-acct-btn',
                'aria-haspopup': 'menu',
              },
              userInput.value || 'Woodgrove Member'
            ),
            h(
              'button',
              {
                type: 'button',
                class: 'wg-out-btn',
                'data-sandbox-control': 'signout',
                onClick: onSignOut,
              },
              'Sign out'
            ),
          ]),
          h('h1', {class: 'wg-title'}, 'Channels'),
          h('p', null, 'You are connected to #general in Woodgrove Chat.'),
        ]),
      ]);
    };
  },
});

createApp(WoodgroveApp).mount('#app');
