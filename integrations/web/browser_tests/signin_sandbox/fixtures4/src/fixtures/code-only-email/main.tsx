import {createRoot} from 'react-dom/client';
import '../../index.css';
import '../../sandbox-types';
import {CodeOnlyEmailApp} from './CodeOnlyEmailApp';

const mountEl = document.getElementById('app')!;
const target = window.__sandbox ? window.__sandbox.host(mountEl) : mountEl;
createRoot(target).render(<CodeOnlyEmailApp />);
