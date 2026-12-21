// The owner's language in Telegram (0.58.7, Dec 21 2026): /language (also /idioma), and the line that tells the model to
// answer in it. The setting itself lives in the web broker (broker.py: action "language"); i18n.mjs reads it.
import {language, replyLine, LANGS, normalize, setLanguage} from './i18n.mjs';

const NAMES = {en: 'English', es: 'Español'};
export function languageText(lang) {
  return lang === 'es'
    ? 'Idioma: Español. Le escribiré en español, y las tarjetas de aprobación y los avisos de PROCURATOR llegarán en español.\n' +
      'Lo que no cambia: las líneas de comando (/mailsend …), los códigos de aprobación y las palabras propias de un sitio web o de un correo.\n' +
      'Lo que escribo a otras personas en su nombre va en el idioma de quien lo recibe.\n' +
      'Para volver al inglés: /language en'
    : 'Language: English. Replies, approval cards and notices are in English.\nPara cambiar a español: /language es (o /idioma es)';
}
export const usageText = lang => lang === 'es'
  ? 'Idioma actual: ' + NAMES[lang] + '.\nPara cambiarlo: /language es (Español) o /language en (English). También puede cambiarlo en el panel, en Configuración.'
  : 'Language now: ' + NAMES[lang] + '.\nTo change it: /language es (Español) or /language en (English). You can also change it on the dashboard, in Settings.';

export function registerLanguage(api, {call, ownerContext = () => {}, log = m => console.log('[procurator-web] ' + m)} = {}) {
  const handler = async ctx => {
    try {
      ownerContext(ctx);
      const arg = String(ctx.args ?? '').trim();
      if (!arg) return {text: usageText(language())};
      const want = normalize(arg);
      if (!want) return {text: language() === 'es' ? 'Los idiomas son: es (Español) y en (English). Ejemplo: /language es' : 'The languages are: en (English) and es (Español). Example: /language es'};
      const r = await call('language', {set: want}, true);
      const now = normalize(r?.language) || want;
      setLanguage(null);                            // read the file again on the next message
      log('language set to ' + now);
      return {text: languageText(now)};
    } catch (e) { return {text: String(e?.message || e).slice(0, 300)}; }
  };
  for (const name of ['language', 'idioma']) {
    try {
      api.registerCommand?.({name, description: name === 'idioma' ? 'Cambiar el idioma de PROCURATOR: /idioma es (Español) o /idioma en (English).'
        : 'Choose the language PROCURATOR writes to you in: /language es (Español) or /language en (English).',
        channels: ['telegram'], requireAuth: true, acceptsArgs: true, handler});
    } catch (e) { console.warn('[procurator-web] command /' + name + ' not registered: ' + (e?.message || e)); }
  }
  // Every conversation of every agent: the model writes to the owner in the owner's language. English adds nothing.
  try {
    api.on?.('before_prompt_build', (_event, ctx) => {
      try { ctx?.hookInvocation?.assertActive?.(); const line = replyLine(language()); return line ? {appendSystemContext: line} : undefined; } catch { return undefined; }
    }, {priority: 81, registrationId: 'procurator-language'});
  } catch (e) { console.warn('[procurator-web] language hook not registered: ' + (e?.message || e)); }
  return {LANGS};
}
