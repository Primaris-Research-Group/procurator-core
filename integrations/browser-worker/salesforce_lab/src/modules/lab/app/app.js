import { LightningElement } from 'lwc';
export default class App extends LightningElement {
    page = window.__LAB_PAGE || 'signin';
    get isSignIn() { return this.page === 'signin'; }
    get isForm() { return this.page === 'form'; }
    get isFlow() { return this.page === 'flow'; }
}
