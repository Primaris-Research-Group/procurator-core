export interface VariantEntry {
  name: string;
  summary: string;
  query: string;
}

export interface FixtureEntry {
  index: number;
  id: string;
  brand: string;
  style:
    | 'web-components'
    | 'server-forms'
    | 'plain-pages'
    | 'react-app';
  addresses: string[];
  startPath: string;
  about: string;
  screens: string[];
  variants: VariantEntry[];
}

export const BATCH_3_FIXTURES: FixtureEntry[] = [
  {
    index: 1,
    id: 'hr-candidate-portal',
    brand: 'Northwind Careers',
    style: 'web-components',
    addresses: ['A'],
    startPath: '/f/hr-candidate-portal/',
    about: 'A careers portal built from custom elements with open shadow roots, opening on a method menu.',
    screens: ['menu', 'signin', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Method menu, then email and password with layered submit button',
        query: '',
      },
    ],
  },
  {
    index: 2,
    id: 'payroll-components',
    brand: 'Contoso Payroll',
    style: 'web-components',
    addresses: ['A'],
    startPath: '/f/payroll-components/',
    about: 'A payroll site whose form is built from nested custom elements inside the kit host container.',
    screens: ['user', 'pw', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Form drawn inside a deep tree of shadow roots',
        query: '?__host=deep',
      },
      {
        name: 'closed-root',
        summary: 'Form drawn inside a closed shadow root',
        query: '?__host=closed',
      },
      {
        name: 'on-the-page',
        summary: 'Form drawn directly on the page',
        query: '?__host=page',
      },
    ],
  },
  {
    index: 3,
    id: 'erp-one-screen',
    brand: 'Fabrikam Enterprise',
    style: 'server-forms',
    addresses: ['A'],
    startPath: '/f/erp-one-screen/',
    about: 'A business system with single-screen POST sign-in and a cookie dialog open on arrival.',
    screens: ['login', 'role', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Cookie notice, credentials, straight to the account',
        query: '',
      },
      {
        name: 'no-reason-once',
        summary: 'First right try fails with no reason given; second succeeds',
        query: '?fail=once',
      },
      {
        name: 'role-picker',
        summary: 'Session role selection after password verification',
        query: '?role=1',
      },
    ],
  },
  {
    index: 4,
    id: 'hosted-realm-login',
    brand: 'Woodgrove Projects',
    style: 'plain-pages',
    addresses: ['A', 'B'],
    startPath: '/f/hosted-realm-login/',
    about: 'An application whose sign-in runs on a second address and expires after five minutes.',
    screens: ['app', 'email', 'options', 'pw', 'late', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Signed in on address B within the five-minute window',
        query: '',
      },
      {
        name: 'expires',
        summary: 'Visitor waits more than five minutes on the email screen',
        query: '',
      },
    ],
  },
  {
    index: 5,
    id: 'universal-login',
    brand: 'Tailspin Cloud',
    style: 'react-app',
    addresses: ['A', 'C'],
    startPath: '/f/universal-login/',
    about: 'A single-page app that redirects automatically to a hosted sign-in page on address C.',
    screens: ['app', 'email', 'pw', 'back', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Automatic handoff to C, email step, password step, handoff back to A',
        query: '',
      },
    ],
  },
  {
    index: 6,
    id: 'spa-crm-slow',
    brand: 'Larkspur CRM',
    style: 'react-app',
    addresses: ['A'],
    startPath: '/f/spa-crm-slow/',
    about: 'A single-page app with a 4 s placeholder start, cookie modal, and 8 s sign-in response.',
    screens: ['loading', 'signin', 'account'],
    variants: [
      {
        name: 'default',
        summary: 'Slow start and slow response, preserving typed values',
        query: '',
      },
      {
        name: 'redraw',
        summary: 'Form is replaced once 1.2 s after first keystroke, clearing typed input',
        query: '?redraw=1',
      },
    ],
  },
];

export function filterFixtures(
  items: FixtureEntry[],
  styleFilter: string,
  query: string,
): FixtureEntry[] {
  const q = query.trim().toLowerCase();
  return items.filter((item) => {
    if (styleFilter !== 'all' && item.style !== styleFilter) {
      return false;
    }
    if (!q) return true;
    return (
      item.id.toLowerCase().includes(q) ||
      item.brand.toLowerCase().includes(q) ||
      item.about.toLowerCase().includes(q) ||
      item.variants.some((v) => v.name.toLowerCase().includes(q))
    );
  });
}
