import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig} from 'vite';

const FIXTURES = ['r01-grocery', 'r02-statements', 'r03-claim', 'c21-widgets'] as const;

export default defineConfig(() => {
  return {
    define: {
      __VUE_OPTIONS_API__: false,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    build: {
      modulePreload: false,
      rollupOptions: {
        input: {
          main: path.resolve(__dirname, 'index.html'),
          'r01-grocery': path.resolve(__dirname, 'f/r01-grocery/index.html'),
          'r02-statements': path.resolve(__dirname, 'f/r02-statements/index.html'),
          'r03-claim': path.resolve(__dirname, 'f/r03-claim/index.html'),
          'c21-widgets': path.resolve(__dirname, 'f/c21-widgets/index.html'),
        },
      },
    },
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'lab-fixtures-routing-and-manifest',
        configureServer(server) {
          server.middlewares.use((req, _res, next) => {
            if (!req.url) {
              next();
              return;
            }
            const [pathname, query] = req.url.split('?');
            const match = pathname.match(/^\/f\/([^/]+)(\/.*)?$/);
            if (match) {
              const fixtureId = match[1];
              const sub = match[2] || '/';
              if (sub === '/fixture.json') {
                const fixtureFile = path.resolve(__dirname, 'f', fixtureId, 'fixture.json');
                if (fs.existsSync(fixtureFile)) {
                  req.url = `/f/${fixtureId}/fixture.json${query ? `?${query}` : ''}`;
                }
              } else if (!path.extname(sub)) {
                const htmlFile = path.resolve(__dirname, 'f', fixtureId, 'index.html');
                if (fs.existsSync(htmlFile)) {
                  req.url = `/f/${fixtureId}/index.html${query ? `?${query}` : ''}`;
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
          const distAttachedDocs = path.resolve(distDir, 'assets', 'aistudio');
          if (fs.existsSync(distAttachedDocs)) {
            fs.rmSync(distAttachedDocs, {recursive: true, force: true});
          }
          for (const id of FIXTURES) {
            const srcFixture = path.resolve(__dirname, 'f', id, 'fixture.json');
            const dstDir = path.resolve(distDir, 'f', id);
            if (fs.existsSync(srcFixture)) {
              fs.mkdirSync(dstDir, {recursive: true});
              fs.copyFileSync(srcFixture, path.resolve(dstDir, 'fixture.json'));
            }
          }
          fs.writeFileSync(
            path.resolve(distDir, 'fixtures.json'),
            JSON.stringify({fixtures: [...FIXTURES]}, null, 2) + '\n',
            'utf8',
          );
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
