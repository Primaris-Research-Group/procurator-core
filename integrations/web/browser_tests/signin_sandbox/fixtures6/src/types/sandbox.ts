export interface SandboxPostedVerdict {
  user: boolean;
  password: boolean;
  code: boolean;
  extras: Record<string, boolean>;
}

export interface SandboxLinkVerdict {
  ok: boolean;
  same_browser: boolean;
}

export type SandboxAddress = 'A' | 'B' | 'C' | 'D' | 'E';
export type SandboxSendKind = 'code_text' | 'code_email' | 'code_call' | 'link_email' | 'push';
export type SandboxPrivateKind =
  | 'phone_masked'
  | 'email_masked'
  | 'other_account'
  | 'other_account_2'
  | 'org_name'
  | 'workspace_name'
  | 'own_user';

export interface SandboxAPI {
  version: number;
  preview: boolean;
  here: SandboxAddress;
  param(name: string): string | null;
  url(name: SandboxAddress, path: string): string;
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
  posted(): SandboxPostedVerdict | null;
  sent(kind: SandboxSendKind, by: 'press' | 'page', path?: string): void;
  link: {
    check(): SandboxLinkVerdict;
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
  private(kind: SandboxPrivateKind): string;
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
