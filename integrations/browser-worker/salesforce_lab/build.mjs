// Builds the lab pages' scripts with Salesforce's own compiler: dist/lab-synthetic.js and dist/lab-native.js.
import { rollup } from 'rollup';
import lwc from '@lwc/rollup-plugin';
import replace from '@rollup/plugin-replace';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';
const here = path.dirname(fileURLToPath(import.meta.url));
fs.mkdirSync(path.join(here, 'dist'), { recursive: true });
for (const mode of ['synthetic', 'native']) {
    const warnings = [];
    const bundle = await rollup({
        input: path.join(here, 'src', mode + '.js'),
        plugins: [replace({ 'process.env.NODE_ENV': JSON.stringify('production'), 'import.meta.env.SSR': 'false', preventAssignment: true }),
            lwc({ rootDir: here, modules: [{ dir: 'src/modules' },
                ...(mode === 'synthetic' ? [{ name: '@salesforce/gate/bc.260.enableComboboxElementInternals', path: path.join(here, 'src', 'gateClosed.js') }] : []),
                { npm: 'lightning-base-components' }] })],
        onwarn: w => warnings.push(w.message),
    });
    await bundle.write({ file: path.join(here, 'dist', 'lab-' + mode + '.js'), format: 'iife', inlineDynamicImports: true });
    await bundle.close();
    console.log('built dist/lab-' + mode + '.js (' + Math.round(fs.statSync(path.join(here, 'dist', 'lab-' + mode + '.js')).size / 1024) + ' KB, ' + warnings.length + ' warnings)');
}
