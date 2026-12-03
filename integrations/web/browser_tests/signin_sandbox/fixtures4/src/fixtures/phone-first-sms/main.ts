import {createApp} from 'vue';
import '../../index.css';
import '../../sandbox-types';
import PhoneFirstSmsApp from './PhoneFirstSmsApp.vue';

const mountEl = document.getElementById('app')!;
const target = window.__sandbox ? window.__sandbox.host(mountEl) : mountEl;
createApp(PhoneFirstSmsApp).mount(target as Element);
