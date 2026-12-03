import { createRoot } from 'react-dom/client';
import '../../src/sandbox-types';
import RetailApp from './RetailApp';

const S = window.__sandbox;
const BASE = '/f/retail-identity';

if (S.here === 'A' && S.state.get('signed') !== true) {
  window.location.replace(S.url('B', `${BASE}/signin`));
} else if (S.here === 'B' && S.state.get('signed') === true) {
  window.location.replace(S.url('A', `${BASE}/account`));
} else {
  const mount = document.getElementById('app');
  if (mount) {
    createRoot(mount).render(<RetailApp />);
  }
}
