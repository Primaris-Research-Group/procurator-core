import { LightningElement } from 'lwc';
import { count } from 'lab/notes';
// A component in light DOM (no shadow root), as the standard parts of an LWR site are.
export default class LightCard extends LightningElement {
    static renderMode = 'light';
    pressed() { count('chats'); }
}
