export interface SandboxPosted {
  user: boolean;
  password: boolean;
  code: boolean;
  extras: Record<string, boolean>;
}

export interface SandboxLinkResult {
  ok: boolean;
  same_browser: boolean;
}

export type ApprovalStatus = 'approved' | 'denied' | 'timeout';
export type SendKind = 'code_text' | 'code_email' | 'code_call' | 'link_email' | 'push';
export type SendBy = 'press' | 'page';
export type PrivateKind =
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
  here: string;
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
  posted(): SandboxPosted | null;
  sent(kind: SendKind, by: SendBy, path?: string): void;
  link: {
    check(): SandboxLinkResult;
  };
  approval: {
    start(digits: 0 | 2 | 3): string;
    result(): Promise<ApprovalStatus>;
  };
  clock: {
    now(): number;
    after(ms: number, fn: () => void): number;
    every(ms: number, fn: () => void): number;
    cancel(id: number): void;
  };
  private(kind: PrivateKind): string;
  host(element: HTMLElement): HTMLElement | ShadowRoot;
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
