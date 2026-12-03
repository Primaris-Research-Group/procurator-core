import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import type {IncomingMessage, ServerResponse} from 'http';
import path from 'path';
import {defineConfig} from 'vite';

const CATALOG_ORDER = [
  'sfx-community',
  'sfx-store-entry',
  'classic-login-verify',
  'oauth-consent',
  'two-step-stay',
  'react-identifier-first',
];

function collectFixtureHtmlInputs(rootDir: string): Record<string, string> {
  const inputs: Record<string, string> = {
    main: path.resolve(rootDir, 'index.html'),
  };
  const fixturesRoot = path.resolve(rootDir, 'f');
  if (!fs.existsSync(fixturesRoot)) {
    return inputs;
  }

  function walk(currentDir: string) {
    for (const entry of fs.readdirSync(currentDir, {withFileTypes: true})) {
      const fullPath = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
      } else if (entry.isFile() && entry.name.endsWith('.html')) {
        const rel = path.relative(rootDir, fullPath).replace(/\\/g, '/').replace(/\.html$/, '');
        inputs[rel] = fullPath;
      }
    }
  }

  walk(fixturesRoot);
  return inputs;
}

function getImplementedFixtureIds(rootDir: string): string[] {
  const fixturesRoot = path.resolve(rootDir, 'f');
  if (!fs.existsSync(fixturesRoot)) {
    return [];
  }
  const existing = new Set(
    fs
      .readdirSync(fixturesRoot, {withFileTypes: true})
      .filter((d) => d.isDirectory() && fs.existsSync(path.join(fixturesRoot, d.name, 'index.html')))
      .map((d) => d.name)
  );
  const ordered = CATALOG_ORDER.filter((id) => existing.has(id));
  for (const id of existing) {
    if (!ordered.includes(id)) {
      ordered.push(id);
    }
  }
  return ordered;
}

export default defineConfig(() => {
  return {
    base: '/',
    define: {
      __VUE_OPTIONS_API__: true,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    build: {
      rollupOptions: {
        input: collectFixtureHtmlInputs(__dirname),
      },
    },
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'sandbox-kit2-routing-and-manifest',
        configureServer(server) {
          server.middlewares.use((req: IncomingMessage, _res: ServerResponse, next: () => void) => {
            const rawUrl = req.url || '/';
            const qIndex = rawUrl.indexOf('?');
            const pathname = qIndex >= 0 ? rawUrl.slice(0, qIndex) : rawUrl;
            const search = qIndex >= 0 ? rawUrl.slice(qIndex) : '';

            // Extensionless paths inside /f/<id>/* get /f/<id>/index.html
            if (pathname.startsWith('/f/')) {
              const segments = pathname.split('/').filter(Boolean);
              if (segments.length >= 2) {
                const fixtureId = segments[1];
                const fixtureIndex = path.resolve(__dirname, 'f', fixtureId, 'index.html');
                const lastSegment = segments[segments.length - 1];
                const hasExtension = path.posix.extname(lastSegment) !== '';
                if (!hasExtension && fs.existsSync(fixtureIndex)) {
                  req.url = `/f/${fixtureId}/index.html${search}`;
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

          const fixtures = getImplementedFixtureIds(__dirname);
          for (const id of fixtures) {
            const srcFixtureJson = path.resolve(__dirname, 'f', id, 'fixture.json');
            const dstFixtureDir = path.join(distDir, 'f', id);
            if (fs.existsSync(srcFixtureJson) && fs.existsSync(dstFixtureDir)) {
              fs.copyFileSync(srcFixtureJson, path.join(dstFixtureDir, 'fixture.json'));
            }
          }

          fs.writeFileSync(
            path.join(distDir, 'fixtures.json'),
            JSON.stringify({fixtures}, null, 2) + '\n',
            'utf8'
          );

          const attachmentCache = path.join(distDir, 'assets', 'aistudio');
          if (fs.existsSync(attachmentCache)) {
            fs.rmSync(attachmentCache, {recursive: true, force: true});
          }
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
        vue: 'vue/dist/vue.esm-bundler.js',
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
