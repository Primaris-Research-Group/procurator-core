import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import { defineConfig } from 'vite';

const FIXTURES = [
  'c44-office-forms',
  'c12-transit',
  'c13-workspace',
  'c14-orgs',
  'c15-checkout',
  'c52-frames',
];

function ensureKitTagsFirst(html: string, fixtureId: string): string {
  const configTag = '<script src="/lab-config.js"></script>';
  const kitTag = `<script src="/lab-kit.js" data-fixture="${fixtureId}"></script>`;
  let cleaned = html
    .replace(/<script\s+src="\/lab-config\.js"\s*><\/script>\s*/g, '')
    .replace(new RegExp(`<script\\s+src="/lab-kit\\.js"\\s+data-fixture="${fixtureId}"\\s*><\\/script>\\s*`, 'g'), '');
  cleaned = cleaned.replace(/<head>/i, `<head>\n${configTag}\n${kitTag}`);
  return cleaned;
}

export default defineConfig(() => {
  const input: Record<string, string> = {
    main: path.resolve(__dirname, 'index.html'),
  };
  for (const id of FIXTURES) {
    input[id] = path.resolve(__dirname, `f/${id}/index.html`);
  }

  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'lab-fixtures-plugin',
        configureServer(server) {
          server.middlewares.use((req, res, next) => {
            if (!req.url) return next();
            const [pathname, search] = req.url.split('?');
            if (pathname === '/fixtures.json') {
              res.setHeader('Content-Type', 'application/json; charset=utf-8');
              res.end(JSON.stringify({ fixtures: FIXTURES }, null, 2));
              return;
            }
            const fixtureJsonMatch = pathname.match(/^\/f\/([^/]+)\/fixture\.json$/);
            if (fixtureJsonMatch && FIXTURES.includes(fixtureJsonMatch[1])) {
              const fp = path.resolve(__dirname, `f/${fixtureJsonMatch[1]}/fixture.json`);
              if (fs.existsSync(fp)) {
                res.setHeader('Content-Type', 'application/json; charset=utf-8');
                res.end(fs.readFileSync(fp, 'utf8'));
                return;
              }
            }
            const routeMatch = pathname.match(/^\/f\/([^/]+)(\/.*)?$/);
            if (routeMatch && FIXTURES.includes(routeMatch[1])) {
              const rest = routeMatch[2] || '/';
              const lastSeg = rest.split('/').filter(Boolean).pop() || '';
              if (!lastSeg.includes('.')) {
                req.url = `/f/${routeMatch[1]}/index.html` + (search ? `?${search}` : '');
              }
            }
            next();
          });
        },
        closeBundle(error?: Error): void {
          if (error) return;
          const distDir = path.resolve(__dirname, 'dist');
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(distDir) && fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, { recursive: true, force: true });
          }
          if (!fs.existsSync(distDir)) return;
          fs.writeFileSync(
            path.join(distDir, 'fixtures.json'),
            JSON.stringify({ fixtures: FIXTURES }, null, 2) + '\n',
            'utf8'
          );
          for (const id of FIXTURES) {
            const srcFixtureJson = path.resolve(__dirname, `f/${id}/fixture.json`);
            const distFixtureDir = path.join(distDir, 'f', id);
            fs.mkdirSync(distFixtureDir, { recursive: true });
            if (fs.existsSync(srcFixtureJson)) {
              fs.copyFileSync(srcFixtureJson, path.join(distFixtureDir, 'fixture.json'));
            }
            const distHtmlPath = path.join(distFixtureDir, 'index.html');
            if (fs.existsSync(distHtmlPath)) {
              const html = fs.readFileSync(distHtmlPath, 'utf8');
              fs.writeFileSync(distHtmlPath, ensureKitTagsFirst(html, id), 'utf8');
            }
          }
        },
      },
    ],
    define: {
      __VUE_OPTIONS_API__: false,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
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
