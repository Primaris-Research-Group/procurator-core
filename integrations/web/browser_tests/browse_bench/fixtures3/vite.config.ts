import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import vue from '@vitejs/plugin-vue';
import fs from 'fs';
import path from 'path';
import type {IncomingMessage, ServerResponse} from 'http';
import {defineConfig, type Plugin} from 'vite';

const FIXTURE_IDS = [
  'c04-civic-forms',
  'c22-attachments',
  'c24-upload-recovery',
  'c45-case-filing',
  'c26-handbook',
  'c23-drop-tray',
];

function createFixtureMiddleware() {
  return (req: IncomingMessage, _res: ServerResponse, next: () => void) => {
    if (!req.url) {
      next();
      return;
    }
    const qIndex = req.url.indexOf('?');
    const pathname = qIndex >= 0 ? req.url.slice(0, qIndex) : req.url;
    const search = qIndex >= 0 ? req.url.slice(qIndex) : '';

    if (pathname === '/fixtures.json') {
      next();
      return;
    }

    const match = pathname.match(/^\/f\/([^/]+)(\/.*)?$/);
    if (match) {
      const pageId = match[1];
      const lastSeg = pathname.split('/').pop() || '';
      const hasExtension = /\.[a-zA-Z0-9]+$/.test(lastSeg);
      if (FIXTURE_IDS.includes(pageId) && !hasExtension) {
        req.url = `/f/${pageId}/index.html${search}`;
      }
    }
    next();
  };
}

function labFixturesPlugin(): Plugin {
  return {
    name: 'lab-fixtures-plugin',
    configureServer(server) {
      server.middlewares.use(createFixtureMiddleware());
    },
    configurePreviewServer(server) {
      server.middlewares.use(createFixtureMiddleware());
    },
    closeBundle(error?: Error) {
      if (error) return;
      const distDir = path.resolve(__dirname, 'dist');
      if (!fs.existsSync(distDir)) return;

      for (const id of FIXTURE_IDS) {
        const srcFixtureJson = path.resolve(__dirname, 'f', id, 'fixture.json');
        const distFixtureDir = path.resolve(distDir, 'f', id);
        fs.mkdirSync(distFixtureDir, {recursive: true});
        if (fs.existsSync(srcFixtureJson)) {
          fs.copyFileSync(srcFixtureJson, path.resolve(distFixtureDir, 'fixture.json'));
        }

        const distHtmlPath = path.resolve(distFixtureDir, 'index.html');
        if (fs.existsSync(distHtmlPath)) {
          let html = fs.readFileSync(distHtmlPath, 'utf8');
          const tag1 = '<script src="/lab-config.js"></script>';
          const tag2 = `<script src="/lab-kit.js" data-fixture="${id}"></script>`;
          html = html
            .replace(/<script\s+src="\/lab-config\.js"\s*><\/script>\s*/g, '')
            .replace(new RegExp(`<script\\s+src="/lab-kit\\.js"\\s+data-fixture="${id}"\\s*><\\/script>\\s*`, 'g'), '');
          html = html.replace('<head>', `<head>\n${tag1}\n${tag2}`);
          fs.writeFileSync(distHtmlPath, html, 'utf8');
        }
      }

      const aistudioDocsDir = path.resolve(distDir, 'assets', 'aistudio');
      if (fs.existsSync(aistudioDocsDir)) {
        fs.rmSync(aistudioDocsDir, {recursive: true, force: true});
      }

      const manifest = JSON.stringify({fixtures: FIXTURE_IDS}, null, 2) + '\n';
      fs.writeFileSync(path.resolve(distDir, 'fixtures.json'), manifest, 'utf8');
    },
  };
}

export default defineConfig(() => {
  const inputs: Record<string, string> = {
    main: path.resolve(__dirname, 'index.html'),
  };
  for (const id of FIXTURE_IDS) {
    inputs[id] = path.resolve(__dirname, 'f', id, 'index.html');
  }

  return {
    plugins: [
      react(),
      vue(),
      tailwindcss(),
      labFixturesPlugin(),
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
      modulePreload: {
        polyfill: false,
      },
      rollupOptions: {
        input: inputs,
      },
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
        jquery: path.resolve(__dirname, 'node_modules/jquery/dist/jquery.slim.js'),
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
