import { LightningElement } from 'lwc';
import { count, value } from 'lab/notes';
// A screen flow: steps with Next and Previous, a required field that is checked on Next, a spinner while "the server" answers,
// and a dialog before the last step. The shape of a Salesforce screen flow or an OmniScript on a site.
export default class Flow extends LightningElement {
    step = 1; what = ''; story = ''; busy = false; asking = false; done = false;
    kinds = [{ label: 'An item was missing', value: 'missing' }, { label: 'An item was damaged', value: 'damaged' }, { label: 'Something else', value: 'else' }];
    get one() { return this.step === 1 && !this.done; }
    get two() { return this.step === 2 && !this.done; }
    get three() { return this.step === 3 && !this.done; }
    get canGoBack() { return this.step > 1 && !this.done; }
    get canGoOn() { return this.step < 3 && !this.done; }
    picked(e) { this.what = e.detail.value; value('what', this.what); }
    typed(e) { this.story = e.detail.value; value('story', this.story); }
    previous() { this.step -= 1; count('previous'); }
    next() {
        const field = this.template.querySelector('lightning-radio-group,lightning-textarea');
        if (field && !field.reportValidity()) { count('refused'); return; }
        count('next'); this.busy = true;
        // eslint-disable-next-line @lwc/lwc/no-async-operation
        setTimeout(() => { this.busy = false; this.step += 1; }, 600);
    }
    ask() { this.asking = true; count('asked'); }
    cancel() { this.asking = false; count('cancelled'); }
    finish() { this.asking = false; this.done = true; count('finished'); }
}
