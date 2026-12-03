import { createRoot } from 'react-dom/client';
import '../../src/sandbox-types';
import MfaHostApp from './MfaHostApp';

const S = window.__sandbox;
const BASE = '/f/mfa-host-auto-push';

if (S.here === 'D' && S.state.get('pw_ok') !== true) {
  window.location.replace(S.url('A', `${BASE}/`));
} else {
  const mount = document.getElementById('app');
  if (mount) {
    createRoot(mount).render(<MfaHostApp />);
  }
}
