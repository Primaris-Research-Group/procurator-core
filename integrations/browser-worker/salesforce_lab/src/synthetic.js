// The page runtime as Lightning Experience and Experience Builder sites load it: Salesforce's synthetic shadow first.
import '@lwc/synthetic-shadow';
import { createElement } from 'lwc';
import App from 'lab/app';
document.querySelector('#main').appendChild(createElement('lab-app', { is: App }));
