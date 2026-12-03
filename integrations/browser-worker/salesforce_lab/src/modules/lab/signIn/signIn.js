import { LightningElement } from 'lwc';
import { lab, count, value, ACCOUNT } from 'lab/notes';
// A sign-in page of the shape read on a real Experience Cloud site (Nov 21 and Dec 3, 2026): it opens on the JOIN tab, which has
// an e-mail and a password box of its own; "Welcome back" opens the sign-in boxes; the button stays disabled until the
// components have registered both values. Everything is a Lightning base component in a shadow root.
export default class SignIn extends LightningElement {
    back = !!window.__LAB_OPEN; email = ''; password = ''; error = '';
    get joinSelected() { return String(!this.back); }
    get backSelected() { return String(this.back); }
    get incomplete() { return !(this.email && this.password); }
    pickJoin() { this.back = false; }
    pickBack() { this.back = true; count('tabs'); }
    changed(e) { this[e.target.name] = e.detail.value; }
    ticked(e) { value('remember', e.target.checked); }
    joinTyped(e) { value(e.target.name, String(e.detail.value || '').length); count('joinTyped'); }
    join(e) { e.preventDefault(); count('joins'); }
    enter(e) { e.preventDefault(); this.submit(e); }
    submit(e) {
        if (e && e.preventDefault) e.preventDefault();
        if (this.incomplete) return;
        count('signs');
        const a = ACCOUNT();
        if (this.email === a.user && this.password === a.password) {
            lab().signedIn = true;
            if (/^https?:$/.test(window.location.protocol)) window.location.href = '/home';
            else this.error = '';
        } else { count('bad'); this.error = 'Your login attempt has failed. Make sure the username and password are correct.'; }
    }
}
