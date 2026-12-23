var C,state,device,draw,resolveState,RIG;
(async()=>{
 const $=s=>document.querySelector(s),params=new URLSearchParams(location.search);
 const response=await fetch('/api/project'+(params.has('revision')?'?revision='+encodeURIComponent(params.get('revision')):''));
 if(!response.ok)throw Error('项目配置无法加载');RIG=await response.json();C=RIG.manifest;C.labels ||= {};C.devices=C.devices.map(d=>({name:d.id,...d}));
 resolveState=s=>C.states.includes(s)?s:RIG.aliases[s]||s;
 const stateSet=new Set(C.states);
 const themeConfig=RIG.themes&&Array.isArray(RIG.themes.items)&&RIG.themes.items.length?RIG.themes:null;
 const liveDraft=RIG.liveDraft&&typeof RIG.liveDraft.url==='string'?RIG.liveDraft:null;
 const themesByPrefix=themeConfig?[...themeConfig.items].sort((a,b)=>b.prefix.length-a.prefix.length):[];
 function stateTheme(pageId){
  if(!themeConfig||typeof pageId!=='string')return null;
  return themesByPrefix.find(item=>pageId.startsWith(item.prefix))||null;
 }
 function themeVariants(pageId){
  const matched=stateTheme(pageId),variants=new Map();
  if(!matched)return variants;
  const base=pageId.slice(matched.prefix.length);
  for(const item of themeConfig.items){
   const candidate=item.prefix+base;
   if(stateSet.has(candidate))variants.set(item.id,candidate);
  }
  return variants;
 }
 function sidebarLabel(pageId,isPaired){
  let text=C.labels?.[pageId]||pageId;
  if(!isPaired)return text;
  const matched=stateTheme(pageId);
  if(!matched)return text;
  for(const prefix of matched.label_prefixes||[]){
   if(text.startsWith(prefix)){text=text.slice(prefix.length);break}
  }
  for(const suffix of matched.label_suffixes||[]){
   if(text.endsWith(suffix)){text=text.slice(0,-suffix.length);break}
  }
  return text.trim()||(C.labels?.[pageId]||pageId);
 }
 function liveDraftState(themeId){
  if(!liveDraft)return C.states[0];
  const mapped=themeId&&liveDraft.states?.[themeId];
  if(mapped&&stateSet.has(mapped))return mapped;
  if(liveDraft.state&&stateSet.has(liveDraft.state))return liveDraft.state;
  const firstMapped=liveDraft.states&&Object.values(liveDraft.states).find(s=>stateSet.has(s));
  return firstMapped||C.states[0];
 }
 function parseHashToken(token){
  if(liveDraft&&(token===liveDraft.id||token.startsWith(liveDraft.id+':'))){
   const suffix=token.includes(':')?token.slice(liveDraft.id.length+1):'';
   const themeId=themeConfig&&themeConfig.items.some(t=>t.id===suffix)?suffix:null;
   return {live:true,themeId};
  }
  const target=resolveState(token);
  return {live:false,state:stateSet.has(target)?target:null};
 }
 const q=location.hash.slice(1).split('@');
 const initial=parseHashToken(q[0]||'');
 let liveDraftMode=initial.live;
 let preferredTheme=themeConfig?(initial.themeId||(initial.state&&stateTheme(initial.state)?.id)||themeConfig.default||themeConfig.items[0].id):null;
 state=liveDraftMode?liveDraftState(preferredTheme):(initial.state||C.states[0]);
 device=C.devices.some(d=>d.id===q[1])?q[1]:C.devices[0].id;
 document.title=RIG.title+' · '+(RIG.designVersion||RIG.revision)+' | Tailorbird Rig';$('#project-title').textContent=RIG.title+' · '+(RIG.designVersion||RIG.revision);$('#project-description').textContent=RIG.description;
 for(const rev of RIG.revisions){const o=document.createElement('option');o.value=rev.id;o.textContent=rev.label;$('#revision').append(o)}$('#revision').value=RIG.revision;
 $('#revision').onchange=()=>{const id=$('#revision').value;location.assign(location.pathname+(id===RIG.currentRevision?'':'?revision='+encodeURIComponent(id))+location.hash)};
 const safeLink=u=>typeof u==='string'&&((u.startsWith('/')&&!u.startsWith('//'))||/^https?:\/\//.test(u));
 for(const link of RIG.links){
  if(!safeLink(link.url))continue;
  const a=document.createElement('a');a.href=link.url;a.className='tool-link';
  a.innerHTML='<svg aria-hidden="true"><use href="#tool-document"/></svg>';
  a.append(document.createTextNode(link.label));$('#links').append(a);
 }
 $('#tool-project-links').hidden=!$('#links').children.length;
 $('#export').href='/api/review?revision='+encodeURIComponent(RIG.revision);
 const handoffLabel=$('#handoff-label');
 const pageContext=()=>new URLSearchParams({revision:RIG.revision,page:state,device});
 $('#handoff').onclick=async()=>{
  try{
   const r=await fetch('/api/handoff?'+pageContext());if(!r.ok)throw Error('导出失败');
   const data=await r.json();await navigator.clipboard.writeText(data.markdown);
   handoffLabel.textContent='已复制问题清单';setTimeout(()=>handoffLabel.textContent='复制待处理问题',2000);
  }catch(e){$('#error').textContent='无法复制，请使用工具栏的「下载问题交接」。'}
 };
 if(params.has('revision'))$('#component-library-link').href='/components.html?revision='+encodeURIComponent(RIG.revision);
 if(params.has('revision'))for(const link of document.querySelectorAll('[data-showcase]')){
  const url=new URL(link.href);url.searchParams.set('revision',RIG.revision);link.href=url.href;
 }
 function decoratePageButton(button){
  const stats=document.createElement('span'),review=document.createElement('span'),test=document.createElement('span');
  const label=document.createElement('span');label.textContent=button.textContent;
  stats.className='page-row-progress';review.className='page-review-percent';test.className='page-development-percent';
  review.textContent='0%';test.textContent='开发 0%';
  stats.append(review,test);button.replaceChildren(stats,label);
  showPageDevelopment(button);
 }
 function updatePageDocs(){
  const query=pageContext();
  $('[data-doc=technical]').href='/assets/page-doc.html?'+query;
  $('#handoff-download').href='/api/handoff?'+query+'&format=markdown';
 }
 let implementation={},implementationExclusions={},implementationPlatforms=null;
 const developmentByPage=new Map();
 const developmentProgress=document.createElement('div');
 developmentProgress.id='development-test-progress';
 developmentProgress.innerHTML='<div class="overall-review-label"><span>开发进度</span><strong>—</strong></div><progress aria-label="开发进度" hidden></progress><small role="status">正在读取开发进度…</small><div class="platform-progress-list" hidden></div>';
 $('#review-progress').append(developmentProgress);
 const pageDevelopmentSummary=document.createElement('div');
 pageDevelopmentSummary.id='page-development-summary';
 pageDevelopmentSummary.hidden=true;
 $('#review-progress').append(pageDevelopmentSummary);
 function evidenceUrl(path,revision=RIG.revision){
  if(typeof path!=='string'||path.includes('\\'))return null;
  const parts=path.split('/');
  if(parts.some(part=>!part||part==='.'||part==='..'))return null;
  return '/revisions/'+encodeURIComponent(revision)+'/'+parts.map(encodeURIComponent).join('/');
 }
 function mountUrl(mountName,path){
  if(typeof mountName!=='string'||typeof path!=='string'||path.includes('\\'))return null;
  const parts=path.split('/');
  if(parts.some(part=>!part||part==='.'||part==='..'))return null;
  return '/mount/'+encodeURIComponent(mountName)+'/'+parts.map(encodeURIComponent).join('/');
 }
 const image = $('#image');
 const workspace = image.closest('.review-workspace');
 const comparison = $('#simulator-comparison');
 const simulatorImage = $('#simulator-image');
 const simulatorRaw = $('#simulator-raw');
 const previewTools = document.createElement('div');
 previewTools.className = 'live-preview-tools';
 const previewToggle = document.createElement('button');
 previewToggle.type = 'button';
 const previewReplay = document.createElement('button');
 previewReplay.type = 'button';
 previewReplay.textContent = '重放';
 const previewHint = document.createElement('small');
 previewTools.append(previewToggle, previewReplay, previewHint);
 workspace.before(previewTools);
 let previewFrame, previewUrl, previewDevice, previewKey, showLive;
 const draftFrames = new Map();
 let activeDraftTab = null;

 function clearPreviewFrames() {
  previewFrame?.remove();
  previewFrame = null;
  for (const frame of draftFrames.values()) frame.remove();
  draftFrames.clear();
 }

 function sizeFrame(frame) {
  if (!frame || !previewDevice) return;
  const width = Math.ceil(previewDevice.w);
  const height = Math.ceil(previewDevice.h);
  const scale = Math.min(image.clientWidth / width, image.clientHeight / height);
  frame.style.width = width + 'px';
  frame.style.height = height + 'px';
  frame.style.left = (image.clientWidth - width * scale) / 2 + 'px';
  frame.style.top = (image.clientHeight - height * scale) / 2 + 'px';
  frame.style.transform = 'scale(' + scale + ')';
 }

 function fitPreview() {
  sizeFrame(previewFrame);
  for (const frame of draftFrames.values()) sizeFrame(frame);
 }

 function draftTabConfig(tabId) {
  return tabId && liveDraft?.tabs?.[tabId] ? liveDraft.tabs[tabId] : null;
 }

 function draftTabState(tabId) {
  const cfg = draftTabConfig(tabId);
  if (!cfg) return state;
  const mapped = preferredTheme && cfg.states?.[preferredTheme];
  return mapped || cfg.state || (cfg.states && Object.values(cfg.states)[0]) || state;
 }

 function ensureDraftFrame(slotKey) {
  let frame = draftFrames.get(slotKey);
  if (frame) return frame;
  const stage = image.closest('.review-stage');
  if (!stage) return null;
  const isMain = slotKey === 'main';
  const cfg = isMain ? null : draftTabConfig(slotKey);
  const baseUrl = isMain
   ? evidenceUrl(liveDraft.url)
   : (cfg?.mount ? mountUrl(cfg.mount, cfg.url) : evidenceUrl(cfg?.url));
  if (!baseUrl) return null;
  frame = document.createElement('iframe');
  frame.className = 'live-preview-frame';
  frame.dataset.draftSlot = slotKey;
  frame.title = liveDraft.label + ' · 交互预览';
  frame.setAttribute('sandbox', 'allow-scripts');
  const query = new URLSearchParams({ page: isMain ? state : draftTabState(slotKey), device });
  if (liveDraft.tabs) query.set('tab_bridge', isMain ? 'main' : slotKey);
  frame.src = baseUrl + '?' + query;
  image.after(frame);
  draftFrames.set(slotKey, frame);
  sizeFrame(frame);
  return frame;
 }

 function showDraftSlot(slotKey, selectTabOnMain = null) {
  activeDraftTab = slotKey === 'main' ? null : slotKey;
  const target = ensureDraftFrame(slotKey);
  if (!target) return;
  for (const [k, f] of draftFrames.entries()) f.hidden = k !== slotKey;
  previewFrame = target;
  sizeFrame(target);
  if (slotKey === 'main' && selectTabOnMain) {
   const send = () => target.contentWindow?.postMessage({ type: 'tailorbird:select-tab', tab: selectTabOnMain }, '*');
   if (target.dataset.loaded === '1') send();
   else target.addEventListener('load', send, { once: true });
  }
  if (!target.dataset.loadWired) {
   target.dataset.loadWired = '1';
   target.addEventListener('load', () => { target.dataset.loaded = '1'; });
  }
 }

 window.addEventListener('message', event => {
  if (!liveDraftMode || !liveDraft?.tabs) return;
  const data = event.data;
  if (!data || data.type !== 'tailorbird:tab' || typeof data.tab !== 'string') return;
  const fromFrame = [...draftFrames.entries()].find(([, f]) => f.contentWindow === event.source);
  if (!fromFrame) return;
  if (liveDraft.tabs[data.tab]) {
   showDraftSlot(data.tab);
  } else {
   showDraftSlot('main', data.tab);
  }
 });

 function showPreviewMode() {
  previewTools.hidden = !previewUrl;
  const defaultLive = liveDraftMode ? true : (liveDraft?.prefer_static_pages ? false : comparison.hidden);
  const live = Boolean(previewUrl && (liveDraftMode || (showLive ?? defaultLive)));
  workspace.classList.toggle('show-live-preview', live);
  if (!live) {
   clearPreviewFrames();
  } else if (liveDraftMode) {
   showDraftSlot(activeDraftTab && draftTabConfig(activeDraftTab) ? activeDraftTab : 'main');
  } else if (!previewFrame && image.closest('.review-stage')) {
   previewFrame = document.createElement('iframe');
   previewFrame.className = 'live-preview-frame';
   previewFrame.title = (C.labels[state] || state) + ' · 交互预览';
   previewFrame.setAttribute('sandbox', 'allow-scripts');
   previewFrame.src = previewUrl + '?' + new URLSearchParams({page:state,device});
   image.after(previewFrame);
   fitPreview();
  }
  previewToggle.hidden = liveDraftMode;
  previewToggle.textContent = live ? '查看静态图' : '试用交互稿';
  previewReplay.hidden = !previewFrame;
  previewHint.textContent = liveDraftMode ? '完整动态设计稿 · 可直接在画布内完整操作。' : live ? '在设计稿一侧直接操作。' : '当前机型的静态参考图。';
 }

 previewToggle.onclick = () => { showLive = !workspace.classList.contains('show-live-preview'); showPreviewMode(); };
 previewReplay.onclick = () => {
  if (!previewFrame) return;
  clearPreviewFrames();
  showPreviewMode();
 };
 new ResizeObserver(fitPreview).observe(image);

 function updatePreview(currentDevice) {
  const key = (liveDraftMode ? 'live-draft:' : '') + state + '@' + device;
  if (previewKey === key) return;
  if (!liveDraftMode) activeDraftTab = null;
  clearPreviewFrames();
  previewKey = key;
  previewUrl = evidenceUrl(liveDraftMode ? liveDraft.url : C.live_previews?.[state]);
  previewDevice = currentDevice;
  showLive = undefined;
  showPreviewMode();
 }
 function alphaEvidence(page,id){
  return implementation[page]?.[id];
 }
 function platformEntry(page,id,pid){
  return implementation[page]?.[id]?.platforms?.[pid]||null;
 }
 function platformExclusion(page,id,pid){
  return implementationExclusions[page]?.[id]?.platforms?.[pid]||null;
 }
 function comparisonEntry(page,id){
  const entry=alphaEvidence(page,id);
  if(!entry)return null;
  if(implementationPlatforms){
   for(const plat of implementationPlatforms){
    const item=entry.platforms?.[plat.id];
    if(item?.screenshot)return item;
   }
   return null;
  }
  return entry.screenshot?entry:null;
 }
 function showComparison(){
  if(liveDraftMode){
   comparison.hidden=true;
   workspace.classList.remove('has-comparison');
   simulatorImage.removeAttribute('src');
   simulatorRaw.removeAttribute('href');
   return;
  }
  const entry=comparisonEntry(state,device);
  const screenshot=entry&&evidenceUrl(entry.screenshot,entry.revision);
  comparison.hidden=!screenshot;
  workspace.classList.toggle('has-comparison',Boolean(screenshot));
  if(screenshot){
   simulatorImage.src=screenshot;
   simulatorImage.alt=image.alt+' · 模拟器截图';
   simulatorRaw.href=screenshot;
  }else{
   simulatorImage.removeAttribute('src');
   simulatorRaw.removeAttribute('href');
  }
 }
 function showDevelopmentProgress(exclusions){
  implementationExclusions=exclusions||{};
  let passed=0,excluded=0,total=0;
  const platformTotals=new Map();
  if(implementationPlatforms){
   for(const plat of implementationPlatforms)platformTotals.set(plat.id,{plat,passed:0,excluded:0,total:0});
   for(const page of C.states){
    let pagePassed=0,pageExcluded=0,pageTotal=0;
    const byPlatform=[];
    for(const plat of implementationPlatforms){
     let pPassed=0,pExcluded=0;
     for(const devId of plat.devices){
      pageTotal++;
      const agg=platformTotals.get(plat.id);
      agg.total++;
      if(platformEntry(page,devId,plat.id)){pagePassed++;pPassed++;agg.passed++;continue}
      const exc=platformExclusion(page,devId,plat.id);
      if(['not_implemented','out_of_scope'].includes(exc?.kind)&&typeof exc.reason==='string'&&exc.reason.trim()){
       pageExcluded++;pExcluded++;agg.excluded++;
      }
     }
     byPlatform.push({id:plat.id,label:plat.label,passed:pPassed,total:plat.devices.length,excluded:pExcluded});
    }
    developmentByPage.set(page,{passed:pagePassed,total:pageTotal,excluded:pageExcluded,byPlatform});
    passed+=pagePassed;excluded+=pageExcluded;total+=pageTotal;
   }
  }else{
   for(const page of C.states){
    let pagePassed=0,pageExcluded=0;
    for(const {id} of C.devices){
     if(alphaEvidence(page,id)){pagePassed++;continue}
     const exception=exclusions?.[page]?.[id];
     if(['not_implemented','out_of_scope'].includes(exception?.kind)&&
        typeof exception.reason==='string'&&exception.reason.trim())pageExcluded++;
    }
    developmentByPage.set(page,{passed:pagePassed,total:C.devices.length,excluded:pageExcluded});
    passed+=pagePassed;excluded+=pageExcluded;
   }
   total=C.states.length*C.devices.length;
  }
  for(const button of $('#states').querySelectorAll('button[data-page]'))showPageDevelopment(button);
  const percent=developmentPercent(passed,total);
  developmentProgress.querySelector('strong').textContent=total?percent+'%':'—';
  const bar=developmentProgress.querySelector('progress');
  bar.hidden=!total;
  if(total){bar.max=total;bar.value=passed}
  const label=implementationPlatforms?`${passed} / ${total} 项已开发`:`${passed} / ${total} 个页面 × 机型已开发`;
  developmentProgress.querySelector('small').textContent=label+(excluded?` · 本期范围例外 ${excluded} ${implementationPlatforms?'项':'个'}`:'');
  const platList=developmentProgress.querySelector('.platform-progress-list');
  platList.replaceChildren();
  if(implementationPlatforms&&implementationPlatforms.length){
   platList.hidden=false;
   for(const {plat,passed:pPassed,total:pTotal,excluded:pExcluded} of platformTotals.values()){
    const row=document.createElement('div');row.className='platform-progress-row';row.dataset.platform=plat.id;
    const pct=developmentPercent(pPassed,pTotal);
    const head=document.createElement('div');head.className='platform-progress-head';
    const name=document.createElement('span');name.textContent=plat.label;
    const val=document.createElement('strong');val.textContent=`${pct}% (${pPassed}/${pTotal})`;
    head.append(name,val);
    const prog=document.createElement('progress');prog.max=pTotal||1;prog.value=pPassed;prog.setAttribute('aria-label',plat.label+'开发进度');
    row.append(head,prog);
    if(pExcluded){const note=document.createElement('small');note.textContent=`例外 ${pExcluded} 项`;row.append(note)}
    platList.append(row);
   }
  }else{
   platList.hidden=true;
  }
  renderPageDevelopmentSummary();
 }
 function developmentPercent(passed,total){
  if(!total)return 0;
  return passed===total?100:Math.min(99.9,Math.round(1000*passed/total)/10);
 }
 function showPageDevelopment(button){
  const progress=developmentByPage.get(button.dataset.page);
  if(!progress)return;
  const {passed,total,excluded,byPlatform}=progress,percent=developmentPercent(passed,total);
  const label=button.querySelector('.page-development-percent');
  label.textContent='开发 '+percent+'%';
  if(byPlatform){
   const breakdown=byPlatform.map(p=>`${p.label} ${p.passed}/${p.total}`).join(' · ');
   label.title=`已开发 ${passed} / ${total}（${breakdown}）`+(excluded?` · 本期范围例外 ${excluded} 项`:'');
  }else{
   label.title=passed+' / '+total+' 个机型已开发'+(excluded?' · 本期范围例外 '+excluded+' 个':'');
  }
  button.style.setProperty('--development-progress',percent+'%');
 }
 function renderPageDevelopmentSummary(){
  if(!implementationPlatforms||!implementationPlatforms.length){
   pageDevelopmentSummary.hidden=true;pageDevelopmentSummary.replaceChildren();return;
  }
  const progress=developmentByPage.get(state);
  const percent=progress?developmentPercent(progress.passed,progress.total):0;
  pageDevelopmentSummary.hidden=false;
  pageDevelopmentSummary.replaceChildren();
  const header=document.createElement('div');header.className='overall-review-label';
  const title=document.createElement('span');title.textContent='当前页开发进度';
  const pct=document.createElement('strong');pct.textContent=percent+'%';
  header.append(title,pct);
  pageDevelopmentSummary.append(header);
  const deviceNames=new Map(C.devices.map(d=>[d.id,d.name||d.id]));
  const grid=document.createElement('div');grid.className='page-platform-matrix';
  for(const plat of implementationPlatforms){
   const row=document.createElement('div');row.className='page-platform-row';row.dataset.platform=plat.id;
   const platLabel=document.createElement('span');platLabel.className='page-platform-name';platLabel.textContent=plat.label;
   const chips=document.createElement('div');chips.className='page-platform-devices';
   for(const devId of plat.devices){
    const done=platformEntry(state,devId,plat.id);
    const exc=platformExclusion(state,devId,plat.id);
    const chip=document.createElement('button');chip.type='button';
    chip.className='page-dev-chip '+(done?'is-done':exc?'is-excluded':'is-pending');
    if(devId===device)chip.classList.add('is-current');
    chip.textContent=(done?'✓ ':exc?'− ':'')+deviceNames.get(devId);
    chip.title=done?`${plat.label} · ${deviceNames.get(devId)}：已开发（${done.build}）\n${done.summary}`
      :exc?`${plat.label} · ${deviceNames.get(devId)}：范围例外（${exc.reason}）`
      :`${plat.label} · ${deviceNames.get(devId)}：待开发`;
    chip.onclick=()=>{$('#error').textContent='';device=devId;draw()};
    chips.append(chip);
   }
   row.append(platLabel,chips);
   grid.append(row);
  }
  pageDevelopmentSummary.append(grid);
 }
 function attachReportPopup(control,report,lazyImages){
  const wrapper=document.createElement('div');wrapper.className='device-evidence';
  report.id='device-report-'+control.dataset.device;
  control.setAttribute('aria-describedby',report.id);
  control.removeAttribute('title');
  control.replaceWith(wrapper);wrapper.append(control,report);
  function positionReport(){
   delete wrapper.dataset.dismissed;
   const rect=wrapper.getBoundingClientRect();
   const width=Math.min(340,window.innerWidth-24);
   const left=Math.max(12,Math.min(rect.left,window.innerWidth-width-12));
   report.style.setProperty('--report-shift',(left-rect.left)+'px');
   const below=window.innerHeight-rect.bottom,above=rect.top;
   wrapper.classList.toggle('report-above',below<360&&above>below);
   report.style.setProperty('--report-height',Math.max(80,Math.min(430,Math.max(above,below)-12))+'px');
   for(const {img,src} of lazyImages){if(!img.hasAttribute('src')&&src)img.src=src}
  }
  wrapper.addEventListener('pointerenter',positionReport);
  wrapper.addEventListener('focusin',positionReport);
  wrapper.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&wrapper.dataset.dismissed!=='true'){
    event.stopPropagation();control.focus({preventScroll:true});wrapper.dataset.dismissed='true';
   }
  });
 }
 function decorateDevices(){
  const deviceNames=new Map(C.devices.map(d=>[d.id,d.name||d.id]));
  for(const control of $('#devices').querySelectorAll('button[data-device]')){
   if(control.closest('.device-evidence'))continue;
   const devId=control.dataset.device;
   if(implementationPlatforms){
    const applicable=implementationPlatforms.filter(p=>p.devices.includes(devId));
    if(!applicable.length)continue;
    const badges=document.createElement('span');badges.className='device-platforms';badges.setAttribute('aria-hidden','true');
    const report=document.createElement('div');report.className='device-report';
    const title=document.createElement('strong');title.textContent='开发进度 · '+(deviceNames.get(devId)||devId);
    report.append(title);
    const lazyImages=[];
    for(const plat of applicable){
     const entry=platformEntry(state,devId,plat.id);
     const exc=platformExclusion(state,devId,plat.id);
     const badge=document.createElement('span');
     badge.className='device-platform '+(entry?'device-alpha is-done':exc?'is-excluded':'is-pending');
     badge.dataset.platform=plat.id;
     badge.textContent=plat.label;
     badges.append(badge);
     const item=document.createElement('div');item.className='device-report-platform '+(entry?'is-done':exc?'is-excluded':'is-pending');
     const head=document.createElement('div');head.className='device-report-platform-head';
     const name=document.createElement('strong');name.textContent=plat.label;
     const status=document.createElement('span');
     status.textContent=entry?'已开发':exc?'本期范围例外':'待开发';
     head.append(name,status);
     item.append(head);
     if(entry){
      const build=document.createElement('small');build.textContent='已开发 · 构建 '+entry.build;
      const summary=document.createElement('p');summary.textContent=entry.summary;
      item.append(build,summary);
      const screenshot=entry.screenshot?evidenceUrl(entry.screenshot,entry.revision):null;
      const reportUrl=entry.report?evidenceUrl(entry.report,entry.revision):null;
      if(screenshot){
       const img=document.createElement('img');img.alt=plat.label+' · 模拟器截图';
       lazyImages.push({img,src:screenshot});item.append(img);
      }
      if(reportUrl||screenshot){
       const link=document.createElement('a');link.href=reportUrl||screenshot;link.target='_blank';link.rel='noopener';
       link.textContent=reportUrl?'打开完整报告 ↗':'查看原始截图 ↗';
       item.append(link);
      }
     }else if(exc){
      const reason=document.createElement('p');reason.textContent=exc.reason;
      item.append(reason);
     }else{
      const note=document.createElement('small');note.textContent='尚未完成此端开发';
      item.append(note);
     }
     report.append(item);
    }
    control.append(badges);
    attachReportPopup(control,report,lazyImages);
    continue;
   }
   const entry=alphaEvidence(state,devId);
   if(!entry)continue;
   const screenshot=entry.screenshot?evidenceUrl(entry.screenshot,entry.revision):null;
   const badge=document.createElement('span');badge.className='device-alpha';badge.textContent='已开发';
   badge.setAttribute('aria-hidden','true');control.append(badge);
   const report=document.createElement('div');report.className='device-report';
   const title=document.createElement('strong');title.textContent=screenshot?'开发进度 · 模拟器报告':'开发进度 · 已开发';
   const summary=document.createElement('p');summary.textContent=entry.summary;
   const build=document.createElement('small');build.textContent='已开发 · 构建 '+entry.build;
   const lazyImages=[];
   report.append(title,build);
   if(screenshot){
    const img=document.createElement('img');img.alt='模拟器截图';
    lazyImages.push({img,src:screenshot});report.append(img);
   }
   report.append(summary);
   const reportUrl=entry.report?evidenceUrl(entry.report,entry.revision):null;
   if(reportUrl||screenshot){
    const link=document.createElement('a');link.href=reportUrl||screenshot;
    link.target='_blank';link.rel='noopener';link.textContent=reportUrl?'打开完整报告 ↗':'查看原始截图 ↗';
    report.append(link);
   }
   attachReportPopup(control,report,lazyImages);
  }
 }
 function renderThemes(){
  const host=$('#themes');
  if(!host)return;
  if(!themeConfig){host.hidden=true;host.replaceChildren();return}
  host.hidden=false;host.replaceChildren();
  host.setAttribute('aria-label',themeConfig.label||'主题');
  let variants,currentTheme,isShared,isSingle;
  if(liveDraftMode&&liveDraft?.states){
   variants=new Map(Object.entries(liveDraft.states).filter(([,s])=>stateSet.has(s)));
   currentTheme=themeConfig.items.find(t=>t.id===preferredTheme&&variants.has(t.id))||themeConfig.items.find(t=>variants.has(t.id))||null;
   isShared=variants.size===0;
   isSingle=Boolean(currentTheme&&variants.size===1);
  }else{
   currentTheme=stateTheme(state);
   variants=themeVariants(state);
   isShared=!currentTheme;
   isSingle=Boolean(currentTheme&&variants.size===1);
  }
  const head=document.createElement('div');head.className='theme-group-head';
  const heading=document.createElement('span');heading.className='theme-group-label';heading.textContent=themeConfig.label||'主题';
  head.append(heading);
  if(isSingle||isShared){
   const hint=document.createElement('small');hint.className='theme-group-hint';
   hint.textContent=isSingle?'仅'+currentTheme.label:'通用';
   head.append(hint);
  }
  const options=document.createElement('div');options.className='theme-options';
  for(const item of themeConfig.items){
   const b=document.createElement('button');b.type='button';b.dataset.theme=item.id;
   if(item.accent)b.style.setProperty('--theme-accent',item.accent);
   const available=isShared||variants.has(item.id);
   const active=isShared?item.id===preferredTheme:item.id===currentTheme.id;
   b.className=active?'active':'';
   b.setAttribute('aria-pressed',String(active));
   b.disabled=!available;
   b.textContent=item.label;
   b.title=!available?'当前页面暂无'+item.label+'主题':isShared?'当前页面不分主题；点击可将目录切换为'+item.label+'主题':'切换为'+item.label+'主题';
   b.onclick=()=>{
    if(!available)return;
    $('#error').textContent='';
    preferredTheme=item.id;
    const target=variants.get(item.id);
    if(target)state=target;
    draw();
   };
   options.append(b);
  }
  host.append(head,options);
 }
 function resolveGroupEntries(rawStates,assigned){
  const entries=[],seen=new Set();
  const activeTheme=liveDraftMode?null:stateTheme(state),activeBase=activeTheme?state.slice(activeTheme.prefix.length):null;
  for(const s of rawStates){
   if(!stateSet.has(s))continue;
   if(!themeConfig){
    if(seen.has(s))continue;
    seen.add(s);assigned.add(s);
    entries.push({state:s,isPaired:false});
    continue;
   }
   const matched=stateTheme(s);
   const key=matched?'t:'+s.slice(matched.prefix.length):'s:'+s;
   if(seen.has(key))continue;
   seen.add(key);
   if(matched){
    const base=s.slice(matched.prefix.length);
    const variants=themeVariants(s);
    for(const v of variants.values())assigned.add(v);
    let picked=variants.get(preferredTheme)||s;
    if(activeTheme&&activeBase===base&&variants.has(activeTheme.id))picked=state;
    entries.push({state:picked,isPaired:variants.size>1});
   }else{
    assigned.add(s);
    entries.push({state:s,isPaired:false});
   }
  }
  return entries;
 }
 draw=function(){
  $('#states').replaceChildren();$('#devices').replaceChildren();
  if(liveDraft){
   const wrap=document.createElement('div');wrap.className='live-draft-section';
   const btn=document.createElement('button');btn.type='button';btn.id='live-draft-entry';btn.dataset.liveDraft='true';
   btn.className='live-draft-btn'+(liveDraftMode?' active':'');
   btn.setAttribute('aria-pressed',String(liveDraftMode));
   const top=document.createElement('span');top.className='live-draft-head';
   top.innerHTML='<svg aria-hidden="true"><use href="#tool-motion"/></svg>';
   const titleSpan=document.createElement('span');titleSpan.textContent=liveDraft.label;top.append(titleSpan);
   btn.append(top);
   if(liveDraft.description){
    const sub=document.createElement('small');sub.className='live-draft-desc';sub.textContent=liveDraft.description;
    btn.append(sub);
   }
   btn.onclick=()=>{
    $('#error').textContent='';
    liveDraftMode=true;
    state=liveDraftState(preferredTheme);
    draw();
   };
   wrap.append(btn);
   const divider=document.createElement('div');divider.className='sidebar-section-divider';
   divider.textContent=liveDraft.section_label||'静态设计稿';
   $('#states').append(wrap,divider);
  }
  const assigned=new Set(),groups=RIG.groups.map(g=>({label:g.label,entries:resolveGroupEntries(g.states,assigned)}));
  const remaining=C.states.filter(s=>!assigned.has(s));
  if(remaining.length)groups.push({label:'设计页面',entries:resolveGroupEntries(remaining,assigned)});
  for(const g of groups){
   if(!g.entries.length)continue;
   const details=document.createElement('details'),summary=document.createElement('summary');
   summary.textContent=g.label;details.open=!liveDraftMode&&g.entries.some(e=>e.state===state);details.append(summary);
   for(const entry of g.entries){
    const s=entry.state,b=document.createElement('button');
    b.dataset.page=s;b.textContent=sidebarLabel(s,entry.isPaired);b.className=!liveDraftMode&&s===state?'active':'';
    b.onclick=()=>{
     $('#error').textContent='';liveDraftMode=false;state=s;
     if(entry.isPaired&&stateTheme(s))preferredTheme=stateTheme(s).id;
     draw();
    };
    decoratePageButton(b);details.append(b);
   }
   $('#states').append(details);
  }
  for(const d of C.devices){const b=document.createElement('button');b.textContent=d.name||d.id;b.dataset.device=d.id;b.className=d.id===device?'active':'';b.setAttribute('aria-pressed',String(d.id===device));b.onclick=()=>{$('#error').textContent='';device=d.id;draw()};$('#devices').append(b)}
  decorateDevices();
  renderThemes();
  const activeThemeLabel=themeConfig?.items.find(t=>t.id===preferredTheme)?.label;
  $('#title').textContent=liveDraftMode?(liveDraft.label+(activeThemeLabel?' · '+activeThemeLabel:'')):(C.labels?.[state]||state);
  const d=C.devices.find(d=>d.id===device);$('#size').textContent=d.physicalW?`${d.physicalW} × ${d.physicalH} px · ${d.name} · ${RIG.revision}`:`${d.w} × ${d.h} 设计画幅 · ${d.name} · ${RIG.revision}`;
  const rel=(C.image_template||'screens/{device}/{state}.png').replace('{device}',device).replace('{state}',state);
  const url='/revisions/'+encodeURIComponent(RIG.revision)+'/'+rel.split('/').map(encodeURIComponent).join('/');
  $('#image').src=url;$('#image').alt=(liveDraftMode?liveDraft.label:(C.labels?.[state]||state))+' · '+d.name;
  $('#raw').href=url;$('#raw').hidden=liveDraftMode;
  const hashPage=liveDraftMode?(liveDraft.id+(preferredTheme?':'+preferredTheme:'')):state;
  history.replaceState(null,'',location.pathname+location.search+'#'+hashPage+'@'+device);
  showComparison();
  updatePreview(d);
  updatePageDocs();
  renderPageDevelopmentSummary();
 };
 const arrows={ArrowUp:['#states [data-live-draft],#states [data-page]',-1],ArrowDown:['#states [data-live-draft],#states [data-page]',1],
               ArrowLeft:['#devices [data-device]',-1],ArrowRight:['#devices [data-device]',1]};
 document.addEventListener('keydown',e=>{
  const step=arrows[e.key];
  if(!step||e.defaultPrevented||e.isComposing||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey||
     document.querySelector('dialog[open]')||
     e.target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable="false"])'))return;
  e.preventDefault();
  const [selector,direction]=step;
  const items=[...document.querySelectorAll(selector)];
  const current=items.findIndex(item=>item.classList.contains('active'));
  const next=current<0?null:items[current+direction];
  if(!next)return;
  const keepFocus=e.target.closest?.('#states,#devices');
  next.click();
  if(next.isConnected)return;
  const active=document.querySelector(selector+'.active');
  if(keepFocus)active.focus({preventScroll:true});
  active.scrollIntoView({block:'nearest',inline:'nearest'});
 });
 window.addEventListener('hashchange',()=>{
  const [pageToken,deviceId]=location.hash.slice(1).split('@');
  const parsed=parseHashToken(pageToken||'');
  if(parsed.live){
   liveDraftMode=true;
   if(parsed.themeId)preferredTheme=parsed.themeId;
   state=liveDraftState(preferredTheme);
  }else if(parsed.state){
   liveDraftMode=false;
   state=parsed.state;
   const matched=stateTheme(state);
   if(matched)preferredTheme=matched.id;
  }
  if(C.devices.some(item=>item.id===deviceId))device=deviceId;
  draw();
 });
 draw();
 const checks=document.createElement('script');checks.src='/assets/page-checks.js';document.body.append(checks);
 fetch('/api/implementation?revision='+encodeURIComponent(RIG.revision)).then(r=>{
  if(!r.ok)throw Error();
  return r.json();
 }).then(data=>{
  implementationPlatforms=Array.isArray(data?.platforms)&&data.platforms.length?data.platforms:null;
  implementation=data?.pages||{};showDevelopmentProgress(data?.exclusions);decorateDevices();
  showComparison();showPreviewMode();
 }).catch(()=>{developmentProgress.querySelector('small').textContent='暂时无法读取开发进度'});
 // Follow the latest revision in this tab; explicitly selected historical revisions remain pinned.
 setInterval(async()=>{if(params.has('revision'))return;try{const r=await fetch('/api/project',{cache:'no-store'});if(!r.ok)return;const next=await r.json();if(next.revision!==RIG.revision)location.reload()}catch{}},3000);
})().catch(e=>document.querySelector('#error').textContent=e.message);
