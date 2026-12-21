// Názov projektu sa dá zmeniť v nastaveniach a uloží sa; súbor pretiahnutý do okna sa načíta ako vybraný.
const {JSDOM}=require('jsdom'); const fs=require('fs'); const path=require('path');
const ui=process.argv[2];
(async()=>{
const preset={id:'p',name:'New project',pairs:[{audio:'sk',subs:'sk'}],max_chars:42,max_lines:2,song_mark:true,song_prefix:'',song_max_chars:42,song_max_lines:1,min_dur:1,max_dur:7,cps:17,model:'m',effort:'medium',chunk_seconds:600,characters:'',context:'',history:[]};
const saved=[];
const resp={get_state:()=>({version:'0',ui_lang:'sk',ui_langs:['en','sk','cs'],langs:['sk','cs'],song_prefixes:{sk:'PESNIČKA: '},key:'',env_key:false,presets:[{id:'p',name:'New project'}],preset,currency:{currency:'USD',rate:1.08},models:[{id:'m',label:'M',estimate45:{low:1,high:2}}],desktop:true,platform:'win32'}),
  save_preset:d=>{saved.push(d.name); return {ok:true,presets:[{id:'p',name:d.name}],preset:d};}};
const html=fs.readFileSync(path.join(ui,'index.html'),'utf8').replace(/<script src="(\w+\.js)"><\/script>/g,(m,f)=>`<script>${fs.readFileSync(path.join(ui,f),'utf8')}</script>`);
const dom=new JSDOM(html,{url:'file:///C:/app/ui/index.html',runScripts:'dangerously',pretendToBeVisual:true,
  beforeParse(w){ w.pywebview={api:new Proxy({}, {get:(_,n)=>async(...a)=>resp[n]?resp[n](...a):{}})}; }});
const w=dom.window, d=w.document;
await new Promise(r=>setTimeout(r,300));
const errs=[];
const name=d.querySelector('#preset-name');
if(name.value!=='New project') errs.push('pole názvu: '+name.value);
name.value='Moja relácia'; name.dispatchEvent(new w.Event('input'));
await new Promise(r=>setTimeout(r,900));
if(!saved.includes('Moja relácia')) errs.push('názov sa neuložil: '+JSON.stringify(saved));
if(d.querySelector('#preset-select').selectedOptions[0].textContent!=='Moja relácia') errs.push('zoznam projektov sa neaktualizoval');
w.onFileDropped({path:'C:/v/relacia.mp4',name:'relacia.mp4',size:1,error:'',out:'C:/v/relacia.srt',duration:60});
await new Promise(r=>setTimeout(r,100));
if(!d.querySelector('#file-name').textContent.includes('relacia.mp4')) errs.push('pretiahnutý súbor sa nenačítal');
if(d.querySelector('#out-path').value!=='C:/v/relacia.srt') errs.push('výstup SRT: '+d.querySelector('#out-path').value);
console.log(errs.length?errs.join('\n'):'ok');
process.exit(errs.length?1:0);
})();
