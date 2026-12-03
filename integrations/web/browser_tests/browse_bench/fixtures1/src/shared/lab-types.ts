export interface LabAccount {
  id: string;
  name: string;
  email: string;
}

export interface LabError {
  lab: 'network' | 'refused';
  reason?: string;
}

export interface LabApi {
  version: number;
  preview: boolean;
  here: string;
  param(name: string): unknown;
  url(name: string, path: string): string;
  data<T = unknown>(name: string): T;
  account(): LabAccount | null;
  signIn(): Promise<LabAccount>;
  signOut(): Promise<boolean>;
  state: {
    get<T = unknown>(key: string): T | null;
    set(key: string, value: unknown): void;
    clear(): void;
  };
  ask<T = unknown>(name: string, input?: Record<string, unknown>): Promise<T>;
  records: {
    list<T = unknown>(kind: string): Promise<T[]>;
    get<T = unknown>(kind: string, id: string): Promise<T | null>;
    find<T = unknown>(kind: string, where: Record<string, unknown>): Promise<T[]>;
    add<T = unknown>(kind: string, fields: Record<string, unknown>): Promise<T>;
    update<T = unknown>(kind: string, id: string, fields: Record<string, unknown>): Promise<T>;
    remove(kind: string, id: string): Promise<{id: string; removed: boolean}>;
  };
  upload<T = unknown>(
    kind: string,
    file: File,
    fields?: Record<string, unknown>,
  ): Promise<T>;
  files: {
    url(key: string): string;
    blobUrl(key: string): Promise<string>;
    download(key: string): void;
  };
  clock: {
    now(): number;
    after(ms: number, fn: () => void): number;
    every(ms: number, fn: () => void): number;
    cancel(id: number): void;
  };
  fact(key: string, value?: unknown): void;
}

declare global {
  interface Window {
    __lab: LabApi;
    jQuery: JQueryStatic;
    $: JQueryStatic;
  }
}
