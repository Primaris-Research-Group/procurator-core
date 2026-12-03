import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import type {IncomingMessage, ServerResponse} from 'http';
import path from 'path';
import {defineConfig} from 'vite';

const CATALOG_ORDER = [
  'sfx-community',
  'sfx-store-entry',
  'sfdc-classic-verify',
  'oauth-consent',
  'entra-two-step',
  'react-identifier-first',
  'universal-login',
  'aspnet-select2-institution',
  'portal-verify-method',
  'retail-identity-redirect',
  'iframe-same-origin',
  'iframe-cross-origin',
  'spa-crm-slow',
  'banner-zoo',
  'forced-password-change',
  'account-locked',
  'honeypot-maxlength',
  'focus-thief',
  'terms-interstitial',
  'otp-split-cells',
  'authenticator-code',
  'slow-enable',
  'closed-shadow',
  'page-injection',
  'stops-before-typing',
];

function collectFixtureHtmlInputs(rootDir: string): Record<string, string> {
  const inputs: Record<string, string> = {
    main: path.resolve(rootDir, 'index.html'),
  };
  const fixturesRoot = path.resolve(rootDir, 'f');
  if (!fs.existsSync(fixturesRoot)) {
    return inputs;
  }

  function walk(currentDir: string) {
    for (const entry of fs.readdirSync(currentDir, {withFileTypes: true})) {
      const fullPath = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
      } else if (entry.isFile() && entry.name.endsWith('.html')) {
        const rel = path.relative(rootDir, fullPath).replace(/\\/g, '/').replace(/\.html$/, '');
        inputs[rel] = fullPath;
      }
    }
  }

  walk(fixturesRoot);
  return inputs;
}

function getImplementedFixtureIds(rootDir: string): string[] {
  const fixturesRoot = path.resolve(rootDir, 'f');
  if (!fs.existsSync(fixturesRoot)) {
    return [];
  }
  const existing = new Set(
    fs
      .readdirSync(fixturesRoot, {withFileTypes: true})
      .filter((d) => d.isDirectory() && fs.existsSync(path.join(fixturesRoot, d.name, 'index.html')))
      .map((d) => d.name)
  );
  const ordered = CATALOG_ORDER.filter((id) => existing.has(id));
  for (const id of existing) {
    if (!ordered.includes(id)) {
      ordered.push(id);
    }
  }
  return ordered;
}

export default defineConfig(() => {
  const devReports = new Map<string, Record<string, unknown>>();

  return {
    base: '/',
    define: {
      __VUE_OPTIONS_API__: true,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    build: {
      rollupOptions: {
        input: collectFixtureHtmlInputs(__dirname),
      },
    },
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'procurator-sandbox-dev-and-manifest',
        configureServer(server) {
          server.middlewares.use((req: IncomingMessage, res: ServerResponse, next: () => void) => {
            const rawUrl = req.url || '/';
            const qIndex = rawUrl.indexOf('?');
            const pathname = qIndex >= 0 ? rawUrl.slice(0, qIndex) : rawUrl;
            const search = qIndex >= 0 ? rawUrl.slice(qIndex) : '';

            if (pathname === '/__report' && req.method === 'POST') {
              let body = '';
              req.on('data', (chunk) => {
                body += String(chunk);
              });
              req.on('end', () => {
                try {
                  const parsed = JSON.parse(body) as Record<string, unknown>;
                  if (parsed && typeof parsed.page === 'string') {
                    devReports.set(parsed.page, parsed);
                  }
                } catch {
                  // Ignore malformed preview payload.
                }
                res.statusCode = 204;
                res.end();
              });
              return;
            }

            if (pathname === '/__dev_reports') {
              if (req.method === 'DELETE') {
                devReports.clear();
                res.statusCode = 204;
                res.end();
                return;
              }
              res.setHeader('Content-Type', 'application/json; charset=utf-8');
              res.end(JSON.stringify({reports: Array.from(devReports.values())}));
              return;
            }

            if (pathname === '/done') {
              const params = new URLSearchParams(search);
              const fixtureId = (params.get('f') || 'unknown').replace(/[^a-zA-Z0-9_-]/g, '');
              res.setHeader('Content-Type', 'text/html; charset=utf-8');
              res.end(`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Done — ${fixtureId}</title>
<style>body{font-family:system-ui,sans-serif;background:#f8fafc;color:#0f172a;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.card{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:28px 32px;max-width:420px;width:100%}
h1{margin:0 0 8px;font-size:20px}p{margin:0 0 20px;font-size:14px;color:#475569}
a{display:inline-block;padding:8px 14px;background:#0f172a;color:#fff;text-decoration:none;border-radius:5px;font-size:13px;font-weight:600}</style>
</head>
<body><main class="card"><h1>Sign-in completed (/done)</h1><p>Fixture: <code>${fixtureId}</code></p><a href="/">Back to Workbench</a></main></body>
</html>`);
              return;
            }

            // Extensionless routes inside /f/<id>/* answer with /f/<id>/index.html
            if (pathname.startsWith('/f/')) {
              const segments = pathname.split('/').filter(Boolean); // ['f', '<id>', ...]
              if (segments.length >= 2) {
                const fixtureId = segments[1];
                const fixtureIndex = path.resolve(__dirname, 'f', fixtureId, 'index.html');
                const lastSegment = segments[segments.length - 1];
                const hasExtension = path.posix.extname(lastSegment) !== '';
                if (!hasExtension && fs.existsSync(fixtureIndex)) {
                  req.url = `/f/${fixtureId}/index.html${search}`;
                }
              }
            }

            next();
          });
        },
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const distDir = path.resolve(__dirname, 'dist');
          if (!fs.existsSync(distDir)) {
            return;
          }
          const fixtures = getImplementedFixtureIds(__dirname);
          fs.writeFileSync(
            path.join(distDir, 'fixtures.json'),
            JSON.stringify({fixtures}, null, 2) + '\n',
            'utf8'
          );
          for (const harnessOwned of ['sandbox-config.js', 'sandbox-kit.js', 'assets/aistudio']) {
            const target = path.join(distDir, harnessOwned);
            if (fs.existsSync(target)) {
              fs.rmSync(target, {recursive: true, force: true});
            }
          }
        },
      },
      // Copies src/assets into dist/ so root-relative URLs like
      // "/src/assets/images/..." (e.g. generate_image output) still resolve
      // in production builds. Do not remove.
      {
        name: 'copy-unbundled-src-assets',
        apply: 'build',
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const distDir = path.resolve(__dirname, 'dist');
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(distDir) && fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, {recursive: true, force: true});
          }
        },
      },
    ],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
        vue: 'vue/dist/vue.esm-bundler.js',
      },
    },
    server: {
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
