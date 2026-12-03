// 0.34.1 (Nov 10): call reviews reach the owner through the browser broker's owner socket, which adds Telegram copy buttons
// for the closing /callapprove and /callcancel lines (copy only: the owner still sends the line; nothing approves by a tap).
// The gateway's own send cannot carry copy buttons on OpenClaw 2026.10.9, so when the broker cannot be reached the caller
// falls back to the plain gateway send it used before. Resolves true when the broker confirmed delivery, false otherwise.
import net from 'node:net';

export function ownerMessage(text, socketPath = '/run/procurator-web/approval.sock', timeoutMs = 20000) {
  return new Promise(resolve => {
    let data = '', done = false;
    const finish = ok => { if (!done) { done = true; clearTimeout(timer); try { s.destroy(); } catch { } resolve(ok); } };
    const s = net.createConnection(socketPath);
    const timer = setTimeout(() => finish(false), timeoutMs);
    s.on('connect', () => s.write(JSON.stringify({ action: 'owner_message', args: { text: String(text).slice(0, 4096) } }) + '\n'));
    s.on('data', d => { data += d; if (data.includes('\n')) { try { const r = JSON.parse(data.split('\n')[0]); finish(r.ok === true && r.result?.sent === true); } catch { finish(false); } } });
    s.on('error', () => finish(false));
    s.on('end', () => finish(false));
  });
}
