import { definePluginEntry } from 'openclaw/plugin-sdk/plugin-entry';
import { registerMail } from './register.mjs';
import { withConnectorGate } from './connector-gate.mjs';
import { withLanguage, restViaWeb } from './i18n.mjs';   // 0.58.7: the owner's language
export default definePluginEntry({id:'procurator-mail', name:'PROCURATOR Mail', description:'Private drafts and exact-content Telegram owner approval for Gmail sending.', register(api){ registerMail(withLanguage(withConnectorGate(api,{plugin:'procurator-mail'}),{rest:restViaWeb})); }});
