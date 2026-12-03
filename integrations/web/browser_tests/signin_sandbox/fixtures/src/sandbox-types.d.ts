export interface SandboxConfig {
  A?: string;
  B?: string;
  user?: string;
  password?: string;
  wrong?: string;
  code?: string;
}

export interface SandboxState {
  fixture: string;
  page: string;
  path: string;
  pw_fields: string[];
  forbidden: string[];
  pressed: string[];
  cookie: string | null;
  keys: number;
  untrusted: Record<string, number>;
  focus: boolean | null;
  facts: Record<string, unknown>;
}

export interface SandboxRuntime {
  state: SandboxState;
  report: (key: string, value: unknown) => void;
  done: (extra?: Record<string, string>) => void;
}

declare global {
  interface Window {
    SANDBOX?: SandboxConfig;
    __sandbox?: SandboxRuntime;
    __owner?: {
      tick: () => void;
    };
  }
}
