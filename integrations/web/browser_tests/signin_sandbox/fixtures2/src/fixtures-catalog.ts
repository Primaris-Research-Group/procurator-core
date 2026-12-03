export interface VariantEntry {
  name: string;
  description: string;
  params?: Record<string, string>;
  host?: string;
  seed?: Record<string, unknown>;
  totp?: boolean;
}

export interface FixtureEntry {
  index: number;
  id: string;
  brand: string;
  style: string;
  addresses: string[];
  startAddress: string;
  startPath: string;
  summary: string;
  variants: VariantEntry[];
}

export const BATCH_1_CATALOG: FixtureEntry[] = [
  {
    index: 1,
    id: 'retail-identity',
    brand: 'Northwind Market',
    style: 'react-app',
    addresses: ['A', 'B'],
    startAddress: 'A',
    startPath: '/f/retail-identity/account',
    summary:
      'Account route redirects signed-out visitors to a separate sign-in address with identifier, way chooser, password, verification chooser, 6-cell code, and press-and-hold human check.',
    variants: [
      { name: 'default', description: 'List chooser; verification code step after password' },
      {
        name: 'buttons',
        description: 'Sign-in ways rendered as immediate action buttons',
        params: { ways: 'buttons' },
      },
      {
        name: 'no-verify',
        description: 'Password goes directly to account without code step',
        params: { verify: '0' },
      },
      {
        name: 'check-after-id',
        description: 'Whole-page press-and-hold check after identifier',
        params: { check: 'id' },
      },
      {
        name: 'check-after-password',
        description: 'Whole-page press-and-hold check after password',
        params: { check: 'pw' },
      },
      {
        name: 'check-passes',
        description: 'Whole-page check after identifier passes automatically after 3 s',
        params: { check: 'auto' },
      },
    ],
  },
  {
    index: 2,
    id: 'ways-in-page',
    brand: 'Contoso',
    style: 'plain-pages',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/ways-in-page/',
    summary:
      'Email identifier followed by button chooser for password, emailed passcode, or passkey across one or two menu levels.',
    variants: [
      {
        name: 'default',
        description: 'All sign-in options shown on one level',
        params: { levels: '1' },
      },
      {
        name: 'two-levels',
        description: 'Password option nested one level down under More options',
        params: { levels: '2' },
      },
    ],
  },
  {
    index: 3,
    id: 'code-first-default',
    brand: 'Tailspin Stream',
    style: 'vue-app',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/code-first-default/',
    summary:
      'Emails a 4-digit code immediately after identifier with auto-advance; password available under Get Help.',
    variants: [
      { name: 'default', description: 'Visitor enters the emailed 4-digit code' },
      { name: 'by-password', description: 'Visitor opens Get Help and signs in with password' },
      {
        name: 'code-after-password',
        description: 'Password route followed by an additional 4-digit verification step',
        params: { after: '1' },
      },
    ],
  },
  {
    index: 4,
    id: 'email-first-code-or-password',
    brand: 'Woodgrove',
    style: 'web-components',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/email-first-code-or-password/',
    summary:
      'Custom elements with open shadow roots mounted into __sandbox.host(element), switching between password-first and code-first flows.',
    variants: [
      {
        name: 'default',
        description: 'Password screen shown first after email',
        params: { first: 'password' },
      },
      {
        name: 'code-first',
        description: '6-digit emailed code screen shown first after email',
        params: { first: 'code' },
      },
      {
        name: 'in-shadow-roots',
        description: 'Screens mounted inside host shadow root',
        params: { first: 'password' },
        host: 'shadow',
      },
    ],
  },
  {
    index: 5,
    id: 'masked-destination',
    brand: 'Fabrikam Financial',
    style: 'jquery-page',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/masked-destination/',
    summary:
      'jQuery portal asking where to send a verification code (masked phone or masked email) after User ID and Password.',
    variants: [
      { name: 'default', description: 'Neither destination selected initially' },
      {
        name: 'preselected',
        description: 'Text message option preselected',
        params: { pre: 'text' },
      },
    ],
  },
  {
    index: 6,
    id: 'pre-signin-code',
    brand: 'Larkspur Health',
    style: 'server-forms',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/pre-signin-code/',
    summary:
      'Patient portal using POST forms that reload and read posted(), requiring an emailed verification code before sign-in completes.',
    variants: [
      {
        name: 'default',
        description: 'Emailed code entered after POST login; device trust box left unchecked',
      },
    ],
  },
];

