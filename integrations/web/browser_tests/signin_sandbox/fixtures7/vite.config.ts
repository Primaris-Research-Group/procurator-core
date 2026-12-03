import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import type {IncomingMessage, ServerResponse} from 'http';
import {defineConfig} from 'vite';

function createFixtureRewriteMiddleware(rootDir: string) {
  return (req: IncomingMessage, _res: ServerResponse, next: () => void) => {
    if (!req.url) {
      next();
      return;
    }
    const qIndex = req.url.indexOf('?');
    const pathname = qIndex >= 0 ? req.url.slice(0, qIndex) : req.url;
    const search = qIndex >= 0 ? req.url.slice(qIndex) : '';
    const match = /^\/f\/([^/?#]+)(\/[^?#]*)?$/.exec(pathname);
    if (match) {
      const fixtureId = match[1];
      const subPath = match[2] || '/';
      const lastSegment = subPath.split('/').pop() || '';
      // Any extensionless route inside /f/PAGE-ID/ serves /f/PAGE-ID/index.html
      if (!lastSegment.includes('.')) {
        const candidate = path.resolve(rootDir, 'f', fixtureId, 'index.html');
        if (fs.existsSync(candidate)) {
          req.url = `/f/${fixtureId}/index.html${search}`;
        }
      }
    }
    next();
  };
}

export default defineConfig(({command}) => {
  if (command === 'build') {
    process.env.NODE_ENV = 'production';
  }
  return {
    define: {
      __VUE_OPTIONS_API__: false,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    plugins: [
      react(),
      vue(),
      tailwindcss(),
      {
        name: 'sandbox-fixture-mpa',
        configureServer(server) {
          server.middlewares.use(createFixtureRewriteMiddleware(__dirname));
        },
        configurePreviewServer(server) {
          server.middlewares.use(
            createFixtureRewriteMiddleware(path.resolve(__dirname, 'dist')),
          );
        },
        transformIndexHtml: {
          order: 'post',
          handler(html) {
            const cfgRe = /<script\s+src="\/sandbox-config\.js"\s*><\/script>\s*/;
            const kitRe =
              /<script\s+src="\/sandbox-kit\.js"\s+data-fixture="[^"]+"\s*><\/script>\s*/;
            const cfgMatch = cfgRe.exec(html);
            const kitMatch = kitRe.exec(html);
            if (!cfgMatch || !kitMatch) {
              return html;
            }
            const cfgTag = cfgMatch[0].trim();
            const kitTag = kitMatch[0].trim();
            const stripped = html.replace(cfgRe, '').replace(kitRe, '');
            return stripped.replace(
              /<head([^>]*)>/i,
              `<head$1>\n    ${cfgTag}\n    ${kitTag}`,
            );
          },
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
    build: {
      rollupOptions: {
        input: {
          main: path.resolve(__dirname, 'index.html'),
          'portal-continue-hidden-password': path.resolve(
            __dirname,
            'f/portal-continue-hidden-password/index.html',
          ),
          'portal-loading-layer': path.resolve(
            __dirname,
            'f/portal-loading-layer/index.html',
          ),
          'portal-floating-label': path.resolve(
            __dirname,
            'f/portal-floating-label/index.html',
          ),
          'portal-redrawn-form': path.resolve(
            __dirname,
            'f/portal-redrawn-form/index.html',
          ),
          'portal-classic-one-page': path.resolve(
            __dirname,
            'f/portal-classic-one-page/index.html',
          ),
          'portal-timed-out-landing': path.resolve(
            __dirname,
            'f/portal-timed-out-landing/index.html',
          ),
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
