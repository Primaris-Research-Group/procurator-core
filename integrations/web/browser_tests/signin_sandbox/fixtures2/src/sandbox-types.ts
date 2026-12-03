export interface PostedVerdict {
  user: boolean;
  password: boolean;
  code: boolean;
  extras: Record<string, boolean>;
}

export interface SandboxAPI {
  version: number;
  preview: boolean;
  here: 'A' | 'B' | 'C' | 'D' | 'E' | string;
  param(name: string): string | null;
  url(name: string, path: string): string;
  state: {
    get<T = unknown>(key: string): T | null;
    set(key: string, value: unknown): void;
    clear(): void;
  };
  check: {
    user(value: string): boolean;
    password(value: string): boolean;
    code(value: string): boolean;
    extra(name: string, value: string): boolean;
  };
  posted(): PostedVerdict | null;
  sent(
    kind: 'code_text' | 'code_email' | 'code_call' | 'link_email' | 'push',
    by: 'press' | 'page',
    path?: string
  ): void;
  link: {
    check(): { ok: boolean; same_browser: boolean };
  };
  approval: {
    start(digits?: 0 | 2 | 3): string;
    result(): Promise<'approved' | 'denied' | 'timeout'>;
  };
  clock: {
    now(): number;
    after(ms: number, fn: () => void): number;
    every(ms: number, fn: () => void): number;
    cancel(id: number): void;
  };
  private(
    kind:
      | 'phone_masked'
      | 'email_masked'
      | 'other_account'
      | 'other_account_2'
      | 'org_name'
      | 'workspace_name'
      | 'own_user'
  ): string;
  host(el: HTMLElement): HTMLElement | ShadowRoot;
  passkey: {
    request(): Promise<unknown>;
    onFocus(box: HTMLElement): void;
  };
  signedIn(): void;
  fact(key: string, value: string): void;
}

declare global {
  interface Window {
    __sandbox: SandboxAPI;
  }
}
