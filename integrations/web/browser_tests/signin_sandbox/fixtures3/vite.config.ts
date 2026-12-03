import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig, type Plugin} from 'vite';

function sandboxFixturesPlugins(): Plugin[] {
  const savedFixtures = new Map<string, string>();
  const kitPattern =
    /\s*<script src="\/sandbox-config\.js"><\/script>\s*<script src="\/sandbox-kit\.js" data-fixture="([^"]+)"><\/script>/;

  return [
    {
      name: 'sandbox-fixtures-pre',
      configureServer(server) {
        server.middlewares.use((req, res, next) => {
          if (!req.url) return next();
          const qIndex = req.url.indexOf('?');
          const pathname = qIndex >= 0 ? req.url.slice(0, qIndex) : req.url;
          const search = qIndex >= 0 ? req.url.slice(qIndex) : '';

          if (pathname.startsWith('/assets/')) {
            const distAsset = path.resolve(__dirname, 'dist', pathname.slice(1));
            if (fs.existsSync(distAsset) && fs.statSync(distAsset).isFile()) {
              const ext = path.extname(distAsset);
              const mime =
                ext === '.js'
                  ? 'application/javascript; charset=utf-8'
                  : ext === '.css'
                    ? 'text/css; charset=utf-8'
                    : 'application/octet-stream';
              res.setHeader('Content-Type', mime);
              res.end(fs.readFileSync(distAsset));
              return;
            }
          }

          const match = pathname.match(/^\/f\/([a-z0-9-]+)(\/.*)?$/);
          if (match) {
            const pageId = match[1];
            const rest = match[2] || '/';
            const lastSegment = rest.split('/').pop() || '';
            if (!lastSegment.includes('.')) {
              const distHtml = path.resolve(
                __dirname,
                'dist/f',
                pageId,
                'index.html',
              );
              if (fs.existsSync(distHtml)) {
                res.setHeader('Content-Type', 'text/html; charset=utf-8');
                res.end(fs.readFileSync(distHtml));
                return;
              }
              if (req.method === 'POST') {
                req.method = 'GET';
              }
              req.url = `/f/${pageId}/index.html${search}`;
            }
          }
          next();
        });
      },
      transformIndexHtml: {
        order: 'pre',
        handler(html, ctx) {
          const m = html.match(kitPattern);
          if (m) {
            savedFixtures.set(ctx.filename, m[1]);
            return html.replace(kitPattern, '');
          }
          return html;
        },
      },
    },
    {
      name: 'sandbox-fixtures-post',
      transformIndexHtml: {
        order: 'post',
        handler(html, ctx) {
          const fixtureId = savedFixtures.get(ctx.filename);
          if (!fixtureId) return html;
          const tags = `\n    <script src="/sandbox-config.js"></script>\n    <script src="/sandbox-kit.js" data-fixture="${fixtureId}"></script>`;
          return html.replace(/<head>/i, `<head>${tags}`);
        },
      },
    },
  ];
}

export default defineConfig(() => {
  return {
    plugins: [
      ...sandboxFixturesPlugins(),
      react(),
      tailwindcss(),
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
        input: {
          main: path.resolve(__dirname, 'index.html'),
          'universal-login': path.resolve(
            __dirname,
            'f/universal-login/index.html',
          ),
          'spa-crm-slow': path.resolve(__dirname, 'f/spa-crm-slow/index.html'),
        },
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
