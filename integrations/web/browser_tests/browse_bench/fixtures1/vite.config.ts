import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import {defineConfig, Plugin} from 'vite';

const FIXTURES = [
  'c01-catalog',
  'c02-hotels',
  'c03-fares',
  'c05-mall',
  'c06-restaurant',
  'c07-courses',
];

function labFixturesPlugin(): Plugin {
  return {
    name: 'lab-fixtures-routing-and-dist',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (!req.url) {
          next();
          return;
        }
        const qIdx = req.url.indexOf('?');
        const pathname = qIdx >= 0 ? req.url.slice(0, qIdx) : req.url;
        const search = qIdx >= 0 ? req.url.slice(qIdx) : '';

        if (pathname === '/fixtures.json') {
          _res.setHeader('Content-Type', 'application/json');
          _res.end(JSON.stringify({fixtures: FIXTURES}, null, 2));
          return;
        }

        const match = pathname.match(/^\/f\/([a-z0-9-]+)(\/.*)?$/);
        if (match && FIXTURES.includes(match[1])) {
          const fixtureId = match[1];
          const rest = match[2] || '';
          const lastSeg = rest.split('/').pop() || '';
          if (!lastSeg.includes('.')) {
            req.url = `/f/${fixtureId}/index.html${search}`;
          }
        }
        next();
      });
    },
    closeBundle() {
      const distDir = path.resolve(__dirname, 'dist');
      if (!fs.existsSync(distDir)) return;

      for (const id of FIXTURES) {
        const srcFixtureJson = path.resolve(__dirname, 'f', id, 'fixture.json');
        const destDir = path.resolve(distDir, 'f', id);
        fs.mkdirSync(destDir, {recursive: true});
        if (fs.existsSync(srcFixtureJson)) {
          fs.copyFileSync(srcFixtureJson, path.resolve(destDir, 'fixture.json'));
        }

        const builtHtmlPath = path.resolve(destDir, 'index.html');
        if (fs.existsSync(builtHtmlPath)) {
          let html = fs.readFileSync(builtHtmlPath, 'utf8');
          const configTag = '<script src="/lab-config.js"></script>';
          const kitTag = `<script src="/lab-kit.js" data-fixture="${id}"></script>`;
          const configIdx = html.indexOf(configTag);
          const firstScriptIdx = html.indexOf('<script');
          if (configIdx > firstScriptIdx && configIdx !== -1) {
            html = html.replace(configTag, '').replace(kitTag, '');
            html = html.replace('<head>', `<head>\n${configTag}\n${kitTag}`);
            fs.writeFileSync(builtHtmlPath, html, 'utf8');
          }
        }
      }

      fs.writeFileSync(
        path.resolve(distDir, 'fixtures.json'),
        JSON.stringify({fixtures: FIXTURES}, null, 2) + '\n',
        'utf8',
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
      labFixturesPlugin(),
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
