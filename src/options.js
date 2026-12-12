// Per-user display, monitoring and Windows integration controls.
const presets=[[20,101,80],[26,105,204],[82,78,191],[145,69,175],[201,64,107],[199,86,22],[160,114,12],[66,85,110]];
const channels=['red','green','blue'];
let desktopBusy=false;
function pane(name){
 for(const el of document.querySelectorAll('.prefPane'))el.hidden=el.id!==name+'Pane';
 for(const btn of document.querySelectorAll('[data-pane]'))btn.setAttribute('aria-pressed',String(btn.dataset.pane===name));
 put('savedMsg','');
 if(name==='windows')desktopAction();
 if(name==='look')paint(prefs.rgb||presets[0]);
}
for(const btn of document.querySelectorAll('[data-pane]'))btn.onclick=()=>pane(btn.dataset.pane);
function hexColor(rgb){return '#'+rgb.map(n=>n.toString(16).padStart(2,'0')).join('').toUpperCase()}
function contrast(rgb){
 const v=rgb.map(x=>x/255).map(x=>x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));
 return .2126*v[0]+.7152*v[1]+.0722*v[2]>.179?'#070707':'#fff'
}
function paint(rgb,fields=true){
 const color=hexColor(rgb);
 const root=document.documentElement.style;
 // Normalize brightness for related surfaces so deep and pastel RGB picks
 // both give the header, dashboard, cards and artwork a visible common hue.
 const high=Math.max(...rgb), low=Math.min(...rgb), range=high-low;
 const tint=rgb.map(v=>Math.round(128+(v-(low+high)/2)*Math.min(2.2,184/(range||1))));
 root.setProperty('--tint',hexColor(tint));
 root.setProperty('--accent',color);root.setProperty('--onAccent',contrast(rgb));
 $('picker').value=color;put('hex',color);
 if(fields)channels.forEach((id,i)=>$(id).value=rgb[i]);
 for(const btn of $('swatches').children)btn.setAttribute('aria-pressed',String(btn.title===color))
}
function readRGB(){
 const inputs=channels.map($);
 const rgb=inputs.map(x=>x.valueAsNumber);
 if(!rgb.every(v=>Number.isInteger(v)&&v>=0&&v<=255)){put('savedMsg','Use whole numbers from 0 to 255.');return null}
 put('savedMsg','');return rgb
}
for(const c of presets){
 const b=elem('button','');b.title=hexColor(c);b.style.backgroundColor=b.title;
 b.setAttribute('aria-label',b.title);b.onclick=()=>{paint(c);saveOption({rgb:c})};$('swatches').append(b)
}
for(const id of channels)$(id).oninput=()=>{const rgb=readRGB();if(rgb)paint(rgb,false)};
$('picker').oninput=()=>paint($('picker').value.slice(1).match(/../g).map(s=>parseInt(s,16)));
$('applyRGB').onclick=()=>{const rgb=readRGB();if(rgb)saveOption({rgb})};
$('resetRGB').onclick=()=>saveOption({rgb:presets[0]});
$('applyInterval').onclick=()=>{
 const interval=$('interval').valueAsNumber;
 if(!Number.isInteger(interval)||interval<10||interval>3600)return put('savedMsg','Choose 10 to 3600 seconds.');
 saveOption({interval})
};
for(const id of ['direct','silent'])$(id).onchange=()=>saveOption({[id]:$(id).checked});
function optionsView(p){
 paint(p.rgb||presets[0]);$('interval').value=p.interval||30;
 $('silent').checked=p.silent;$('direct').checked=p.direct;
 put('activeRoute',p.direct_active?'Active now · Direct':'Active now · System proxy');
 put('pollDelay',tr('Check interval (seconds)')+' · '+(p.interval||30));
 $('pollDelay').title=tr('Settings')
}
let optionQueue=Promise.resolve();
function saveOption(extra){
 const [theme,language]=[$('theme').value,$('language').value];
 optionQueue=optionQueue.then(async()=>{
  const p=await api.preferences(theme,language,extra);
  applyPrefs(p.error?prefs:p);put('savedMsg',p.error||'Saved')
 }).catch(()=>{applyPrefs(prefs);put('savedMsg','Preferences could not be saved.')});
 return optionQueue
}
async function desktopAction(action='status',value=null){
 if(desktopBusy||!api)return;
 desktopBusy=true;
 const keys=['desktop','start_menu'];
 for(const id of [...keys,'autostart'])$(id).disabled=true;
 try{
  const r=await api.desktop(action,value);
  if(r.error)throw Error();
  $('autostart').checked=r.startup==='on';$('autostart').disabled=r.startup==='conflict';
  for(const key of keys){
   $(key).checked=!!r[key];$(key).disabled=!!r[key];
   put(key+'Label',r[key]?'Already exists':'Not created')
  }
  if(r.startup==='conflict')put('savedMsg','Startup belongs to another installation.');
  else if(action!=='status')put('savedMsg','Saved')
 }catch{put('savedMsg','Windows could not apply this change.');if(action!=='status')setTimeout(()=>desktopAction(),250)}
 finally{desktopBusy=false}
}
$('autostart').onchange=()=>desktopAction('autostart',$('autostart').checked);
for(const k of ['desktop','start_menu'])$(k).onchange=()=>desktopAction('shortcut',k);
$('pollDelay').onclick=()=>{show('settings');pane('services')};
pane('account');
