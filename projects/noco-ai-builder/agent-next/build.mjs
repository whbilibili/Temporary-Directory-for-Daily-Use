import { build } from 'esbuild';
import { copyFile } from 'node:fs/promises';

await build({
  entryPoints: ['lab/ui/main.jsx'],
  bundle: true,
  alias: { react: './node_modules/react', 'react-dom': './node_modules/react-dom' },
  minify: true,
  jsx: 'automatic',
  outdir: 'dist',
  define: { 'process.env.NODE_ENV': '"production"' },
});
await copyFile('lab/ui/index.html', 'dist/index.html');
