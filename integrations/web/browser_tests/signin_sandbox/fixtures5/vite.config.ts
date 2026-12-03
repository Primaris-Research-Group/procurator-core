import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig, Plugin} from 'vite';

const FIXTURES = [
  'approve-number-match',
  'approve-tap',
  'passkey-first-fallback',
  'passkey-autofill-only',
  'code-always-follows',
  'second-identifier',
] as const;

function sandboxFixturesPlugin(): Plugin {
  return {
    name: 'sandbox-fixtures-plugin',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (!req.url) return next();
        const [pathname, search = ''] = req.url.split('?');
        const query = search ? `?${search}` : '';

        if (pathname === '/fixtures.json') {
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({fixtures: FIXTURES}, null, 2));
          return;
        }

        const fixtureJsonMatch = pathname.match(/^\/f\/([^/]+)\/fixture\.json$/);
        if (fixtureJsonMatch && (FIXTURES as readonly string[]).includes(fixtureJsonMatch[1])) {
          const jsonPath = path.resolve(__dirname, 'f', fixtureJsonMatch[1], 'fixture.json');
          if (fs.existsSync(jsonPath)) {
            res.setHeader('Content-Type', 'application/json; charset=utf-8');
            res.end(fs.readFileSync(jsonPath, 'utf-8'));
            return;
          }
        }

        const bareMatch = pathname.match(/^\/f\/([^/]+)$/);
        if (bareMatch && (FIXTURES as readonly string[]).includes(bareMatch[1])) {
          res.statusCode = 302;
          res.setHeader('Location', `/f/${bareMatch[1]}/${query}`);
          res.end();
          return;
        }

        const routeMatch = pathname.match(/^\/f\/([^/]+)\/(.*)$/);
        if (routeMatch && (FIXTURES as readonly string[]).includes(routeMatch[1])) {
          const rest = routeMatch[2];
          if (!rest.includes('.')) {
            req.method = 'GET';
            req.url = `/f/${routeMatch[1]}/index.html${query}`;
          }
        }

        next();
      });
    },
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        const match = ctx.filename.replace(/\\/g, '/').match(/\/f\/([^/]+)\/index\.html$/);
        if (!match) return html;
        const id = match[1];
        const configTag = '<script src="/sandbox-config.js"></script>';
        const kitTag = `<script src="/sandbox-kit.js" data-fixture="${id}"></script>`;
        let cleaned = html
          .replace(/<script\s+src="\/sandbox-config\.js"\s*><\/script>\s*/g, '')
          .replace(new RegExp(`<script\\s+src="/sandbox-kit\\.js"\\s+data-fixture="${id}"\\s*><\\/script>\\s*`, 'g'), '');
        cleaned = cleaned.replace('<head>', `<head>\n${configTag}\n${kitTag}`);
        return cleaned;
      },
    },
    closeBundle() {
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
        'utf-8'
      );

      const attachedCopy = path.resolve(distDir, 'assets', 'aistudio');
      if (fs.existsSync(attachedCopy)) {
        fs.rmSync(attachedCopy, {recursive: true, force: true});
      }
    },
  };
}

export default defineConfig(() => {
  const input: Record<string, string> = {
    main: path.resolve(__dirname, 'index.html'),
  };
  for (const id of FIXTURES) {
    input[`f/${id}/index`] = path.resolve(__dirname, 'f', id, 'index.html');
  }

  return {
    define: {
      __VUE_OPTIONS_API__: true,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    plugins: [
      react(),
      tailwindcss(),
      sandboxFixturesPlugin(),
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
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
