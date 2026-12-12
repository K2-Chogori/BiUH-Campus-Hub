// This expression runs only in the user's PaperCut window. No cookie or login field access.
(action, arg) => {
  if (location.origin !== 'https://papercut.hibiuh.edu.cn:9192') return {stage:'outside'};
  const $ = s => document.querySelector(s);
  const text = el => el?.innerText.trim() || '';
  const nav = $('#linkUserSummary');
  if (!nav) return {stage:$('input[type=password]')?'login':'loading'};
  const go = el => {
    if(!el || (el.href && el.origin !== location.origin) || el.disabled) return false;
    el.click();
    return true;
  };
  const menu = {summary:nav,history:$('#linkUserPrintLogs'),queue:$('#linkUserWebPrint'),held:$('#linkUserReleaseJobs')};
  if(Object.hasOwn(menu,action)) return go(menu[action]);
  const copies = $('#copies-input');
  const zone = $('.dropzone-div');
  const table = $('table.web-print-jobs');
  const balance = $('.stat-bal .val');
  const held=$('table.results th.actionColumnHeader')?.closest('table');
  const hist = $('table.results:not(.web-print-jobs)');
  const stage = held?'held':zone?'upload':copies?'copies':table?'queue':balance?'summary':hist?'history':'other';
  if(action==='wizard' && table) {
    return go([...document.querySelectorAll('a.btn')].find(a=>/提交任务|submit a job/i.test(text(a))));
  }
  if(action==='next' && copies?.value==='1'){
    return go([...document.querySelectorAll('input[type=submit]')].find(a=>/上传文件|upload documents/i.test(a.value)));
  }
  if(action==='drop' && zone && $('#upload') && !$('.dz-preview')){
    const bytes=Uint8Array.from(atob(arg.data),c=>c.charCodeAt(0));
    const dt=new DataTransfer();
    dt.items.add(new File([bytes],arg.name,{type:arg.mime}));
    zone.dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}));
    return true;
  }
  const previews = [...document.querySelectorAll('.dz-preview')];
  const ready = previews.length===1 && !$('.dz-error') && !$('#upload')?.disabled;
  if(action==='submit' && zone && ready && text($('.dz-filename')).includes(arg))return go($('#upload'));
  if(action!=='read' && action!=='cancel' && action!=='approve')return false;
  const rows = t => [...t.querySelectorAll('tr')].filter(r=>r.cells[0]?.tagName==='TD' && r.cells.length>=7);
  const grab = (r,cols) => cols.map(col=>{
    const cell=typeof col==='string'?r.querySelector('.'+col):r.cells[col];
    return text(cell?.querySelector(':scope > .responsive-label + *')||cell);
  });
  // Only individual controls observed in the school's action column.
  // Never act on a page-wide link. Recheck the row at click time.
  const fields=['dateColumnValue','documentColumnValue','printerColumnValue','pagesColumnValue','costColumnValue'];
  function control(row,mode){
    const name=mode==='cancel'?/^(取消|取消任务|取消列印|取消工作|cancel|cancel job|abbrechen|auftrag abbrechen)$/i:
      /^(打印|列印|释放|釋放|批准|审批|print|release|print job|release job|approve|drucken|freigeben)$/i;
    const links=[...row.querySelectorAll('td.actionColumnValue a[href]')].filter(a=>
      a.origin===location.origin && a.getClientRects().length &&
      a.getAttribute('aria-disabled')!=='true' && !a.classList.contains('disabled') && name.test(text(a)));
    return links.length===1?links[0]:null;
  }
  const pending=held?[...held.querySelectorAll('tr')].filter(r=>r.querySelector('td.documentColumnValue')).map(row=>({
    row,values:grab(row,fields),cancel:control(row,'cancel'),approve:control(row,'approve')
  })):[];
  if(action==='cancel'||action==='approve'){
    const match=pending.filter(r=>JSON.stringify(r.values)===JSON.stringify(arg));
    return match.length===1 && !!match[0][action] && go(match[0][action]);
  }
  return {stage,held:pending.map(x=>({values:x.values,canCancel:!!x.cancel,canPrint:!!x.approve})),
    releasePage:!!menu.held,web:!!menu.queue,balance:text(balance),copies:copies?.value,ready,
    percent:$('.dz-upload')?.style.width||'',
    history:hist?rows(hist).filter(r=>r.querySelector('.usageDateColumnValue')).map(r=>grab(r,[
      'usageDateColumnValue','documentNameColumnValue','totalPagesColumnValue','usageCostColumnValue','statusColumnValue'])):[],
    jobs:table?rows(table).map(r=>grab(r,[1,3,4,5,6])):[]};
}
