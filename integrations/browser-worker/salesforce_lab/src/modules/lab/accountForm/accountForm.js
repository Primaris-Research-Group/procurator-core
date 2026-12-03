import { LightningElement } from 'lwc';
import { count, value } from 'lab/notes';
// A profile form made of Salesforce's own base components: what a member page of an Experience Cloud site is built from.
export default class AccountForm extends LightningElement {
    state = ''; store = 'north'; contact = 'email'; topic = ['offers']; saved = false;
    states = [{ label: 'Florida', value: 'FL' }, { label: 'New Jersey', value: 'NJ' }, { label: 'New York', value: 'NY' }, { label: 'Texas', value: 'TX' }];
    stores = [{ label: 'North store', value: 'north' }, { label: 'South store', value: 'south' }, { label: 'Harbor store', value: 'harbor' }];
    contacts = [{ label: 'Email', value: 'email' }, { label: 'Text message', value: 'text' }, { label: 'Phone call', value: 'call' }];
    topics = [{ label: 'Weekly offers', value: 'offers' }, { label: 'New recipes', value: 'recipes' }, { label: 'Store news', value: 'news' }];
    changed(e) { value(e.target.name, e.detail.value); count('changes'); }
    picked(e) { this[e.target.name === 'topics' ? 'topic' : e.target.name] = e.detail.value; value(e.target.name, e.detail.value); count('picks'); }
    ticked(e) { value(e.target.name, e.target.checked); count('ticks'); }
    save() { this.saved = true; count('saves'); }
}
