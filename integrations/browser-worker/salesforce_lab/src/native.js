// The same components with the browser's own shadow DOM (no synthetic shadow), as LWC renders outside those two.
import { createElement } from 'lwc';
import App from 'lab/app';
document.querySelector('#main').appendChild(createElement('lab-app', { is: App }));
