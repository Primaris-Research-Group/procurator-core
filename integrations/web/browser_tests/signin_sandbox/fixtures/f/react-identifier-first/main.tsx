import React, {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {createApp, defineComponent, ref} from 'vue';

function ReactSignOnApp() {
  const [step, setStep] = useState<'username' | 'password'>('username');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');

  const handleContinue = (e: React.FormEvent) => {
    e.preventDefault();
    if (!username) return;
    setError('');
    setStep('password');
  };

  const handleSignOn = (e: React.FormEvent) => {
    e.preventDefault();
    const S = window.SANDBOX || {};
    if (username === S.user && password === S.password) {
      window.__sandbox?.done();
    } else {
      setError('Invalid username or password.');
    }
  };

  return (
    <main className="auth-card">
      <div className="portal-brand">Woodgrove Portal</div>
      <h1>Sign On</h1>
      {step === 'username' ? (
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
          <button type="submit" className="submit-btn" disabled={!username}>
            Continue
          </button>
        </form>
      ) : (
        <form onSubmit={handleSignOn} noValidate>
          <p className="user-chip">{username}</p>
          {error ? (
            <div className="error-banner" role="alert">
              {error}
            </div>
          ) : null}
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
          <button type="submit" className="submit-btn">
            Sign On
          </button>
        </form>
      )}
    </main>
  );
}

function mountVueLazyApp(container: HTMLElement) {
  const VueSignOn = defineComponent({
    setup() {
      const step = ref<'username' | 'password'>('username');
      const username = ref('');
      const password = ref('');
      const showPassword = ref(false);
      const error = ref('');

      function onContinue() {
        if (!username.value) return;
        error.value = '';
        step.value = 'password';
      }

      function onSignOn() {
        const S = window.SANDBOX || {};
        if (username.value === S.user && password.value === S.password) {
          window.__sandbox?.done();
        } else {
          error.value = 'Invalid username or password.';
        }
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
        onContinue,
        onSignOn,
        togglePw,
      };
    },
    template: `
      <main class="auth-card">
        <div class="portal-brand">Woodgrove Portal</div>
        <h1>Sign On</h1>
        <form v-if="step === 'username'" @submit.prevent="onContinue" novalidate>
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
          <button type="submit" class="submit-btn" :disabled="!username">
            Continue
          </button>
        </form>
        <form v-else @submit.prevent="onSignOn" novalidate>
          <p class="user-chip">{{ username }}</p>
          <div v-if="error" class="error-banner" role="alert">{{ error }}</div>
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
          <button type="submit" class="submit-btn">
            Sign On
          </button>
        </form>
      </main>
    `,
  });

  createApp(VueSignOn).mount(container);
}

const container = document.getElementById('app');
if (container) {
  const params = new URLSearchParams(window.location.search);
  if (params.get('framework') === 'vue-lazy') {
    mountVueLazyApp(container);
  } else {
    createRoot(container).render(<ReactSignOnApp />);
  }
}
