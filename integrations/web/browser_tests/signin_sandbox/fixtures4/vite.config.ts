import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import {defineConfig, Plugin} from 'vite';

const FIXTURES = [
  'code-only-email',
  'phone-first-sms',
  'magic-link-same-browser',
  'link-approves-then-retry',
  'method-menu',
  'qr-beside-form',
];

function sandboxFixturesPlugin(): Plugin {
  const kitMarkers = new Map<string, string>();

  return {
    name: 'sandbox-fixtures-plugin',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (!req.url) return next();
        const qIdx = req.url.indexOf('?');
        const pathname = qIdx >= 0 ? req.url.slice(0, qIdx) : req.url;
        const search = qIdx >= 0 ? req.url.slice(qIdx) : '';

        if (pathname === '/fixtures.json') {
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({fixtures: FIXTURES}, null, 2));
          return;
        }

        const fixtureJsonMatch = pathname.match(/^\/f\/([^/]+)\/fixture\.json$/);
        if (fixtureJsonMatch) {
          const id = fixtureJsonMatch[1];
          const filePath = path.resolve(__dirname, 'f', id, 'fixture.json');
          if (fs.existsSync(filePath)) {
            res.setHeader('Content-Type', 'application/json; charset=utf-8');
            res.end(fs.readFileSync(filePath, 'utf-8'));
            return;
          }
        }

        // Route any extensionless path inside /f/PAGE-ID/... to /f/PAGE-ID/index.html
        const pageMatch = pathname.match(/^\/f\/([^/]+)(\/.*)?$/);
        if (pageMatch) {
          const id = pageMatch[1];
          const rest = pageMatch[2] || '/';
          const lastSeg = rest.split('/').pop() || '';
          if (FIXTURES.includes(id) && !lastSeg.includes('.')) {
            if (req.method === 'POST') {
              req.method = 'GET';
            }
            req.url = `/f/${id}/index.html${search}`;
          }
        }

        next();
      });
    },
    transformIndexHtml: {
      order: 'pre',
      handler(html, ctx) {
        if (!ctx.bundle) return html;
        const match = html.match(
          /<script\s+src="\/sandbox-config\.js"><\/script>\s*<script\s+src="\/sandbox-kit\.js"\s+data-fixture="([^"]+)"><\/script>/,
        );
        if (match) {
          kitMarkers.set(ctx.filename, match[1]);
          return html.replace(match[0], '<!--__SANDBOX_KIT_PLACEHOLDER__-->');
        }
        return html;
      },
    },
    generateBundle(_options, bundle) {
      for (const item of Object.values(bundle)) {
        if (item.type === 'asset' && item.fileName.endsWith('.html') && typeof item.source === 'string') {
          const fixtureMatch = item.fileName.match(/^f\/([^/]+)\/index\.html$/);
          if (fixtureMatch && item.source.includes('<!--__SANDBOX_KIT_PLACEHOLDER__-->')) {
            const id = fixtureMatch[1];
            const tags = `<script src="/sandbox-config.js"></script>\n<script src="/sandbox-kit.js" data-fixture="${id}"></script>`;
            item.source = item.source.replace('<!--__SANDBOX_KIT_PLACEHOLDER__-->', tags);
          }
        }
      }
    },
    closeBundle(error?: Error): void {
      if (error) return;
      const distDir = path.resolve(__dirname, 'dist');
      if (!fs.existsSync(distDir)) return;

      for (const id of FIXTURES) {
        const srcFixture = path.resolve(__dirname, 'f', id, 'fixture.json');
        const destDir = path.resolve(distDir, 'f', id);
        if (fs.existsSync(srcFixture)) {
          fs.mkdirSync(destDir, {recursive: true});
          fs.copyFileSync(srcFixture, path.resolve(destDir, 'fixture.json'));
        }
      }

      fs.writeFileSync(
        path.resolve(distDir, 'fixtures.json'),
        JSON.stringify({fixtures: FIXTURES}, null, 2) + '\n',
        'utf-8',
      );
    },
  };
}

export default defineConfig(() => {
  const input: Record<string, string> = {
    main: path.resolve(__dirname, 'index.html'),
  };
  for (const id of FIXTURES) {
    input[id] = path.resolve(__dirname, 'f', id, 'index.html');
  }

  return {
    plugins: [
      sandboxFixturesPlugin(),
      react(),
      vue(),
      tailwindcss(),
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
    build: {
      rollupOptions: {
        input,
      },
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      hmr: process.env.DISABLE_HMR !== 'true',
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
