// What the lab pages record about themselves, for the battery to read: counters and values, in window.__lab and (where the
// page has storage) in sessionStorage. Invented values only.
export function lab() { if (!window.__lab) window.__lab = { counts: {}, values: {} }; return window.__lab; }
export function count(name) {
    const l = lab(); l.counts[name] = (l.counts[name] || 0) + 1;
    try { sessionStorage.setItem('lab.' + name, String(l.counts[name])); } catch (e) { /* a page without storage */ }
}
export function value(name, v) { lab().values[name] = v; }
export const ACCOUNT = () => window.__LAB_ACCOUNT || { user: 'owner@example.com', password: 'Right-Pass-123' };
