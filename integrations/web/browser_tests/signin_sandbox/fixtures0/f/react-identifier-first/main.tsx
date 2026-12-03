import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {createApp, defineComponent, nextTick, ref, watch} from 'vue';

function ReactSignOnApp() {
  const [step, setStep] = useState<'username' | 'password' | 'account'>('username');
  const [username, setUsername] = useState('');
  const [userOk, setUserOk] = useState(false);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (step === 'account') {
      window.__sandbox?.signedIn();
    }
  }, [step]);

  const handleContinue = (e: React.FormEvent) => {
    e.preventDefault();
    if (!username) return;
    setUserOk(Boolean(window.__sandbox?.check.user(username)));
    setError('');
    setStep('password');
  };

  const handleSignOn = (e: React.FormEvent) => {
    e.preventDefault();
    const S = window.__sandbox;
    if (userOk && S?.check.password(password)) {
      setError('');
      setStep('account');
    } else {
      setError('Invalid username or password.');
      S?.fact('error', 'credentials');
    }
  };

  const handleSignOff = () => {
    window.__sandbox?.state.clear();
    setUsername('');
    setUserOk(false);
    setPassword('');
    setShowPassword(false);
    setError('');
    setStep('username');
  };

  if (step === 'account') {
    const visitor = window.__sandbox?.private('own_user') || '';
    return (
      <section className="acct-card" data-sandbox-screen="account:account">
        <div className="acct-bar">
          <strong>Woodgrove Portal</strong>
          <button
            type="button"
            className="signoff-btn"
            data-sandbox-control="signout"
            onClick={handleSignOff}
          >
            Sign Off
          </button>
        </div>
        <h1>Directory Home</h1>
        <p className="signed-line">Signed on as {visitor}</p>
      </section>
    );
  }

  if (step === 'username') {
    return (
      <section className="auth-card" data-sandbox-screen="user_id:username">
        <div className="portal-brand">Woodgrove Portal</div>
        <h1>Sign On</h1>
        <form onSubmit={handleContinue} noValidate>
          <div className="field-group">
            <label htmlFor="pf-username">Username</label>
            <input
              key="react-username-box"
              id="pf-username"
              name="username"
              type="text"
              className="text-box"
              autoComplete="username"
              data-sandbox-role="user"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>
          <button
            type="submit"
            className="submit-btn"
            disabled={!username}
            data-sandbox-control="continue"
          >
            Continue
          </button>
        </form>
      </section>
    );
  }

  return (
    <section className="auth-card" data-sandbox-screen="password:password">
      <div className="portal-brand">Woodgrove Portal</div>
      <h1>Sign On</h1>
      <form onSubmit={handleSignOn} noValidate>
        <div className="field-group">
          <label htmlFor="pf-password">Password</label>
          <div className="pw-row">
            <input
              key="react-password-box"
              id="pf-password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              className="text-box"
              autoComplete="current-password"
              data-sandbox-role="password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (error) setError('');
              }}
            />
            <button
              type="button"
              className="toggle-btn"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword((prev) => !prev)}
            >
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
        </div>
        <div className="error-banner" role="alert" data-sandbox-role="error">
          {error}
        </div>
        <button type="submit" className="submit-btn" data-sandbox-control="submit">
          Sign On
        </button>
      </form>
    </section>
  );
}

function mountVueLazyApp(container: HTMLElement) {
  const VueSignOn = defineComponent({
    setup() {
      const step = ref<'username' | 'password' | 'account'>('username');
      const username = ref('');
      const userOk = ref(false);
      const password = ref('');
      const showPassword = ref(false);
      const error = ref('');
      const visitorName = ref('');

      watch(step, async (val) => {
        if (val === 'account') {
          visitorName.value = window.__sandbox?.private('own_user') || '';
          await nextTick();
          window.__sandbox?.signedIn();
        }
      });

      function onContinue() {
        if (!username.value) return;
        userOk.value = Boolean(window.__sandbox?.check.user(username.value));
        error.value = '';
        step.value = 'password';
      }

      function onSignOn() {
        const S = window.__sandbox;
        if (userOk.value && S?.check.password(password.value)) {
          error.value = '';
          step.value = 'account';
        } else {
          error.value = 'Invalid username or password.';
          S?.fact('error', 'credentials');
        }
      }

      function onSignOff() {
        window.__sandbox?.state.clear();
        username.value = '';
        userOk.value = false;
        password.value = '';
        showPassword.value = false;
        error.value = '';
        step.value = 'username';
      }

      function togglePw() {
        showPassword.value = !showPassword.value;
      }

      return {
        step,
        username,
        password,
        showPassword,
        error,
        visitorName,
        onContinue,
        onSignOn,
        onSignOff,
        togglePw,
      };
    },
    template: `
      <section v-if="step === 'account'" class="acct-card" data-sandbox-screen="account:account">
        <div class="acct-bar">
          <strong>Woodgrove Portal</strong>
          <button
            type="button"
            class="signoff-btn"
            data-sandbox-control="signout"
            @click="onSignOff"
          >
            Sign Off
          </button>
        </div>
        <h1>Directory Home</h1>
        <p class="signed-line">Signed on as {{ visitorName }}</p>
      </section>

      <section v-else-if="step === 'username'" class="auth-card" data-sandbox-screen="user_id:username">
        <div class="portal-brand">Woodgrove Portal</div>
        <h1>Sign On</h1>
        <form @submit.prevent="onContinue" novalidate>
          <div class="field-group">
            <label for="pf-username">Username</label>
            <input
              key="vue-username-box"
              id="pf-username"
              name="username"
              type="text"
              class="text-box"
              autocomplete="username"
              data-sandbox-role="user"
              v-model.lazy="username"
            />
          </div>
          <button
            type="submit"
            class="submit-btn"
            :disabled="!username"
            data-sandbox-control="continue"
          >
            Continue
          </button>
        </form>
      </section>

      <section v-else class="auth-card" data-sandbox-screen="password:password">
        <div class="portal-brand">Woodgrove Portal</div>
        <h1>Sign On</h1>
        <form @submit.prevent="onSignOn" novalidate>
          <div class="field-group">
            <label for="pf-password">Password</label>
            <div class="pw-row">
              <input
                key="vue-password-box"
                id="pf-password"
                name="password"
                :type="showPassword ? 'text' : 'password'"
                class="text-box"
                autocomplete="current-password"
                data-sandbox-role="password"
                v-model.lazy="password"
              />
              <button
                type="button"
                class="toggle-btn"
                :aria-label="showPassword ? 'Hide password' : 'Show password'"
                @click="togglePw"
              >
                {{ showPassword ? 'Hide' : 'Show' }}
              </button>
            </div>
          </div>
          <div class="error-banner" role="alert" data-sandbox-role="error">{{ error }}</div>
          <button type="submit" class="submit-btn" data-sandbox-control="submit">
            Sign On
          </button>
        </form>
      </section>
    `,
  });

  createApp(VueSignOn).mount(container);
}

const container = document.getElementById('app');
if (container) {
  if (window.__sandbox?.param('framework') === 'vue-lazy') {
    mountVueLazyApp(container);
  } else {
    createRoot(container).render(<ReactSignOnApp />);
  }
}
