import path from 'node:path';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';
import { instrument } from './instrument.mjs';
const here=path.dirname(fileURLToPath(import.meta.url));
const src=path.resolve(here,'../src');
export default defineConfig({
  root:here, base:'./', envDir:here, publicDir:false,
  plugins:[{name:'studio-owned-mes',enforce:'pre',
    resolveId(source,importer){
      if (/(?:^|\/)apiClient(?:\.tsx?)?$/.test(source)) return path.join(here,'fixtures.ts');
      if(source==='studio-native-control') return path.join(here,'control.tsx');
    },
    transform(code,id){return id.startsWith(src+'/') ? instrument(code,id,src) : null;}
  },react(),tailwindcss()],
  resolve:{alias:{'@':src},dedupe:['react','react-dom']},
  css:{postcss:{plugins:[]}},
  build:{rollupOptions:{input:{index:path.join(here,'index.html'),baseline:path.join(here,'baseline.html')}},outDir:process.env.STUDIO_OUT_DIR,emptyOutDir:true,sourcemap:false,chunkSizeWarningLimit:5000}
});
