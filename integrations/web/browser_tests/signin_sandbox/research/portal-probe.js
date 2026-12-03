// Read-only structure probe for a sign-in page (Nov 27 portal survey). Reads no values, types nothing, presses nothing.
(async () => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const lab = e => { let t = ''; if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) t = l.innerText; }
    if (!t && e.closest('label')) t = e.closest('label').innerText; t = t || e.getAttribute('aria-label') || e.placeholder || '';
    return t.replace(/\s+/g, ' ').trim().slice(0, 60); };
  // A signed-in page is never read: stop at once if the page offers a way out.
  if ([...document.querySelectorAll('a,button')].some(e => vis(e) && /^\s*(sign|log)\s?(out|off)\s*$/i.test(e.innerText || ''))) return JSON.stringify({ url: location.origin, signedIn: true });
  const roots = [document]; let shadow = 0;
  for (const el of document.querySelectorAll('*')) if (el.shadowRoot) { roots.push(el.shadowRoot); shadow++; }
  const q = s => roots.flatMap(r => [...r.querySelectorAll(s)]);
  const snap = () => ({
    inputs: q('input,select,textarea').filter(e => e.type !== 'hidden').map(e => ({ tag: e.tagName.toLowerCase(), type: e.type || '', name: e.name || e.id || '',
      ac: e.autocomplete || '', req: !!e.required, label: lab(e), seen: vis(e), dis: !!e.disabled, ro: !!e.readOnly })).slice(0, 25),
    hidden: q('input[type=hidden]').map(e => e.name).filter(n => /viewstate|eventvalidation|token|csrf|__/i.test(n)).slice(0, 8),
    buttons: q('button,input[type=submit],input[type=button],[role=button]').filter(vis).map(e => ({ tag: e.tagName.toLowerCase(), type: e.type || '',
      text: (e.innerText || e.value || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 50), dis: !!e.disabled })).slice(0, 25),
  });
  const first = snap(); await new Promise(r => setTimeout(r, 3500)); const later = snap();
  const links = q('a[href]').filter(vis).map(a => ({ t: a.innerText.replace(/\s+/g, ' ').trim().slice(0, 50), host: (() => { try { const u = new URL(a.href, location.href); return u.host === location.host ? u.pathname.slice(0, 60) : u.host; } catch { return ''; } })() }))
    .filter(l => /sign|log|pass|forgot|reset|token|google|facebook|microsoft|apple|yahoo|cerner|athena|epic|central|practice|account|create|activate|code|mobile|espa|lang/i.test(l.t + ' ' + l.host)).slice(0, 30);
  const text = document.body.innerText.replace(/\s+/g, ' ');
  const hits = [...new Set((text.match(/[^.]{0,70}(attempt|lock|deactivat|captcha|passkey|two-step|2-step|verif|cookies|javascript|session|timed out|maintenance|browser is not)[^.]{0,70}/gi) || []).map(s => s.trim()))].slice(0, 12);
  let headers = {}; try { const r = await fetch(location.href, { method: 'HEAD', credentials: 'omit' }); headers = { xfo: r.headers.get('x-frame-options'), csp: (r.headers.get('content-security-policy') || '').match(/frame-ancestors[^;]*/)?.[0] || null }; } catch (e) { headers = { err: String(e).slice(0, 60) }; }
  return JSON.stringify({ url: location.origin + location.pathname, title: document.title.slice(0, 80), framesInPage: [...document.querySelectorAll('iframe')].map(f => { try { return new URL(f.src, location.href).host; } catch { return ''; } }),
    shadow, headers, langs: (q('select').find(s => /lang/i.test(s.name + s.id + lab(s))) || { options: [] }).options.length,
    hints: { angular: !!(window.angular || document.querySelector('[ng-version],[ng-app],[_ngcontent]')), react: !!(document.querySelector('[data-reactroot]') || window.React || [...document.querySelectorAll('div')].slice(0, 50).some(d => Object.keys(d).some(k => k.startsWith('__react')))),
      next: !!window.__NEXT_DATA__, vue: !!(window.Vue || document.querySelector('[data-v-app],[data-v-]')), webforms: !!(window.__doPostBack || document.querySelector('#__VIEWSTATE')), jquery: !!window.jQuery, knockout: !!window.ko },
    first, changed: JSON.stringify(first) !== JSON.stringify(later) ? later : 'same after 3.5 s', links, hits });
})()
