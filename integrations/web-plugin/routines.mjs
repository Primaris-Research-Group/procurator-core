// PROCURATOR Routines in Telegram (0.57.0; the rules are in integrations/web/routines.py, the settings page is dashboard › Routines).
//
// A routine is the owner's standing permission for one low-stakes step on one kind of page of one website, learned from cards the
// owner approved and granted on the dashboard with a passkey. Such a step then runs with fewer cards.
//
// What Telegram can do: look (/routines, /routine NAME) and TIGHTEN (/routines off, /routine NAME pause or delete, decline an offer).
// What it cannot: anything that lets more run without a card (turning Routines on, a routine back on, a higher limit, a new
// website, saving an offer). The broker refuses those without a passkey whatever this file sends: every call below says
// passkey:false, and the answer for such a request is the dashboard link.
//
// Nothing here is a tool: the assistant cannot list, change or create a routine. It only sees, in a step's result, that a
// routine ran the step (web_browser_review answers ran_without_card with the routine's name).

const NAME = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;
const ID = /^[a-f0-9]{16}$/;
const day = t => t ? new Date(t * 1000).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : 'never';
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;

export function listText(s) {
  const st = s.settings, lines = [];
  lines.push(`Routines: ${st.enabled ? 'ON' : 'OFF'}` + (st.enabled ? '' : ' (every step that needs a card gets one; nothing is recorded to learn from)'));
  lines.push(`Websites that may have routines: ${st.sites.length ? st.sites.map(x => x.domain).join(', ') : 'none yet'}`);
  if (s.routines.length) {
    lines.push('', 'Your routines:');
    for (const r of s.routines) {
      const state = r.expired && r.status === 'active' ? 'expired' : r.status;
      lines.push(`• ${r.name} — ${state}${r.paused_reason && r.status !== 'active' ? ' (' + r.paused_reason + ')' : ''}`,
        `  ${cap(r.what)}`,
        `  ${r.level === 1 ? 'one card starts each run' : 'no card'} · up to ${r.presses_per_run} presses a run · ${r.runs_today} of ${r.runs_per_day} runs today · expires ${day(r.expires)}`);
    }
  } else lines.push('', 'No routine yet. After a clean run of the same approved step on a listed website, you are offered one.');
  if (s.offers.length) {
    lines.push('', 'Offers waiting:');
    for (const o of s.offers) lines.push(`• ${cap(o.what)} (${o.count} approvals)`, `  Review and save (passkey): ${s.dashboard}/offer/${o.id}`, `  Not now: /routine offer ${o.id} no`);
  }
  lines.push('', 'Stop one: /routine NAME pause · Stop all: /routines off', `Turn on, add a website, change limits, turn one back on (needs your passkey): ${s.dashboard}`);
  return lines.join('\n');
}

export function oneText(r, s) {
  const state = r.expired && r.status === 'active' ? 'expired' : r.status;
  const last = (s.runs || []).filter(x => x.name === r.name).slice(0, 3)
    .map(x => `  ${day(x.started)}: ${x.presses} press${x.presses === 1 ? '' : 'es'} without a card · ${x.status === 'active' ? 'running' : x.end_reason || x.status} · ${s.dashboard}/run/${x.id}`);
  return [`${r.name} — ${state}${r.paused_reason && r.status !== 'active' ? ' (' + r.paused_reason + ')' : ''} · version ${r.version}`, cap(r.what),
    `${r.level === 1 ? 'One card starts each run' : 'No card'} · up to ${r.presses_per_run} presses a run · ${r.runs_per_day} runs a day · machines: ${r.machines === 'all' ? 'all' : r.machines.join(', ')} · expires ${day(r.expires)}`,
    ...(r.hints?.length ? ['Route it learned: ' + r.hints.join(' → ')] : []),
    ...(last.length ? ['Last runs:', ...last] : ['No run yet.']),
    `/routine ${r.name} pause · /routine ${r.name} delete · change it or turn it back on: ${s.dashboard}`].join('\n');
}

const USAGE = 'Use /routines (list) · /routines off · /routine NAME · /routine NAME pause · /routine NAME delete · /routine offer ID no';

export function registerRoutines(api, call, ownerContext) {
  const state = () => call('routines_state', {}, true);
  const change = c => call('routines_change', { change: c, passkey: false, by: 'owner (Telegram)' }, true);

  api.registerCommand({ name: 'routines', description: 'Routines (steps that run with fewer cards): /routines · /routines off', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try {
      ownerContext(ctx);
      const arg = (ctx.args ?? '').trim().toLowerCase();
      if (!arg) return { text: listText(await state()) };
      if (arg === 'off') {
        await change({ kind: 'settings', set: { enabled: false } });
        return { text: 'Routines is off. Every step that needs a card gets one from now on; your routines and website list are kept. Turning it on again needs your passkey on the dashboard.' };
      }
      if (arg === 'on') {
        const s = await state();
        return { text: s.settings.enabled ? 'Routines is already on.' : `Turning Routines on lets steps run without a card, so it needs your passkey: ${s.dashboard}` };
      }
      return { text: USAGE };
    } catch (e) { return { text: e.message }; }
  } });

  api.registerCommand({ name: 'routine', description: 'One routine: /routine NAME · /routine NAME pause · /routine NAME delete · /routine offer ID no', channels: ['telegram'], requireAuth: true, acceptsArgs: true, async handler(ctx) {
    try {
      ownerContext(ctx);
      const parts = (ctx.args ?? '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      if (!parts.length) return { text: USAGE };
      if (parts[0] === 'offer') {
        if (parts.length !== 3 || !ID.test(parts[1]) || !['no', 'decline'].includes(parts[2])) {
          const s = await state();
          return { text: `An offer is saved on the dashboard, with your passkey: ${s.dashboard}\nTo decline one: /routine offer ID no` };
        }
        await change({ kind: 'offer_decline', offer: parts[1] });
        return { text: 'Declined. That step keeps its cards; I will not offer it again for 30 days.' };
      }
      if (!NAME.test(parts[0]) || parts.length > 2) return { text: USAGE };
      const s = await state();
      const r = s.routines.find(x => x.name === parts[0]);
      if (!r) return { text: `No routine is called "${parts[0]}". /routines lists them.` };
      const verb = parts[1];
      if (!verb) return { text: oneText(r, s) };
      if (verb === 'pause' || verb === 'off' || verb === 'stop') {
        await change({ kind: 'pause', id: r.id });
        return { text: `"${r.name}" is paused. Its step gets a card again, starting now. Turning it back on needs your passkey: ${s.dashboard}` };
      }
      if (verb === 'delete') {
        await change({ kind: 'delete', id: r.id });
        return { text: `"${r.name}" is deleted. Its runs stay in the record.` };
      }
      if (verb === 'resume' || verb === 'on') return { text: `Turning a routine back on lets steps run without a card, so it needs your passkey: ${s.dashboard}` };
      return { text: USAGE };
    } catch (e) { return { text: e.message }; }
  } });
}
