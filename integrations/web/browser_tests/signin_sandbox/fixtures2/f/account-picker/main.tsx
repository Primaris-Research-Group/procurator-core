import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '../../src/sandbox-types';
import AccountPickerApp from './AccountPickerApp';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AccountPickerApp />
  </StrictMode>
);
