import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig} from 'vite';

const FIXTURES = [
  'c53-rentals',
  'c54-reviews',
  'c55-comments',
  'c56-configurator',
];

export default defineConfig(() => {
  return {
    define: {
      __VUE_OPTIONS_API__: true,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    plugins: [
      {
        name: 'lab-fixture-subpath-routing',
        configureServer(server) {
          server.middlewares.use((req, _res, next) => {
            if (req.url) {
              const qIdx = req.url.indexOf('?');
              const pathname = qIdx >= 0 ? req.url.slice(0, qIdx) : req.url;
              const search = qIdx >= 0 ? req.url.slice(qIdx) : '';
              const match = pathname.match(/^\/f\/([^/]+)(?:\/[^.]*)?$/);
              if (match) {
                const pageId = match[1];
                const htmlFile = path.resolve(__dirname, `f/${pageId}/index.html`);
                if (fs.existsSync(htmlFile)) {
                  req.url = `/f/${pageId}/index.html${search}`;
                }
              }
            }
            next();
          });
        },
      },
      react(),
      tailwindcss(),
      {
        name: 'copy-unbundled-src-assets-and-fixtures',
        apply: 'build',
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const distDir = path.resolve(__dirname, 'dist');
          if (!fs.existsSync(distDir)) {
            return;
          }
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, {recursive: true, force: true});
          }
          // Remove copied prompt/spec attachments from dist/assets/aistudio
          const attachedDir = path.resolve(distDir, 'assets/aistudio');
          if (fs.existsSync(attachedDir)) {
            fs.rmSync(attachedDir, {recursive: true, force: true});
          }
          // Copy fixture.json beside each built index.html and write dist/fixtures.json
          for (const id of FIXTURES) {
            const srcFixture = path.resolve(__dirname, `f/${id}/fixture.json`);
            const dstFixtureDir = path.resolve(distDir, `f/${id}`);
            if (fs.existsSync(srcFixture)) {
              fs.mkdirSync(dstFixtureDir, {recursive: true});
              fs.cpSync(srcFixture, path.resolve(dstFixtureDir, 'fixture.json'), {force: true});
            }
          }
          fs.writeFileSync(
            path.resolve(distDir, 'fixtures.json'),
            JSON.stringify({fixtures: FIXTURES}, null, 2) + '\n',
            'utf8',
          );
        },
      },
    ],
    build: {
      rollupOptions: {
        input: {
          main: path.resolve(__dirname, 'index.html'),
          'c53-rentals': path.resolve(__dirname, 'f/c53-rentals/index.html'),
          'c54-reviews': path.resolve(__dirname, 'f/c54-reviews/index.html'),
          'c55-comments': path.resolve(__dirname, 'f/c55-comments/index.html'),
          'c56-configurator': path.resolve(__dirname, 'f/c56-configurator/index.html'),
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
