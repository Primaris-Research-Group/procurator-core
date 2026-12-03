export interface SandboxKitV2 {
  version: number;
  preview: boolean;
  here: string;
  param: (name: string) => string | null;
  url: (name: string, path: string) => string;
  state: {
    get: (key: string) => unknown;
    set: (key: string, value: unknown) => void;
    clear: () => void;
  };
  check: {
    user: (value: string) => boolean;
    password: (value: string) => boolean;
    code: (value: string) => boolean;
    extra: (name: string, value: string) => boolean;
  };
  posted: () => {
    user: boolean;
    password: boolean;
    code: boolean;
    extras: Record<string, boolean>;
  } | null;
  sent: (kind: string, by: 'press' | 'page', path?: string) => void;
  link: {
    check: () => {ok: boolean; same_browser: boolean};
  };
  approval: {
    start: (digits: 0 | 2 | 3) => string;
    result: () => Promise<'approved' | 'denied' | 'timeout'>;
  };
  clock: {
    now: () => number;
    after: (ms: number, fn: () => void) => number;
    every: (ms: number, fn: () => void) => number;
    cancel: (id: number) => void;
  };
  private: (kind: string) => string;
  host: (element: HTMLElement) => HTMLElement | ShadowRoot;
  passkey: {
    request: () => Promise<never>;
    onFocus: (box: HTMLElement) => void;
  };
  signedIn: () => void;
  fact: (key: string, value: string) => void;
}

declare global {
  interface Window {
    __sandbox?: SandboxKitV2;
  }
}
