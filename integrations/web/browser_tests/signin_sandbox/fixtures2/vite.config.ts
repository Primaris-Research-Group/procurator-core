import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import { defineConfig } from 'vite';

const ALL_FIXTURES = [
  // Batch 1
  'retail-identity',
  'ways-in-page',
  'code-first-default',
  'email-first-code-or-password',
  'masked-destination',
  'pre-signin-code',
  // Batch 2
  'idp-chain',
  'mfa-host-auto-push',
  'sso-by-domain',
  'workspace-first',
  'account-picker',
  'institution-discovery',
] as const;

export default defineConfig(() => {
  const rollupInput: Record<string, string> = {
    main: path.resolve(__dirname, 'index.html'),
  };
  for (const id of ALL_FIXTURES) {
    const htmlPath = path.resolve(__dirname, 'f', id, 'index.html');
    if (fs.existsSync(htmlPath)) {
      rollupInput[`f/${id}/index`] = htmlPath;
    }
  }

  return {
    plugins: [
      react(),
      vue(),
      tailwindcss(),
      {
        name: 'sandbox-fixtures-routing-and-dist',
        configureServer(server) {
          server.middlewares.use((req, res, next) => {
            if (!req.url) return next();
            if (req.url === '/fixtures.json' || req.url.startsWith('/fixtures.json?')) {
              res.setHeader('Content-Type', 'application/json');
              res.end(JSON.stringify({ fixtures: ALL_FIXTURES }, null, 2));
              return;
            }
            const match = req.url.match(/^\/f\/([^/?#]+)(\/[^?#]*)?(\?.*)?$/);
            if (match) {
              const [, id, rawSubpath = '', query = ''] = match;
              const htmlFile = path.resolve(__dirname, 'f', id, 'index.html');
              if (fs.existsSync(htmlFile)) {
                const hasExtension = /\.[a-zA-Z0-9]+$/.test(rawSubpath);
                if (!hasExtension) {
                  if (req.method === 'POST') {
                    req.method = 'GET';
                  }
                  req.url = `/f/${id}/index.html${query}`;
                }
              }
            }
            next();
          });
        },
        closeBundle(error?: Error): void {
          if (error) return;
          const distDir = path.resolve(__dirname, 'dist');
          if (!fs.existsSync(distDir)) return;

          // Copy unbundled src/assets if present
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, { recursive: true, force: true });
          }

          // Copy each fixture.json beside its built index.html and ensure kit script tags come first
          const builtFixtures: string[] = [];
          for (const id of ALL_FIXTURES) {
            const srcFixtureJson = path.resolve(__dirname, 'f', id, 'fixture.json');
            const distFixtureDir = path.resolve(distDir, 'f', id);
            const distHtml = path.resolve(distFixtureDir, 'index.html');
            if (fs.existsSync(distFixtureDir) && fs.existsSync(srcFixtureJson)) {
              fs.copyFileSync(srcFixtureJson, path.resolve(distFixtureDir, 'fixture.json'));
              builtFixtures.push(id);
            }
            if (fs.existsSync(distHtml)) {
              let html = fs.readFileSync(distHtml, 'utf8');
              const kitPair = `<script src="/sandbox-config.js"></script>\n    <script src="/sandbox-kit.js" data-fixture="${id}"></script>`;
              const configRe = /<script\s+src="\/sandbox-config\.js"\s*><\/script>\s*/g;
              const kitRe = new RegExp(
                `<script\\s+src="\\/sandbox-kit\\.js"\\s+data-fixture="${id}"\\s*><\\/script>\\s*`,
                'g'
              );
              if (configRe.test(html) && kitRe.test(html)) {
                html = html.replace(configRe, '').replace(kitRe, '');
                html = html.replace(/<head([^>]*)>/i, `<head$1>\n    ${kitPair}`);
                fs.writeFileSync(distHtml, html, 'utf8');
              }
            }
          }

          fs.writeFileSync(
            path.resolve(distDir, 'fixtures.json'),
            JSON.stringify({ fixtures: builtFixtures }, null, 2) + '\n',
            'utf8'
          );
        },
      },
    ],
    build: {
      rollupOptions: {
        input: rollupInput,
      },
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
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
