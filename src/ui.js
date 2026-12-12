const $=id=>document.getElementById(id), put=(id,s)=>$(id).textContent=tr(s);
const names={home:'Dashboard',print:'Print',net:'Network',learn:'Canvas',settings:'Settings'};
const icons={
 settings:'M4 6h6m4 0h6M4 12h2m4 0h10M4 18h10m4 0h2M10 4h4v4h-4zM6 10h4v4H6zM14 16h4v4h-4z',
 home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 print:'M6 8V3h12v5 M6 18H3V9h18v9h-3 M6 14h12v7H6z M17 11h1',
 net:'M2 8Q12 -1 22 8 M5 12Q12 5 19 12 M8 16Q12 12 16 16 M11 20h2',
 learn:'M2 8l10-5 10 5-10 5z M5 10v6q7 6 14 0v-6 M22 8v8'
};
function icon(k){return '<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[k]+'"/></svg>'}
let queueNotice='',changingCampus=false,accountError='';
let closingOffline=false,lastProgress='No submission',campus=null,lastCheck=0,lastQueue=0,routeTimer,manualDisconnect=false,validatedBy='';
const noCampus='Connect to the campus network to use printing.';
function autoPrint(){
 if(campus===true&&prefs.campus_ready&&!busy&&!changingCampus&&!pr.balance)return paper('connect')
}
function updateAccountButtons(){
 const blocked=busy||changingCampus;
 const complete=!!$('loginId').value.trim()&&!!$('loginPwd').value.trim();
 $('loginId').disabled=$('loginPwd').disabled=changingCampus;
 $('sessionCampus').disabled=blocked||!complete;
 $('removeCampus').disabled=blocked||!prefs.campus_ready;
 $('saveCampus').disabled=blocked||!complete||!prefs.vault
}
for(const id of ['loginId','loginPwd'])$(id).addEventListener('input',updateAccountButtons);
let api,hidden=false,net={},cv={rows:[],state:'Not refreshed'},pr={},selected=null,busy=false;
for(const k of Object.keys(names)){
 const el=document.createElement('button');el.disabled=locked(k);el.id='nav'+k;el.innerHTML=icon(k)+names[k];el.onclick=()=>show(k);
 document.querySelector('nav').append(el)
}
function locked(k){return (k==='print'&&(!prefs.campus_ready||campus!==true))||(k==='learn'&&!prefs.canvas_ready)}
function show(k){
 if(k==='settings'&&$('windowsPane')&&!$('windowsPane').hidden)desktopAction();
 if(k!=='settings'){clearInputs();put('savedMsg','')}
 if(locked(k))return;
 if(k==='print'&&pr.await_campus&&!manualDisconnect)autoPrint();
 if(k==='print'&&pr.balance&&Date.now()-lastQueue>15000)queueAction();
 for(const id of Object.keys(names)){$(id).hidden=id!==k;$('nav'+id).classList.toggle('active',id===k)}
 put('crumb',tr('Workspace')+'   /   '+tr(names[k]));window.scrollTo(0,0)
}
function confirmOnce(title,text){
 put('qtitle',title);put('qtext',text);$('ask').returnValue='';$('ask').showModal();
 return new Promise(resolve=>$('ask').onclose=()=>resolve($('ask').returnValue==='ok'))
}
function elem(tag,text,cls=''){
 const node=document.createElement(tag);node.textContent=tr(text);node.className=cls;return node
}
function cards(){
 const vals=[
  ['print','Campus Print',pr.balance?(hidden?'Connected':pr.balance):pr.state||'PaperCut',pr.when?pr.state+' · '+pr.when:pr.error||(!pr.state?'Connect your campus account first.':'')],
  ['net','Campus Network',net.state||'Checking…',(net.network||'Identifying')+' · '+(net.last||'—')],
  ['learn','Canvas Assistant',cv.when?cv.rows.length+' pending':cv.state==='Loading'?'Loading…':'View tasks',cv.when?cv.state+' · '+cv.when:cv.state]];
 const stamp=[language,campus,prefs.campus_ready,prefs.canvas_ready,JSON.stringify(vals)].join('/');if($('cards').dataset.last===stamp)return;
 $('cards').dataset.last=stamp;$('cards').replaceChildren();
 for(const [k,label,value,sub] of vals){
  const a=elem('article','');a.tabIndex=locked(k)?-1:0;a.setAttribute('role','button');a.setAttribute('aria-disabled',String(locked(k)));if(!locked(k))a.onclick=()=>show(k);
  a.onkeydown=e=>{if(e.key==='Enter')a.click()};
  a.innerHTML='<div class="between"><div class="icon">'+icon(k)+'</div><span class="arrow">→</span></div>';
  const offline=k==='print'&&campus!==true;
  const title=offline?(campus===null?'Checking…':'Campus network required'):locked(k)?'Setup needed':value;
  a.append(elem('h2',label),elem('div',title,'metric'),elem('p',offline?noCampus:locked(k)?'Open Settings':sub));$('cards').append(a)
 }
}
function tasks(){
 const filter=$('filter').selectedIndex;
 const rows=cv.rows.filter(r=>[true,r.overdue,r.due!==null,r.due===null][filter]);
 put('cs',cv.when?[tr(cv.state)+' '+cv.when,cv.courses+' '+tr('active courses'),cv.review+' '+tr('to check separately'),cv.errors.length+' '+tr('incomplete'),cv.seconds+' s'].join('  ·  '):cv.state);
 for(const [id,items] of [['tasks',rows],['upcoming',cv.rows.slice(0,2)]]){
  const dest=$(id);dest.replaceChildren();
  if(!items.length)dest.append(elem('p',cv.when?(cv.errors.length?'Incomplete results. Check Canvas.':'No matching assignments.'):cv.state));
  items.forEach((r,i)=>{
   const line=elem('div','','item'),group=elem('div','');
   group.append(elem('b',hidden?tr('Assignment')+' '+(i+1):r.name),elem('span',hidden?'Course hidden':r.course));
   line.append(group,elem('div','Unsubmitted'+(r.missing?' · Missing':'')+(r.locked?' · Locked':''),'tag'),
     elem('strong',hidden?(r.overdue?'Overdue':r.due===null?'No date':'Dated'):(r.overdue?'Overdue · ':'')+r.date,r.overdue?'late':''));
   if(r.link&&!hidden){const a=elem('button','Open ↗','link');a.onclick=()=>api.browse(r.link);line.append(a)}
   dest.append(line)
  })
 }
 cards()
}
async function refresh(){
 if(!prefs.canvas_ready)return;
 if($('reload').disabled)return;
 $('reload').disabled=true;cv={state:'Loading',rows:[]};tasks();
 try{cv=await api.assignments()}catch{cv={state:'Refresh failed',rows:[]}}
 $('reload').disabled=false;tasks()
}
$('filter').onchange=tasks;
function renderQueue(){
 const el=$('heldJobs'),held=pr.held,activity=$('queueFilter').selectedIndex===1;
 const processing=pr.processing||[];
 $('jobs').hidden=!activity;$('history').hidden=activity;
 $('refreshQueue').disabled=locked('print')||!pr.balance||busy||changingCampus;
 $('queueFilter').disabled=!pr.balance||busy;
 put('queueCount',Array.isArray(held)?String(held.length+processing.length):'—');
 put('queueMessage',queueNotice|| (pr.queueTime?tr('Updated')+' · '+pr.queueTime:tr('Refresh to load.')));
 el.replaceChildren();$('processing').replaceChildren();
 processing.forEach((row,i)=>{
  const desc=hidden?tr('Document')+' '+(i+1):row[1];
  $('processing').append(elem('p',desc+' · '+row[4]))
 });
 if(!held){el.append(elem('p',pr.balance?'Queue unavailable. Refresh to retry.':'Connect your campus account first.'));return}
 if(!held.length){if(!processing.length)el.append(elem('p','No jobs pending release.'));return}
 const table=elem('table',''),head=table.insertRow();
 for(const name of ['Time','Document','Printer','Pages','Cost','Action'])head.append(elem('th',name));
 held.forEach((job,i)=>{
  const row=table.insertRow();
  job.values.forEach((value,col)=>{
   const label=hidden&&[0,1,2,4].includes(col)?(col===1?tr('Document')+' '+(i+1):'—'):value;
   const cell=row.insertCell();cell.textContent=label||'—'
  });
  const actions=row.insertCell();
  for(const mode of ['cancel','approve']){
   const approve=mode==='approve',ticket=approve?job.approval:job.ticket;
   if(!ticket)continue;
   const button=elem('button',approve?'Approve print':'Cancel job',approve?'primary approve':'cancelJob');
   button.disabled=hidden||busy||changingCampus||locked('print');
   button.onclick=async()=>{
    if(hidden||busy||changingCampus||locked('print'))return;
    const [date,doc,printer,pages,cost]=job.values;
    const label=[doc,date,printer,pages+' '+tr('Pages'),cost].join(' · ');
    const title=approve?'Approve and release this job?':'Cancel this print job?';
    const detail=label+(approve?'\n\n'+tr('This may print immediately and charge your account. Confirm the printer and document first.'):'');
    if(await confirmOnce(title,detail)){
     if(!hidden&&pr.held?.includes(job)&&!locked('print'))queueAction(ticket,mode)
    }
   };
   actions.append(button)
  }
  if(!actions.children.length)actions.textContent=tr('No individual action available.')
 });
 el.append(table);
 if(hidden){
  const reveal=elem('button','Show details');
  reveal.onclick=()=>$('privacy').click();
  el.append(elem('p','Show details to verify the job before taking action.'),reveal)
 }
}
$('queueFilter').onchange=renderQueue;
async function queueAction(ticket='',mode='cancel'){
 if(busy||changingCampus||!pr.balance||locked('print')||$('ask').open)return;
 busy=true;lastQueue=Date.now();
 queueNotice=ticket?(mode==='approve'?'Checking release…':'Checking cancellation…'):'Refreshing queue…';renderPaper();
 try{
  const data=await api.paper(ticket?mode:'queues',ticket);
  if(data.error){
   if(data.error==='Session expired. Connect again.')pr={error:data.error};
   delete pr.held;delete pr.jobs;delete pr.processing;delete pr.queueTime;queueNotice=data.error
  }else{Object.assign(pr,data);queueNotice=data.notice||''}
 }catch{delete pr.held;delete pr.jobs;delete pr.processing;queueNotice='Queue unavailable. Refresh to retry.'}
 finally{busy=false;lastQueue=Date.now();renderPaper()}
}
function renderPaper(){
 renderQueue();
 const blocked=busy||changingCampus||campus!==true;
 updateAccountButtons();
 $('file').disabled=blocked||!pr.balance;
 $('disconnect').disabled=blocked;
 $('connectPaper').disabled=blocked||!prefs.campus_ready;
 const status=accountError?tr('New account not applied')+' · '+tr(accountError):changingCampus?'Verifying campus account…':campus===false?noCampus:pr.error||(pr.balance?'Connected':pr.state);
 $('accountPrint').hidden=!status&&!validatedBy;$('accountPrint').classList.toggle('rejected',!!accountError);
 put('accountPrint',(validatedBy&&!accountError&&!changingCampus?validatedBy+' · '+tr('Verified')+'   |   ':'')+tr('Campus Print')+' · '+tr(status||''));
 put('loginHelp',pr.error||pr.state||loginCopy());
 $('printLogin').hidden=!!pr.balance;
 $('disconnect').hidden=!pr.balance && !pr.error;
 $('readPaper').disabled=!pr.balance||blocked;
 $('send').disabled=!pr.balance||!selected||blocked;
 put('balance',pr.balance?(hidden?'Hidden':pr.balance):'—');
 put('ps',(pr.error||pr.state||'Connect your campus account first.')+(pr.when?' · '+pr.when:''));
 for(const id of ['jobs','history']){
  const rows=pr[id],dest=$(id);dest.replaceChildren();
  if(!rows?.length||hidden){dest.append(elem('p',!rows?'Refresh to load.':hidden?rows.length+(rows.length===1?' row':' rows')+' · Details hidden':'No visible rows.'));continue}
  const table=elem('table','');const head=table.insertRow();
  for(const v of ['Time','Document','Pages','Cost','Status'])head.append(elem('th',tr(v)));
  for(const row of rows){const tr=table.insertRow();for(const v of row)tr.insertCell().textContent=v||'—'}
  dest.append(table)
 }
 cards()
}
function choose(file){
 selected=null;$('file').value='';
 if(!file||file.size===0||file.size>12582912||!/\.(pdf|bmp|dib|gif|jfif|jif|jpe|jpeg|jpg|png|tif|tiff)$/i.test(file.name)){
  put('pick','Choose one supported file up to 12 MiB')
 }else{selected=file;put('pick',hidden?'File selected':file.name+' · '+Math.ceil(file.size/1024)+' KiB')}
 $('send').disabled=busy||!selected||!pr.balance||locked('print')
}
$('file').onchange=e=>choose(e.target.files[0]);
for(const evt of ['dragover','drop'])window.addEventListener(evt,e=>e.preventDefault());
$('drop').ondragover=()=>$('drop').classList.add('over');
$('drop').ondragleave=()=>$('drop').classList.remove('over');
$('drop').ondrop=e=>{$('drop').classList.remove('over');if(!busy&&!locked('print')&&pr.balance)choose(e.dataTransfer.files.length===1?e.dataTransfer.files[0]:null)};
$('send').onclick=async()=>{
 if(!selected||busy||changingCampus)return;
 if(await confirmOnce('Submit one copy?',(hidden?tr('Selected file'):selected.name)+tr(' will be sent once to PaperCut under a random filename. Charges may apply. Check the queue before trying again.')))paper('send')
};
async function paper(action){
 if(busy||changingCampus)return;
 if(action!=='disconnect'&&locked('print'))return;
 if(action==='disconnect')manualDisconnect=true;
 if(action==='connect')manualDisconnect=false;
 busy=true;
 if(action==='connect'){accountError='';pr={state:'Connecting…'};queueNotice=''}
 if(action==='read')queueNotice='Refreshing queue…';
 renderPaper();
 for(const id of ['connectPaper','readPaper','disconnect'])$(id).disabled=true;$('send').disabled=true;$('file').disabled=true;
 try{
  if(action==='send'){
   const file=selected;
   const data=await new Promise((ok,no)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=no;reader.readAsDataURL(file)});
   const res=await api.paper('send',file.name,data);
   put('progress',res.error||res.state);
   if(res.jobs){
    pr.jobs=res.jobs;pr.processing=res.processing||[];delete pr.held;delete pr.queueTime;
    queueNotice='Refreshing queue…';
   }else if(res.error)queueNotice=res.error;
   if(!res.error){selected=null;put('pick','Choose a file or drop it here')}
  }else{
   pr=await api.paper(action);queueNotice='';
  }
 }catch{pr={error:'Connection interrupted. Check the official queue.'}}
 finally{busy=false;lastQueue=Date.now();renderPaper()}
 if(action==='send'&&pr.balance&&!pr.held&&queueNotice==='Refreshing queue…')await queueAction()
}
function syncCampus(available){
 if(campus===available)return;
 campus=available;
 if(!available){
  if($('ask').open&&!$('print').hidden)$('ask').close('cancel');
  if(!$('print').hidden)show('net');
  if(!manualDisconnect&&!pr.error)pr={await_campus:true};
  else if(pr.balance)pr={};
  selected=null;queueNotice='';put('pick','Choose a file or drop it here')
 }
 applyGates();renderPaper()
}
function syncCheck(snapshot){
 if(snapshot.busy||!snapshot.check_id||snapshot.check_id<=lastCheck)return;
 lastCheck=snapshot.check_id;
 const first=campus===null,wasCampus=campus;
 syncCampus(!!snapshot.campus);
 if(!campus||!prefs.campus_ready||manualDisconnect)return;
 if(!pr.balance&&(first||pr.await_campus||(!wasCampus&&!pr.error)))autoPrint();
 else if(pr.balance&&!busy&&!changingCampus&&!$('ask').open){
  paper('read')
 }
}
async function poll(){
 const s=await api.status();net=s.net;
 if(s.route_changed){
  clearTimeout(routeTimer);routeTimer=setTimeout(()=>network('check'),1200)
 }
 if(net.unavailable){lastCheck=0;if(campus!==false)syncCampus(false)}
 else syncCheck(net);
 put('monitorOwner',net.managed?'Background monitor · independent of the Hub window':'In-app monitor · stops when Hub closes');
 $('arm').disabled=!net.armed&&!net.requested&&!prefs.campus;
 $('arm').title=!prefs.campus?tr('Save a campus account in Hub Settings.'):'';
 if(!net.managed&&!net.armed){
  if(!prefs.campus)put('armNote','Save a campus account in Hub Settings.');
  else if($('armNote').textContent===tr('Save a campus account in Hub Settings.'))put('armNote','Recovery requires a verified campus route and sign-in challenge.')
 }
 if(net.managed){
  const note=net.unavailable?'Background monitor unavailable.':net.armed?
    'Recovery on · saved campus account':
    !prefs.campus?'Save a campus account in Hub Settings.':net.monitoring?'Checking only · recovery off':'Monitoring stopped. Recovery off.';
  put('armNote',note)
 }
 if(!s.portal&&pr.balance&&!busy&&!changingCampus){pr={state:'Disconnected'};renderPaper()}
 if(!busy&&!changingCampus&&campus===false){
  if(pr.balance){pr={await_campus:true};renderPaper()}
  if(s.portal&&!closingOffline){
   closingOffline=true;
   try{await api.paper('disconnect')}finally{closingOffline=false}
  }
 }
 if(!busy&&!changingCampus&&campus&&!$('print').hidden&&pr.balance&&!$('ask').open){
  const delay=pr.processing?.length?6000:20000;
  if(Date.now()-lastQueue>=delay&&(pr.processing?.length||pr.held?.length))queueAction()
 }
 $('checkNow').disabled=!!net.busy;
 put('checkNow',net.busy?'Checking…':'Check now');
 lastProgress=s.progress;
 put('progress',hidden?s.progress.split(' · Hub-')[0]:s.progress);
 for(const k of ['route','last','state','detail'])put(k,net[k]);
 put('ssid',net.network);put('recovery',tr('Last recovery')+' · '+tr(net.recovery));
 put('watch',net.monitoring?'Stop monitor':'Start monitor');put('arm',(net.armed||net.requested)?'Disarm recovery':'Enable recovery');
 $('log').replaceChildren(...net.log.map(s=>elem('div',s)));cards()
}
async function network(action){
 if(action==='check'){$('checkNow').disabled=true;put('checkNow','Checking…')}
 const msg=await api.network(action);if(msg)put('armNote',msg);else if(action==='stop')put('armNote','Monitoring stopped. Recovery off.');await poll()
}
$('watch').onclick=()=>network(net.monitoring?'stop':'start');
$('arm').onclick=async()=>{
 if(net.armed||net.requested)return network('disarm');
 if(await confirmOnce('Enable campus recovery?','Only continue if you agree to the BiUH IT Code of Practice. Use the campus account saved in Hub Settings to sign in when the trusted campus challenge is verified. Monitoring starts now.'))network('arm')
};
$('privacy').onclick=()=>{hidden=!hidden;put('privacy',hidden?'Show details':'Hide details');if(hidden)clearInputs();if(selected)choose(selected);tasks();renderPaper()};
put('today',new Date().toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short',year:'numeric'}));
show('home');tasks();renderPaper();
window.addEventListener('pywebviewready',async()=>{
 api=window.pywebview.api;
 prepareLabels();applyPrefs(await api.settings());
 poll();setInterval(poll,1200);
 network('check');refresh()
});
