export interface SandboxPostedResult {
  user: boolean;
  password: boolean;
  code: boolean;
  extras: Record<string, boolean>;
}

export interface SandboxAPI {
  version: number;
  preview: boolean;
  here: 'A' | 'B' | 'C' | 'D' | 'E';
  param(name: string): string | null;
  url(name: string, path: string): string;
  state: {
    get(key: string): unknown;
    set(key: string, value: unknown): void;
    clear(): void;
  };
  check: {
    user(value: string): boolean;
    password(value: string): boolean;
    code(value: string): boolean;
    extra(name: string, value: string): boolean;
  };
  posted(): SandboxPostedResult | null;
  sent(
    kind: 'code_text' | 'code_email' | 'code_call' | 'link_email' | 'push',
    by: 'press' | 'page',
    path?: string
  ): void;
  link: {
    check(): { ok: boolean; same_browser: boolean };
  };
  approval: {
    start(digits: 0 | 2 | 3): string;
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
      | 'own_user'
      | 'other_account'
      | 'other_account_2'
      | 'org_name'
      | 'workspace_name'
  ): string;
  host(el: HTMLElement): HTMLElement | ShadowRoot;
  passkey: {
    request(): Promise<never>;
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

declare module '*.vue' {
  import type { DefineComponent } from 'vue';
  const component: DefineComponent<Record<string, never>, Record<string, never>, unknown>;
  export default component;
}
