// Simuluje okno pywebview (most do Pythonu príde až po „pywebviewready“) alebo záložný režim v prehliadači
// (argument „http“: stránka z 127.0.0.1, volania cez fetch /api/*, pywebviewready nepríde). Overí, že sa texty vyplnia.
const {JSDOM}=require('jsdom'); const fs=require('fs'); const path=require('path');
const ui=process.argv[2]; const HTTP=process.argv[3]==='http';
// „early“: ako na Windowse, window.pywebview.api existuje už pri načítaní, ale ešte bez metód
const EARLY=process.argv[3]==='early';
(async()=>{
const preset={id:'p',name:'Projekt',pairs:[{audio:'sk',subs:'sk'}],max_chars:34,max_lines:2,song_mark:true,song_prefix:'',song_max_chars:34,song_max_lines:1,min_dur:1,max_dur:7,cps:17,model:'gemini-4-carbon',effort:'medium',chunk_seconds:600,characters:'',context:'',history:[]};
const resp={get_state:{version:'0.1.3',ui_lang:'',ui_langs:['en','sk','cs'],langs:['sk','cs'],song_prefixes:{en:'SONG: ',sk:'PESNIČKA: ',cs:'PÍSEŇ: '},key:'',env_key:false,presets:[{id:'p',name:'Projekt'}],preset,currency:{currency:'USD',rate:1.08},models:[{id:'gemini-4-carbon',label:'Gemini 4 Carbon',estimate45:{low:1,high:2}}],desktop:true,platform:'win32'}};
const html=fs.readFileSync(path.join(ui,'index.html'),'utf8').replace(/<script src="(\w+\.js)"><\/script>/g,(m,f)=>`<script>${fs.readFileSync(path.join(ui,f),'utf8')}</script>`);
const dom=new JSDOM(html,{url:HTTP?'http://127.0.0.1:8765/index.html':'file:///C:/app/ui/index.html',runScripts:'dangerously',pretendToBeVisual:true,
  beforeParse(w){ if(EARLY) w.pywebview={api:{}}; if(HTTP) w.fetch=async(u)=>({json:async()=>resp[String(u).split('/').pop()]??{}}); }});
const w=dom.window;
await new Promise(r=>setTimeout(r,300));
const before=w.document.querySelector('[data-view=settings]').textContent;
if(!HTTP){ const full=new Proxy({}, {get:(_,n)=>async()=>resp[n]??{}});
if(EARLY) w.pywebview.api=full; else w.pywebview={api:full};
w.dispatchEvent(new w.Event('pywebviewready')); }
await new Promise(r=>setTimeout(r,300));
const d=w.document;
const out={before, after:d.querySelector('[data-view=settings]').textContent, version:d.querySelector('#app-version').textContent, preset:d.querySelector('#preset-select').options.length, start:d.querySelector('#start').textContent};
console.log(JSON.stringify(out));
process.exit(out.after && out.version==='v0.1.3' && out.preset===1 && out.start ? 0 : 1);
})();
