// Run from WebsiteW1 after prepare.mjs. Separate entry, never imported from main.
import {build} from 'vite'
import {resolve} from 'node:path'
await build({configFile:false,base:'./',build:{outDir:'.overview-preview',rollupOptions:{input:resolve('review/index.html')}}})
