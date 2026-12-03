import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import type {IncomingMessage, ServerResponse} from 'http';
import {defineConfig, type Plugin} from 'vite';

export const BATCH_6_FIXTURES = [
  'check-box-gate',
  'check-image-grid',
  'check-slider',
  'check-game',
  'check-silent',
  'check-wait-page',
] as const;

function createSandboxRoutingMiddleware(rootDir: string) {
  return (req: IncomingMessage, res: ServerResponse, next: () => void) => {
    if (!req.url) {
      next();
      return;
    }
    const qIdx = req.url.indexOf('?');
    const pathname = qIdx >= 0 ? req.url.slice(0, qIdx) : req.url;
    const search = qIdx >= 0 ? req.url.slice(qIdx) : '';

    if (pathname === '/fixtures.json') {
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      res.end(JSON.stringify({fixtures: BATCH_6_FIXTURES}, null, 2));
      return;
    }

    const match = pathname.match(/^\/f\/([^/]+)(\/.*)?$/);
    if (match) {
      const fixtureId = match[1];
      const subPath = match[2] || '/';
      const fixtureDir = path.resolve(rootDir, 'f', fixtureId);
      if (fs.existsSync(fixtureDir)) {
        // Serve fixture.json directly in dev
        if (subPath === '/fixture.json') {
          const fj = path.resolve(fixtureDir, 'fixture.json');
          if (fs.existsSync(fj)) {
            res.setHeader('Content-Type', 'application/json; charset=utf-8');
            res.end(fs.readFileSync(fj, 'utf-8'));
            return;
          }
        }
        // Any path inside /f/PAGE-ID/ with no file extension serves that page's index.html (both GET and POST)
        const baseName = path.posix.basename(subPath);
        if (!baseName.includes('.')) {
          if (req.method === 'POST') {
            req.method = 'GET';
          }
          req.url = `/f/${fixtureId}/index.html${search}`;
        }
      }
    }
    next();
  };
}

function sandboxBuildAndRoutingPlugin(): Plugin[] {
  const kitTagPattern =
    /<script\s+src="\/sandbox-config\.js"><\/script>\s*<script\s+src="\/sandbox-kit\.js"\s+data-fixture="([^"]+)"><\/script>/;

  return [
    {
      name: 'sandbox-dev-routing',
      configureServer(server) {
        server.middlewares.use(createSandboxRoutingMiddleware(__dirname));
      },
      configurePreviewServer(server) {
        server.middlewares.use(createSandboxRoutingMiddleware(path.resolve(__dirname, 'dist')));
      },
    },
    {
      name: 'sandbox-preserve-kit-tags-pre',
      apply: 'build',
      enforce: 'pre',
      transformIndexHtml: {
        order: 'pre',
        handler(html) {
          const m = html.match(kitTagPattern);
          if (!m) return html;
          return html.replace(kitTagPattern, `<!--__SANDBOX_KIT_TAGS__:${m[1]}-->`);
        },
      },
    },
    {
      name: 'sandbox-preserve-kit-tags-post',
      apply: 'build',
      enforce: 'post',
      transformIndexHtml: {
        order: 'post',
        handler(html) {
          return html.replace(
            /<!--__SANDBOX_KIT_TAGS__:([^>]+)-->/,
            (_, fixtureId: string) =>
              `<script src="/sandbox-config.js"></script>\n<script src="/sandbox-kit.js" data-fixture="${fixtureId}"></script>`
          );
        },
      },
      closeBundle() {
        const distDir = path.resolve(__dirname, 'dist');
        if (!fs.existsSync(distDir)) return;
        for (const id of BATCH_6_FIXTURES) {
          const srcFixture = path.resolve(__dirname, 'f', id, 'fixture.json');
          const dstDir = path.resolve(distDir, 'f', id);
          if (fs.existsSync(srcFixture)) {
            fs.mkdirSync(dstDir, {recursive: true});
            fs.copyFileSync(srcFixture, path.resolve(dstDir, 'fixture.json'));
          }
        }
        fs.writeFileSync(
          path.resolve(distDir, 'fixtures.json'),
          JSON.stringify({fixtures: BATCH_6_FIXTURES}, null, 2) + '\n',
          'utf-8'
        );
      },
    },
  ];
}

export default defineConfig(() => {
  return {
    plugins: [
      ...sandboxBuildAndRoutingPlugin(),
      react(),
      vue(),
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
          'check-box-gate': path.resolve(__dirname, 'f/check-box-gate/index.html'),
          'check-box-gate-frame': path.resolve(__dirname, 'f/check-box-gate/frame.html'),
          'check-image-grid': path.resolve(__dirname, 'f/check-image-grid/index.html'),
          'check-image-grid-frame': path.resolve(__dirname, 'f/check-image-grid/grid-frame.html'),
          'check-slider': path.resolve(__dirname, 'f/check-slider/index.html'),
          'check-game': path.resolve(__dirname, 'f/check-game/index.html'),
          'check-game-frame': path.resolve(__dirname, 'f/check-game/game-frame.html'),
          'check-silent': path.resolve(__dirname, 'f/check-silent/index.html'),
          'check-wait-page': path.resolve(__dirname, 'f/check-wait-page/index.html'),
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