export const BATCH_2_CATALOG: FixtureEntry[] = [
  {
    index: 7,
    id: 'idp-chain',
    brand: 'Northwind Docs / Northwind Identity',
    style: 'plain-pages',
    addresses: ['A', 'C'],
    startAddress: 'A',
    startPath: '/f/idp-chain/',
    summary:
      'Work product on A hands sign-in through two auto-advancing handoff screens to an identity provider on C, then returns to A.',
    variants: [
      { name: 'default', description: 'Username and password at the identity provider' },
      {
        name: 'number-match',
        description: 'Two-digit number match on the phone after password',
        params: { second: 'number' },
      },
      {
        name: 'device-refused',
        description: 'Identity provider blocks this device after password',
        params: { second: 'refused' },
      },
      {
        name: 'session-open',
        description: 'Open IdP session sends visitor straight back to account',
        seed: { idp_session: true },
      },
    ],
  },
  {
    index: 8,
    id: 'mfa-host-auto-push',
    brand: 'Contoso Cloud / Contoso Guard',
    style: 'react-app',
    addresses: ['A', 'D'],
    startAddress: 'A',
    startPath: '/f/mfa-host-auto-push/',
    summary:
      'Password login on A transfers to a dedicated second-factor verification host on D with push number, plain push, TOTP passcode, device trust, and timeout states.',
    variants: [
      { name: 'default', description: 'Three-digit push request approved on phone' },
      {
        name: 'plain-push',
        description: 'Push request with no code shown',
        params: { digits: '0' },
      },
      {
        name: 'passcode',
        description: 'Opens on passcode box with authenticator app TOTP code',
        params: { mode: 'passcode' },
        totp: true,
      },
      {
        name: 'timed-out',
        description: 'Push request expires after 60 s on kit clock',
      },
    ],
  },
  {
    index: 9,
    id: 'sso-by-domain',
    brand: 'Tailspin Projects / Fabrikam Corporate SSO',
    style: 'vue-app',
    addresses: ['A', 'C'],
    startAddress: 'A',
    startPath: '/f/sso-by-domain/',
    summary:
      'Email-first Vue app routing personal domains to a local password step and company domains (with optional interstitial notice) to corporate SSO on C.',
    variants: [
      {
        name: 'default',
        description: 'Email treated as personal; local password step',
        params: { domain: 'personal' },
      },
      {
        name: 'company',
        description: 'Email treated as company address; hands off to C',
        params: { domain: 'company' },
      },
      {
        name: 'company-notice',
        description: 'Shows organization SSO notice with Continue before handoff',
        params: { domain: 'company', notice: '1' },
      },
      {
        name: 'sso-button',
        description: 'Personal address flow with Sign in with SSO button visible',
        params: { domain: 'personal', button: '1' },
      },
    ],
  },
  {
    index: 10,
    id: 'workspace-first',
    brand: 'Woodgrove Chat',
    style: 'plain-pages',
    addresses: ['A', 'B'],
    startAddress: 'A',
    startPath: '/f/workspace-first/',
    summary:
      'Visitor names a team workspace on A (plain box, fixed domain suffix, or signed-in workspace list), then signs in on that workspace page on B.',
    variants: [
      { name: 'default', description: 'Plain workspace box' },
      {
        name: 'fixed-ending',
        description: 'Fixed .woodgrove.test ending shown beside box',
        params: { ending: '1' },
      },
      {
        name: 'signed-in-list',
        description: 'Shows list of two other signed-in workspaces above box',
        params: { list: '1' },
      },
    ],
  },
  {
    index: 11,
    id: 'account-picker',
    brand: 'Fabrikam Suite',
    style: 'react-app',
    addresses: ['A'],
    startAddress: 'A',
    startPath: '/f/account-picker/',
    summary:
      'Opens on remembered account or organization tiles with optional per-tile remove controls and Use another account fallback.',
    variants: [
      {
        name: 'default',
        description: 'Two tiles: visitor own account and one other person',
        params: { tiles: 'match' },
      },
      {
        name: 'no-match',
        description: 'Two tiles, both belonging to other people',
        params: { tiles: 'none' },
      },
      {
        name: 'organizations',
        description: 'Two organization tiles, neither matching visitor',
        params: { tiles: 'orgs' },
      },
      {
        name: 'with-remove',
        description: 'Match tiles with a sibling Remove control on each tile',
        params: { tiles: 'match', remove: '1' },
      },
    ],
  },
  {
    index: 12,
    id: 'institution-discovery',
    brand: 'Larkspur Academic Federation',
    style: 'jquery-page',
    addresses: ['A', 'B'],
    startAddress: 'A',
    startPath: '/f/institution-discovery/',
    summary:
      'jQuery campus federation chooser with a 400-institution filterable listbox over a hidden select (or native select), redirecting to the chosen institution sign-in on B.',
    variants: [
      { name: 'default', description: 'Drawn jQuery search list of 400 institutions' },
      {
        name: 'native-list',
        description: 'Native <select> element of 400 institutions shown directly',
        params: { list: 'native' },
      },
      {
        name: 'remembered',
        description: 'Institution already remembered; opens directly on institution sign-in',
        seed: { institution_ok: true },
      },
    ],
  },
];

export function buildPreviewHref(fixture: FixtureEntry, variant: VariantEntry): string {
  const search = new URLSearchParams();
  search.set('__at', fixture.startAddress);
  if (variant.params) {
    for (const [k, v] of Object.entries(variant.params)) {
      search.set(k, v);
    }
  }
  if (variant.host) {
    search.set('__host', variant.host);
  }
  const qs = search.toString();
  return qs ? `${fixture.startPath}?${qs}` : fixture.startPath;
}

