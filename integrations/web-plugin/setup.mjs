// PROCURATOR setup in Telegram (0.57.4; the list is integrations/web/setup_guide.py, the page is dashboard › Setup).
//
// /setup          where each part of this server stands, and the next step for each
// /setup check    the same, with a live check of each part (keys, HTTPS, Telegram, mail); about 20 seconds
//
// Read-only. Nothing here asks for or shows a key, password or code, and nothing here changes anything.
export function setupText(out, dashboard) {
  const lines = [String(out?.text || 'The setup list is not available right now.')];
  if (dashboard) lines.push('', `Dashboard › Setup: ${dashboard}`);
  return lines.join('\n');
}

export function registerSetup(api, call, ownerContext, dashboardBase = () => '') {
  api.registerCommand({
    name: 'setup', description: 'Setup: what is set up on this server and the next step for each part · /setup check (live check)',
    channels: ['telegram'], requireAuth: true, acceptsArgs: true,
    async handler(ctx) {
      try {
        ownerContext(ctx);
        const arg = String(ctx.args ?? '').trim().toLowerCase();
        if (arg && !/^check$/.test(arg)) return { text: 'Use /setup or /setup check.' };
        const action = arg ? 'setup_check' : 'setup_guide';
        const out = await call(action, { view: 'text' }, true);
        const base = dashboardBase();
        return { text: setupText(out, base ? base + '/setup' : '') };
      } catch (e) {
        return { text: 'The setup list could not be read: ' + String(e?.message || e).slice(0, 200) };
      }
    },
  });
}

// The manual's live block (support.mjs): this server's list for the assistant, names and states only.
export async function liveSetupBlock(call) {
  try {
    const out = await call('setup_guide', { view: 'model' }, true);
    return out?.text ? `\n\nThis server's setup now (live; follow its next steps exactly):\n${out.text}` : '';
  } catch {
    return '\n\nThis server\'s setup list could not be read just now; point the owner to Dashboard › Setup or /setup.';
  }
}
