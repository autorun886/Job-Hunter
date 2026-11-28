'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const labels = {all:'全部文本', title:'职位标题', description:'职位描述', company:'公司', department:'部门', location:'工作地点'};
const statuses = {idle:'可更新',running:'采集中',waiting_login:'等待登录',needs_login:'需要登录',error:'更新异常'};
let state, settings, view = 'search', result = {jobs:[],rejected:[],total:0}, rejected = false, searchSequence = 0, saveSequence = Promise.resolve();
let polling = false, lastSourceStamp = '', loadedSources = false, settingsRevision = 0;
let lastSavedSettings = '', searchController, visibleLimit = 50, pollTimer;
const getCache = new Map(), pendingGets = new Map();
let activePreset='', selectedPlanId=0, detailJob=null, lastAppliedFilters=null, discoveryApplied=null;
const noteDrafts=new Map();
const workflowLabels={new:'未处理',researching:'待研究',applied:'已投递',interviewing:'面试中',closed:'已结束'};

function notify(message) {
  $('toast').textContent = message; $('toast').hidden = false;
  clearTimeout(notify.timer); notify.timer = setTimeout(() => $('toast').hidden = true, 4200);
}
function showError(message) { $('error').textContent = message; $('error').hidden = !message; }
async function api(path, body, signal) {
  if(body===undefined && pendingGets.has(path))return pendingGets.get(path);
  const request = fetchAPI(path, body, signal);
  if(body!==undefined)return request;
  pendingGets.set(path, request);
  try{return await request;}finally{pendingGets.delete(path);}
}
async function fetchAPI(path, body, signal) {
  const cached = getCache.get(path);
  const response = await fetch('/api/' + path, body === undefined ? {cache:'no-store',headers:cached?.etag?{'If-None-Match':cached.etag}:{},signal} : {method:'POST',headers:{'Content-Type':'application/json','X-Job-Hunter-Token':state.token},body:JSON.stringify(body),signal});
  if(response.status===304 && cached)return cached.value;
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || '操作失败');
  if(body===undefined)getCache.set(path,{etag:response.headers.get('ETag'),value});
  return value;
}
function date(value) { return value ? new Date(value).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}) : '尚未更新'; }
function sourceName(id) { return state.sources.find(s=>s.id===id)?.name || id; }
function safeLink(url) { try { const parsed = new URL(url); return ['http:','https:'].includes(parsed.protocol) ? parsed.href : '#'; } catch {return '#';} }
function currentFilters() {
  if(view==='favorites')return {...settings,companies:[...new Set(state.groups.flatMap(g=>g.companies))],sources:state.sources.map(s=>s.id),query:$('favorites-query').value.trim(),city:'',rules:[],preset:'',match_categories:[],mode:'all',favorite:true,only_new:false,exclude_ignored:false,workflow_status:'',sort:$('favorites-sort').value,query_mode:'literal',since:''};
  return {...settings,query:$('query').value.trim(),city:$('city').value.trim(),rules:readRules(),mode:$('rule-mode').value,collection_keywords:$('collection-keywords').value.split(/[,，\n]/).map(s=>s.trim()).filter(Boolean),favorite:false,preset:activePreset,match_categories:activePreset==='reverse'&&$('match-scope').value==='core'?['direct_title','technical_description']:[],only_new:$('only-new').checked,exclude_ignored:!$('show-ignored').checked,workflow_status:$('workflow-filter').value,sort:$('sort').value,active_plan_id:selectedPlanId};
}
function portableFilters() {
  const all=currentFilters(), keys=['companies','sources','query','city','rules','mode','favorite','preset','match_categories','only_new','exclude_ignored','workflow_status','sort','query_mode','since','collection_keywords'];
  const filters=Object.fromEntries(keys.filter(k=>all[k]!==undefined).map(k=>[k,all[k]]));
  delete filters.favorite;
  if(filters.preset)delete filters.rules;else{delete filters.preset;delete filters.match_categories;}
  return filters;
}
function syncPresetUI() {
  $('match-scope').disabled=activePreset!=='reverse';
  $('match-scope').closest('label').hidden=activePreset!=='reverse';
  updateTemplateState();
}
function updateTemplateState(){
  const rules=readRules();
  const patterns={'preset-ai':'大模型|算法|机器学习|Agent|LLM','preset-engineering':'软件|开发|工程师|前端|后端|测试|架构','preset-product':'产品|设计|交互|用户体验'};
  const selected=activePreset==='reverse'?'preset-security':!rules.length?'preset-all':Object.keys(patterns).find(id=>rules.length===1&&rules[0].field==='title'&&rules[0].kind==='include'&&rules[0].pattern===patterns[id]);
  document.querySelectorAll('.preset-line button').forEach(button=>button.setAttribute('aria-pressed',String(button.id===selected)));
  const descriptions={'preset-security':'逆向与客户端安全，自动排除物流等同名职位。','preset-ai':'大模型、算法、机器学习和智能体相关职位。','preset-engineering':'开发、测试、架构与软件工程相关职位。','preset-product':'产品、设计、交互与用户体验相关职位。','preset-all':'全部职位，可按关键词或城市缩小范围。'};
  $('preset-label').textContent=selected?descriptions[selected]:'已按关键词细化筛选条件';
}
function readRules() {
  return [...$('rules').querySelectorAll('.rule')].map(row=>({field:row.querySelector('[data-field]').value,kind:row.querySelector('[data-kind]').value,pattern:row.dataset.pattern,ignore_case:row.dataset.ignoreCase!=='false',multiline:row.dataset.multiline==='true'}));
}
async function saveSettings(filters=currentFilters()) {
  const revision = ++settingsRevision;
  const snapshot = {...filters}; delete snapshot.favorite;
  const serialized = JSON.stringify(snapshot);
  const run = saveSequence.catch(()=>{}).then(async()=>{
    if(serialized===lastSavedSettings)return;
    await api('settings', snapshot);
    lastSavedSettings=serialized;
  });
  saveSequence = run;
  await run;
  if(revision===settingsRevision)settings = {...settings,...snapshot};
}
function renderCompanies() {
  const expanded = new Map([...$('company-groups').querySelectorAll('details')].map(d=>[d.querySelector('summary').textContent,d.open]));
  const focused = document.activeElement;
  const focusKey = focused?.dataset.company ? ['company',focused.dataset.company] : focused?.dataset.group !== undefined ? ['group',focused.dataset.group] : null;
  const query = $('company-search').value.trim().toLowerCase();
  $('selected-count').textContent = `${settings.companies.length} 家已选`;
  const groups = state.groups.map((group,i)=>{
    const companies = group.companies.filter(c=>c.toLowerCase().includes(query));
    if (!companies.length) return '';
    const chips = companies.map(c=>`<button class="chip" data-company="${escapeHTML(c)}" aria-pressed="${settings.companies.includes(c)}">${escapeHTML(c)}</button>`).join('');
    const groupButton = `<button class="text-button" data-group="${i}" aria-label="切换${escapeHTML(group.name)}全部公司">${group.companies.every(c=>settings.companies.includes(c))?'清空':'全选'}</button>`;
    if (i>1 && !query) return `<details class="company-group" ${group.companies.some(c=>settings.companies.includes(c))?'open':''}><summary>${escapeHTML(group.name)} · ${companies.length} 家</summary><div class="inline group-name">${groupButton}</div><div class="chips">${chips}</div></details>`;
    return `<div class="company-group"><div class="group-name">${escapeHTML(group.name)} ${groupButton}</div><div class="chips">${chips}</div></div>`;
  });
  $('company-groups').innerHTML = (query ? groups.join('') : groups.slice(0,2).join('')+`<details class="more-groups"><summary>更多行业 · 电商、游戏、金融、云计算、硬件、汽车等 8 类</summary>${groups.slice(2).join('')}</details>`) || '<p class="muted">没有匹配的公司名称</p>';
  $('company-groups').querySelectorAll('details').forEach(d=>{const key=d.querySelector('summary').textContent;if(expanded.has(key))d.open=expanded.get(key);});
  if(focusKey)[...$('company-groups').querySelectorAll('button')].find(b=>b.dataset[focusKey[0]]===focusKey[1])?.focus({preventScroll:true});
  renderScopeSummary();
}
function renderChannels() {
  $('source-toggles').innerHTML = state.sources.map(s=>`<button class="chip" data-source="${s.id}" aria-pressed="${settings.sources.includes(s.id)}">${escapeHTML(s.name)}${s.adapter?'':' · 待接入'}${s.status==='needs_login'?' · 待登录':''}</button>`).join('');
  renderScopeSummary();
}
function renderScopeSummary() {
  const companies=settings.companies;
  const names=companies.slice(0,3).join('、');
  $('scope-summary').textContent=companies.length?`${names}${companies.length>3?`等 ${companies.length} 家公司`:''} · ${settings.sources.length} 个渠道`:'尚未选择公司，请展开设置搜索范围';
}
function setScopeCollapsed(collapsed) {
  $('scope-options').hidden=collapsed;
  $('scope-summary').hidden=!collapsed;
  $('toggle-scope').setAttribute('aria-expanded',String(!collapsed));
  $('toggle-scope').textContent=collapsed?'修改选择 ↓':'收起选择 ↑';
}
$('toggle-scope').onclick=()=>{
  const collapsed=!$('scope-options').hidden;
  setScopeCollapsed(collapsed);
  try{localStorage.setItem('job-hunter-scope-collapsed',String(collapsed));}catch{}
};
try{setScopeCollapsed(localStorage.getItem('job-hunter-scope-collapsed')==='true');}catch{}
function addRule(rule={field:'title',kind:'include',pattern:'',ignore_case:true,multiline:false}) {
  if ($('rules').children.length >= 20) return notify('最多添加20条规则');
  const row = document.createElement('div'); row.className = 'rule';
  row.innerHTML = `<div class="rule-head"><select data-kind aria-label="条件方式"><option value="include">包含任一词</option><option value="exclude">排除这些词</option></select><select data-field aria-label="查找位置">${Object.entries(labels).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select><button class="rule-remove" aria-label="删除条件">×</button></div><input data-terms aria-label="条件关键词" placeholder="输入关键词，多个词用逗号分隔"><p class="template-condition" hidden>方案内置条件；输入关键词可替换</p>`;
  row.querySelector('[data-kind]').value=rule.kind; row.querySelector('[data-field]').value=rule.field;
  row.dataset.pattern=rule.pattern;
  row.dataset.ignoreCase=String(rule.ignore_case!==false);row.dataset.multiline=String(!!rule.multiline);
  const simple=!/[\\^$.*+?()[\]{}]/.test(rule.pattern);
  row.querySelector('[data-terms]').value=simple?rule.pattern.split('|').join('，'):'';
  row.querySelector('.template-condition').hidden=simple||!rule.pattern;
  row.querySelector('[data-terms]').oninput=event=>{
    row.dataset.pattern=event.target.value.split(/[,，\n]/).map(s=>s.trim()).filter(Boolean).map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|');
    row.dataset.ignoreCase='true';row.dataset.multiline='false';
    row.querySelector('.template-condition').hidden=true;
  };
  row.querySelector('.rule-remove').onclick=()=>{row.remove();useCustomRules();updateFilterStatus();}; $('rules').append(row);
}
function renderResults() {
  renderCoverage();
  let jobs = rejected ? [...result.rejected,...(result.category_excluded||[])] : result.jobs;
  if ((view==='favorites'?$('favorites-sort'):$('sort')).value==='company') jobs=[...jobs].sort((a,b)=>a.company.localeCompare(b.company,'zh-CN'));
  $('result-count').textContent=jobs.length;
  $('result-summary').textContent = `${rejected?'被排除':'匹配'} ${jobs.length} 个职位${result.rejected.length+(result.category_excluded_count||0)?` · 已排除 ${result.rejected.length+(result.category_excluded_count||0)} 个`:''}`;
  $('query-hint').textContent=result.query_hint||'';
  if (view!=='favorites'&&(!settings.companies.length || !settings.sources.length)) {
    $('results').innerHTML='<div class="empty"><div class="empty-symbol">⌕</div><h3>先圈定你的搜索范围</h3><p>在上方选择关注公司和数据渠道。清空选择会暂停对应采集，历史职位仍然保留。</p></div>'; return;
  }
  if (!jobs.length && view==='favorites') {
    $('results').innerHTML='<div class="empty"><h3>'+($('favorites-query').value?'收藏中没有匹配结果':'还没有收藏职位')+'</h3><p>收藏独立于发现页的公司、渠道与筛选条件。</p><button class="outline" data-view="search">去发现职位</button></div>';return;
  }
  if (!jobs.length) {
    const count=result.coverage?.scope_count||0;
    const active=state.sources.some(s=>settings.sources.includes(s.id)&&s.status==='running');
    const failed=state.sources.some(s=>settings.sources.includes(s.id)&&['error','needs_login'].includes(s.status));
    const heading=!count?(active?'正在从所选渠道采集':failed?'采集尚未成功，暂无可搜索数据':'当前范围还没有采集数据'):result.total&&!rejected?'候选职位被条件排除':'本地筛选暂未命中';
    const hint=!count?'结果为零不代表原站没有职位。请查看上方渠道状态，或点击“去原站搜这个词”。':'关键词、城市与方案同时生效。可重置筛选或查看被排除职位。';
    $('results').innerHTML=`<div class="empty"><div class="empty-symbol">⌕</div><h3>${heading}</h3><p>${hint}</p><div class="empty-actions">${$('query').value?'<button id="clear-query" class="outline">清空关键词</button>':''}${readRules().length?'<button id="clear-rules" class="outline">清空筛选条件</button>':''}<button class="outline" data-view="sources">查看渠道与更新状态 ↗</button></div></div>`;return;
  }
  $('results').innerHTML=jobs.slice(0,visibleLimit).map(j=>`<article class="job-row ${j.seen_at?'':'job-unread'}"><div class="company-initial" aria-hidden="true">${escapeHTML(j.company.slice(0,2))}</div><div class="job-body"><div class="job-top"><button class="job-title" data-job="${j.id}">${escapeHTML(j.title)}</button><span class="salary">${escapeHTML(j.salary||'薪资未公开')}</span></div><div class="job-meta"><span>${escapeHTML(j.company)}</span><span>${escapeHTML(j.location||'地点见原站')}</span>${j.experience?`<span>${escapeHTML(j.experience)}</span>`:''}</div><div class="job-tags">${j.match_reason?`<span class="tag match-badge">${escapeHTML(j.match_reason)}</span>`:''}${j.workflow_status&&j.workflow_status!=='new'?`<span class="tag">${escapeHTML(workflowLabels[j.workflow_status])}</span>`:''}<span class="tag">${escapeHTML(sourceName(j.source))}</span>${j.department?`<span class="tag">${escapeHTML(j.department)}</span>`:''}${j.evidence.filter(e=>e.matched).slice(0,2).map(e=>`<span class="tag">${e.kind==='exclude'?'排除':'命中'} ${escapeHTML(labels[e.field]||'方案条件')}</span>`).join('')}</div><div class="job-bottom"><span>发现于 ${date(j.first_seen)}</span><button class="favorite" data-favorite="${j.id}" aria-pressed="${!!j.favorite}" aria-label="${j.favorite?'取消收藏':'收藏'}${escapeHTML(j.title)}">${j.favorite?'★':'☆'}</button></div></div></article>`).join('') + (jobs.length>visibleLimit ? `<button id="load-more" class="outline full">加载更多（已显示 ${visibleLimit} / ${jobs.length}）</button>` : '');
}
function renderCoverage() {
  if(!state||!settings)return;
  const sources=state.sources.filter(s=>settings.sources.includes(s.id)&&(!s.companies.length||s.companies.some(c=>settings.companies.includes(c))));
  const uncovered=settings.companies.filter(c=>!sources.some(s=>s.adapter&&(!s.companies.length||s.companies.includes(c))));
  const count=result.coverage?.scope_count??0;
  const expanded=$('coverage').querySelector('details')?.open||false;
  $('coverage').innerHTML=`<details ${expanded?'open':''}><summary>本地 ${count} 个职位 · ${sources.length} 个渠道${sources.some(s=>s.status==='running')?' · 采集中':sources.some(s=>['error','needs_login'].includes(s.status))?' · 有渠道需处理':''}</summary><div class="coverage-details">${sources.map(s=>`<p><span class="status ${s.status}">${escapeHTML(s.name)} · ${s.adapter?statuses[s.status]:'待接入'}</span> ${escapeHTML(s.message||'尚未完成首轮采集')}</p>`).join('')}${uncovered.length?`<p>所选 ${uncovered.length} 家公司尚无已启用的采集适配器：${escapeHTML(uncovered.slice(0,5).join('、'))}${uncovered.length>5?'等':''}。</p>`:''}${result.coverage?.missing_description?`<p>${result.coverage.missing_description} 条职位缺少描述，描述规则可能漏掉这些职位。</p>`:''}</div></details>`;
}
async function search({save=true,filtersOverride=null}={}) {
  const sequence=++searchSequence;
  searchController?.abort();
  const controller=searchController=new AbortController();
  showError(''); $('preview-rules').disabled=true;
  $('search-submit').disabled=true;$('search-submit').textContent='搜索中…';
  $('results').setAttribute('aria-busy','true');
  try {
    const filters=filtersOverride||currentFilters();
    if (save&&view!=='favorites') await saveSettings(filters);
    if(sequence!==searchSequence)return;
    const next=await api('search',filters,controller.signal);
    if (sequence!==searchSequence) return;
    result=next;lastAppliedFilters=structuredClone(filters);if(view==='search')discoveryApplied=structuredClone(filters);visibleLimit=50;renderResults();updateFilterStatus();updateTemplateState();
    if(next.queued.length){notify('已显示本地结果，正在后台更新过期来源'); await loadState();}
  } catch(error){if(sequence===searchSequence && error.name!=='AbortError') showError(error.message);}
  finally{if(sequence===searchSequence){$('preview-rules').disabled=false;$('search-submit').disabled=false;$('search-submit').textContent='搜索本地';$('results').setAttribute('aria-busy','false');}}
}
async function applyImmediate(keys) {
  const current=currentFilters();
  const base=structuredClone(view==='favorites'?current:(discoveryApplied||current));
  for(const key of keys)base[key]=structuredClone(current[key]);
  // Keep manual keyword/template edits as drafts until explicit submission.
  return search({filtersOverride:base});
}
function renderSources() {
  $('source-list').innerHTML=state.sources.map(s=>`<article class="source-row"><div class="source-info"><h3>${escapeHTML(s.name)}<span class="status ${s.status}">${!s.adapter?'待接入':statuses[s.status]}</span></h3><p class="muted">${s.login?'账号会话 · '+(s.session_saved?'已加密保存':'尚未保存'):'公开招聘页面，无需账号'} · 本地 ${s.count} 条 · ${date(s.last_success)}</p><p class="muted">${escapeHTML(s.message||(!s.adapter?'该渠道可选，采集适配器尚待实现。':'选择对应公司和渠道后，可开始更新。'))}</p><p class="muted"><a href="${safeLink(s.url)}" target="_blank" rel="noopener noreferrer">打开官方入口 ↗</a></p></div><div class="source-actions"><button class="chip" data-source="${s.id}" aria-pressed="${settings.sources.includes(s.id)}">${settings.sources.includes(s.id)?'已启用':'启用'}</button>${s.login&&s.adapter?`<button class="outline" data-action="${s.status==='waiting_login'?'complete':'login'}" data-id="${s.id}">${s.status==='waiting_login'?'完成登录':s.session_saved?'重新登录':'连接账号'}</button>`:''}${s.session_saved||s.status==='waiting_login'?`<button class="outline" data-action="disconnect" data-id="${s.id}">断开连接</button>`:''}<button class="outline" data-action="refresh" data-id="${s.id}" ${!s.adapter||!settings.sources.includes(s.id)||(['running','waiting_login'].includes(s.status)||(s.login&&s.status==='needs_login'))?'disabled':''}>刷新</button></div></article>`).join('');
  renderTaskRuns();
}
function renderSubscriptions() {
  $('subscription-list').innerHTML=state.subscriptions.length?state.subscriptions.map(s=>`<div class="activity-row"><div><strong>${escapeHTML(s.name)}</strong><p>创建于 ${date(s.created)} · 采集时检查新增职位</p></div><button class="text-button" data-delete-sub="${s.id}">删除订阅</button></div>`).join(''):'<div class="empty"><h3>把一组规则保存下来</h3><p>在“发现职位”中设置公司、渠道和筛选方案，然后保存为订阅。提醒从订阅创建之后开始。</p><button class="outline" data-view="search">选择筛选方案</button></div>';
  $('notification-list').innerHTML=state.notifications.length?state.notifications.map(n=>`<div class="activity-row ${n.seen?'':'notification-unread'}"><div><button class="job-title" data-job="${n.job}">${escapeHTML(n.title)}</button><p>${escapeHTML(n.company)} · ${escapeHTML(n.name)}</p></div><span class="muted">${date(n.created)}</span></div>`).join(''):'<p class="muted">尚无新职位提醒。程序运行并发现匹配职位后，会在这里显示。</p>';
  const count=state.notifications.filter(n=>!n.seen).length;$('unread').textContent=count||'';
}
function renderPlans() {
  const plans=state.plans||[];
  if(selectedPlanId&&!plans.some(p=>p.id===selectedPlanId))selectedPlanId=0;
  $('saved-plan').innerHTML='<option value="">当前临时搜索</option>'+plans.map(p=>`<option value="${p.id}">${escapeHTML(p.name)}</option>`).join('');
  $('saved-plan').value=selectedPlanId||'';
  $('update-plan').disabled=!selectedPlanId;$('delete-plan').disabled=!selectedPlanId;
}
function renderTaskRuns() {
  $('run-list').innerHTML=state.runs.length?state.runs.map(r=>`<div class="activity-row"><div><strong>${escapeHTML(sourceName(r.source))}</strong><p>${escapeHTML(r.message||'任务执行中')} · 已读取 ${r.count||0} 条</p></div><div class="task-controls"><span class="muted">${date(r.started)}</span>${!r.ended?`<button class="text-button" data-task-action="cancel" data-task-id="${r.id}">取消采集</button>`:['stopped','interrupted','error'].includes(r.status)&&!r.request?.login?`<button class="text-button" data-task-action="resume" data-task-id="${r.id}">继续任务</button>`:''}</div></div>`).join(''):'<div class="empty"><p>还没有采集任务。</p></div>';
}
function applyPlan(plan) {
  const filters=plan.filters;
  settings={...settings,...filters};selectedPlanId=plan.id;
  $('query').value=filters.query||'';$('city').value=filters.city||'';
  $('collection-keywords').value=(filters.collection_keywords||[]).join(', ');
  activePreset=filters.preset||'';$('rules').replaceChildren();
  (activePreset==='reverse'?state.reverse_rules:filters.rules||[]).forEach(addRule);
  $('rule-mode').value=filters.mode||'all';$('match-scope').value=filters.match_categories?.length?'core':'all';
  $('only-new').checked=!!filters.only_new;$('show-ignored').checked=filters.exclude_ignored===false;
  $('workflow-filter').value=filters.workflow_status||'';$('sort').value=filters.sort||'relevance';
  $('plan-name').value=plan.name;syncPresetUI();renderPlans();renderCompanies();renderChannels();
}
async function loadState() {
  const next=await api('state');
  if(next===state)return false;
  const previous=state;
  const stamp=String(next.revision);
  const changed=loadedSources&&lastSourceStamp!==stamp;lastSourceStamp=stamp;loadedSources=true;
  state=next;
  if(!settings)settings=structuredClone(next.settings);
  $('storage-summary').textContent=`本地已存 ${state.total} 条职位 · 按来源保存`;
  if(!previous||JSON.stringify(previous.sources)!==JSON.stringify(next.sources)){renderChannels();renderSources();}
  else if(JSON.stringify(previous.runs)!==JSON.stringify(next.runs))renderSources();
  if(!previous||JSON.stringify([previous.subscriptions,previous.notifications])!==JSON.stringify([next.subscriptions,next.notifications]))renderSubscriptions();
  if(!previous||JSON.stringify(previous.plans)!==JSON.stringify(next.plans))renderPlans();
  schedulePoll();
  renderCoverage();
  return changed;
}
async function changeView(next) {
  view=next;showError('');
  document.querySelectorAll('.nav').forEach(n=>{n.classList.toggle('active',n.dataset.view===view);if(n.dataset.view===view)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');});
  $('refresh').hidden=!['search','sources'].includes(view);
  const favorite=view==='favorites';
  $('search-view').classList.toggle('favorites-mode',favorite);
  for(const selector of ['.plan-bar','.scope','.collection-options','#search-form','.daily-filters','.rules-panel','#coverage','#show-rejected','#sort'])document.querySelector(selector).hidden=favorite;
  $('favorites-form').hidden=!favorite;
  $('results-title').firstChild.textContent=favorite?'已收藏职位 ':'职位结果 ';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  $('search-view').hidden=!['search','favorites'].includes(view);$('sources-view').hidden=view!=='sources';$('subscriptions-view').hidden=view!=='subscriptions';
  const copy={search:['发现职位','下一份工作，从这里开始。','选好公司与渠道，让规则帮你缩小范围。'],favorites:['我的收藏','值得留意的机会。','所有收藏集中在这里，不受发现页筛选条件影响。'],sources:['数据来源','让机会保持更新。','管理独立的渠道连接、会话与采集任务。'],subscriptions:['订阅提醒','把关注留给新机会。','订阅保存独立规则，提醒新发现的匹配职位。']}[view];
  $('crumb').textContent=copy[0];$('page-title').textContent=copy[1];$('page-description').textContent=copy[2];
  if(view==='favorites')await search({save:false});
  else if(view==='search')await search({save:false,filtersOverride:discoveryApplied||currentFilters()});
}
async function openDetail(id) {
  const previous=[...result.jobs,...result.rejected,...(result.category_excluded||[])].find(j=>j.id===id);
  const full=(await api('jobs/'+id)).job;
  const job=detailJob={...previous,...full,evidence:previous?.evidence||[]};
  $('detail-source').textContent=sourceName(job.source);$('detail-title').textContent=job.title;
  $('detail-meta').textContent=[job.company,job.location,job.salary,job.department].filter(Boolean).join(' · ');
  $('detail-description').textContent=job.description||'此来源尚未采集到完整职位描述。描述字段的包含规则会将此职位排除；请前往原站查看完整要求。';
  $('detail-evidence').innerHTML=job.evidence.length?job.evidence.map(e=>`<div class="evidence"><strong>${e.kind==='exclude'?'排除':'包含'} · ${escapeHTML(labels[e.field])} · ${e.matched?'已命中':'未命中'}</strong>${e.snippet?`<p>${escapeHTML(e.snippet)}</p>`:''}</div>`).join(''):'<p class="muted">当前显示全部符合条件的职位。</p>';
  $('detail-time').textContent=`首次发现 ${date(job.first_seen)} · 最近采集 ${date(job.last_seen)} · 状态以原站为准`;
  $('detail-link').href=safeLink(job.url);$('job-dialog').showModal();
  const draft=noteDrafts.get(String(id));
  $('detail-workflow').value=draft?.workflow_status||job.workflow_status||'new';$('detail-note').value=draft?.note??job.note??'';
  $('note-draft-status').hidden=!draft;$('note-draft-status').textContent=draft?'已恢复本次会话中未保存的草稿':'';
  $('toggle-ignore').textContent=job.ignored?'恢复显示':'不感兴趣';
  if(!job.seen_at){await api('jobs/'+id+'/state',{seen:true});if(lastAppliedFilters)await search({save:false,filtersOverride:lastAppliedFilters});}
}
async function toggleSource(id) {
  settings.sources=settings.sources.includes(id)?settings.sources.filter(x=>x!==id):[...settings.sources,id];
  renderChannels();renderSources();
  const source=state.sources.find(s=>s.id===id);
  if(settings.sources.includes(id)&&source.login&&source.adapter&&!source.session_saved)notify('渠道已选中，请到“数据来源”连接账号');
  if(view==='search')await applyImmediate(['sources']);
  else await saveSettings({...settings,sources:settings.sources});
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('button');if(!button||!state)return;
  try {
    if(button.dataset.view)return await changeView(button.dataset.view);
    if(button.id==='load-more'){visibleLimit+=50;renderResults();return;}
    if(button.id==='clear-query'){$('query').value='';return await search();}
    if(button.id==='clear-rules'){useCustomRules();$('rules').replaceChildren();return await search();}
    if(button.dataset.company){const c=button.dataset.company;settings.companies=settings.companies.includes(c)?settings.companies.filter(x=>x!==c):[...settings.companies,c];renderCompanies();return await applyImmediate(['companies']);}
    if(button.dataset.group!==undefined){const cs=state.groups[Number(button.dataset.group)].companies;settings.companies=cs.every(c=>settings.companies.includes(c))?settings.companies.filter(c=>!cs.includes(c)):[...new Set([...settings.companies,...cs])];renderCompanies();return await applyImmediate(['companies']);}
    if(button.dataset.source)return await toggleSource(button.dataset.source);
    if(button.dataset.job)return openDetail(button.dataset.job);
    if(button.dataset.taskAction){button.disabled=true;await api('collections/'+button.dataset.taskId+'/'+button.dataset.taskAction,{});notify(button.dataset.taskAction==='cancel'?'已请求取消；当前页面处理结束后停止':'已提交续跑任务');await loadState();return;}
    if(button.dataset.favorite){const job=[...result.jobs,...result.rejected].find(j=>j.id===button.dataset.favorite);await api('favorite',{id:job.id,favorite:!job.favorite});job.favorite=!job.favorite;if(view==='favorites')await search({save:false});else renderResults();return;}
    if(button.dataset.action){const action=button.dataset.action;button.disabled=true;const path={login:'login',complete:'login/complete',disconnect:'disconnect',refresh:'refresh'}[action];const response=await api(path,{source:button.dataset.id});notify(action==='complete'?'正在核验会话':action==='disconnect'?'正在断开并删除会话':response.queued===false?'该来源已有任务':action==='refresh'&&!response.queued.length?'该来源未启用或未选对应公司':'任务已提交');await loadState();return;}
    if(button.dataset.deleteSub){await api('subscriptions/delete',{id:Number(button.dataset.deleteSub)});await loadState();notify('订阅已删除');}
  }catch(error){showError(error.message);button.disabled=false;}
});
$('company-search').oninput=renderCompanies;
$('all-companies').onclick=async()=>{settings.companies=[...new Set(state.groups.flatMap(g=>g.companies))];renderCompanies();await applyImmediate(['companies']);};
$('clear-companies').onclick=async()=>{settings.companies=[];renderCompanies();await applyImmediate(['companies']);};
$('search-form').onsubmit=event=>{event.preventDefault();search();};
$('favorites-form').onsubmit=event=>{event.preventDefault();search({save:false});};
$('favorites-sort').onchange=()=>search({save:false});
$('preview-rules').onclick=()=>search();$('add-rule').onclick=()=>{useCustomRules();addRule();$('rules').lastElementChild?.querySelector('[data-terms]').focus();updateFilterStatus();};
$('preset-security').onclick=async()=>{
  activePreset='reverse';syncPresetUI();
  $('rules').replaceChildren();(state.reverse_rules||[]).forEach(addRule);
  $('query').value='';$('rule-mode').value='all';$('collection-keywords').value='逆向';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  if(!$('subscription-name').value)$('subscription-name').value='逆向与客户端安全';
  await search();notify('已应用逆向方案；点击刷新可按“逆向”采集原站职位');
};
$('preset-ai').onclick=async()=>{useCustomRules();$('rules').replaceChildren();addRule({field:'title',kind:'include',pattern:'大模型|算法|机器学习|Agent|LLM',ignore_case:true});$('query').value='';$('rule-mode').value='all';await search();notify('已应用 AI / 大模型筛选');};
for(const [id,name,words] of [['preset-engineering','软件研发','软件|开发|工程师|前端|后端|测试|架构'],['preset-product','产品与设计','产品|设计|交互|用户体验']])$(id).onclick=async()=>{
  useCustomRules();$('rules').replaceChildren();addRule({field:'title',kind:'include',pattern:words,ignore_case:true});
  $('query').value='';$('rule-mode').value='all';await search();notify(`已应用${name}方案`);
};
$('preset-all').onclick=()=>{$('rules').replaceChildren();useCustomRules();$('query').value='';search();};
$('show-rejected').onclick=()=>{rejected=!rejected;$('show-rejected').setAttribute('aria-pressed',rejected);$('show-rejected').textContent=rejected?'返回命中职位':'查看被排除职位';renderResults();};
$('sort').onchange=()=>applyImmediate(['sort']);
$('close-detail').onclick=()=>{cacheNoteDraft();$('job-dialog').close();};
let collectionSubmitting=false;
function setCollectionSubmitting(busy) {
  collectionSubmitting=busy;
  for(const id of ['refresh','collect-search'])$(id).disabled=busy;
  $('refresh').textContent=busy?'正在提交…':'↻ 更新原站职位';
}
$('refresh').onclick=async()=>{
  if(collectionSubmitting)return;
  showError('');setCollectionSubmitting(true);
  try{await saveSettings({...settings,collection_keywords:$('collection-keywords').value.split(/[,，\n]/).map(s=>s.trim()).filter(Boolean)});const value=await api('refresh',{});notify(value.queued.length?`已提交 ${value.queued.length} 个渠道更新`:'没有可更新的渠道，请检查选择、连接状态或正在执行的任务');await loadState();}
  catch(e){showError(e.message);}
  finally{setCollectionSubmitting(false);}
};
$('collect-search').onclick=async()=>{
  const keyword=$('query').value.trim();
  if(collectionSubmitting)return;
  if(!keyword){$('query').focus();return notify('先输入要去原站搜索的关键词');}
  if(keyword.length>60)return showError('原站关键词最多60字符；更多条件请使用筛选方案');
  $('collection-keywords').value=keyword;
  showError('');setCollectionSubmitting(true);
  try{await saveSettings();const response=await api('refresh',{});notify(response.queued.length?'已提交原站关键词采集，结果会自动更新':'没有启动新任务，请查看渠道是否已启用、已登录或正在采集');await loadState();await search({save:false});}catch(e){showError(e.message);}
  finally{setCollectionSubmitting(false);}
};
$('save-schedule').onclick=async()=>{try{settings.auto_refresh=$('auto-refresh').checked;settings.interval_minutes=Number($('interval').value);await saveSettings();notify('更新设置已保存');}catch(e){showError(e.message);}};
$('subscribe').onclick=async()=>{try{const filters=portableFilters();const plan=(state.plans||[]).find(p=>p.id===selectedPlanId);const linked=plan&&Object.keys({...plan.filters,...filters}).filter(k=>k!=='favorite').every(k=>JSON.stringify(plan.filters[k])===JSON.stringify(filters[k]));await api('subscriptions',{name:$('subscription-name').value,filters,...(linked?{plan_id:selectedPlanId}:{})});$('subscription-name').value='';await loadState();notify(linked?'已订阅所选方案；更新方案后订阅同步生效':'已按当前筛选保存订阅，将提醒后续发现的新职位');}catch(e){showError(e.message);}};
$('mark-read').onclick=async()=>{try{await api('notifications/read',{});await loadState();}catch(e){showError(e.message);}};
$('saved-plan').onchange=async()=>{
  try{const plan=state.plans.find(p=>p.id===Number($('saved-plan').value));if(plan)applyPlan(plan);else{selectedPlanId=0;renderPlans();}await search();}catch(e){showError(e.message);}
};
async function savePlan(update=false) {
  try{const path=update?'search-plans/'+selectedPlanId+'/update':'search-plans';const saved=await api(path,{name:$('plan-name').value,filters:portableFilters()});selectedPlanId=saved.plan.id;await loadState();renderPlans();await search();notify(update?'方案已更新，关联订阅同步使用新条件':'搜索方案已保存');}catch(e){showError(e.message);}
}
$('save-plan').onclick=()=>savePlan();$('update-plan').onclick=()=>savePlan(true);
$('delete-plan').onclick=async()=>{try{await api('search-plans/'+selectedPlanId+'/delete',{});selectedPlanId=0;await loadState();renderPlans();await saveSettings();notify('方案已删除；已有订阅保留原筛选条件');}catch(e){showError(e.message);}};
$('match-scope').onchange=()=>applyImmediate(['match_categories']);
for(const [id,key] of [['only-new','only_new'],['show-ignored','exclude_ignored'],['workflow-filter','workflow_status']])$(id).onchange=()=>applyImmediate([key]);
$('reset-filters').onclick=async()=>{
  $('query').value='';$('city').value='';$('rules').replaceChildren();
  $('only-new').checked=false;$('show-ignored').checked=false;
  $('workflow-filter').value='';$('rule-mode').value='all';$('sort').value='relevance';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  useCustomRules();await search();
};
function useCustomRules(){activePreset='';$('match-scope').value='all';syncPresetUI();}
$('rules').addEventListener('input',()=>{useCustomRules();updateFilterStatus();});$('rules').addEventListener('change',()=>{useCustomRules();updateFilterStatus();});
for(const id of ['query','city','rule-mode'])$(id).addEventListener('input',updateFilterStatus);
function updateFilterStatus(){
  if(!lastAppliedFilters||view!=='search'){$('filter-status').hidden=true;return;}
  const current=currentFilters();
  const pending=['query','city','rules','mode'].some(key=>JSON.stringify(current[key])!==JSON.stringify(lastAppliedFilters[key]));
  $('filter-status').hidden=!pending;
  $('filter-status').textContent='有条件尚未应用，点击“搜索本地”或“应用筛选”更新结果';
}
function cacheNoteDraft(){
  if(!detailJob)return;
  const note=$('detail-note').value,workflow_status=$('detail-workflow').value;
  const changed=note!==(detailJob.note||'')||workflow_status!==(detailJob.workflow_status||'new');
  if(changed)noteDrafts.set(String(detailJob.id),{note,workflow_status});else noteDrafts.delete(String(detailJob.id));
  $('note-draft-status').hidden=!changed;
  $('note-draft-status').textContent=changed?'草稿已暂存，关闭后再次打开可继续编辑；点击保存记录写入职位。':'';
}
$('detail-note').addEventListener('input',cacheNoteDraft);
$('detail-workflow').addEventListener('change',cacheNoteDraft);
$('job-dialog').addEventListener('cancel',cacheNoteDraft);
window.addEventListener('beforeunload',event=>{if(noteDrafts.size){event.preventDefault();event.returnValue='';}});
$('rules').addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();search();}});
$('save-job-state').onclick=async()=>{
  if(!detailJob)return;
  try{const saved=await api('jobs/'+detailJob.id+'/state',{workflow_status:$('detail-workflow').value,note:$('detail-note').value});detailJob={...detailJob,...saved.job};noteDrafts.delete(String(detailJob.id));$('note-draft-status').hidden=true;notify('处理记录已保存');if(lastAppliedFilters)await search({save:false,filtersOverride:lastAppliedFilters});}catch(e){showError(e.message);}
};
$('toggle-ignore').onclick=async()=>{
  if(!detailJob)return;
  try{await api('jobs/'+detailJob.id+'/state',{ignored:!detailJob.ignored,workflow_status:$('detail-workflow').value,note:$('detail-note').value});noteDrafts.delete(String(detailJob.id));$('job-dialog').close();if(lastAppliedFilters)await search({save:false,filtersOverride:lastAppliedFilters});notify(detailJob.ignored?'已恢复显示':'已忽略，默认搜索将隐藏此职位');}catch(e){showError(e.message);}
};
function schedulePoll() {
  clearTimeout(pollTimer);
  if(document.hidden)return;
  const active=state?.sources.some(s=>['running','waiting_login'].includes(s.status));
  pollTimer=setTimeout(poll,active?2000:30000);
}
async function poll() {
  if(polling||document.hidden)return;
  polling=true;
  try {
    const changed=await loadState();
    const draftUnchanged=JSON.stringify(readRules())===JSON.stringify(settings.rules)&&$('query').value.trim()===settings.query&&$('city').value.trim()===settings.city&&$('rule-mode').value===settings.mode;
    if(changed&&draftUnchanged&&['search','favorites'].includes(view))await search({save:false});
  } catch(e){showError(e.message);}
  finally{polling=false;schedulePoll();}
}
document.addEventListener('visibilitychange',()=>{clearTimeout(pollTimer);if(!document.hidden)poll();});
async function boot(){try{await loadState();settings=structuredClone(state.settings);const saved={...settings};delete saved.favorite;lastSavedSettings=JSON.stringify(saved);$('query').value=settings.query;$('city').value=settings.city;$('collection-keywords').value=(settings.collection_keywords||[]).join(', ');$('rule-mode').value=settings.mode;$('auto-refresh').checked=settings.auto_refresh;$('interval').value=settings.interval_minutes;activePreset=settings.preset||'';selectedPlanId=settings.active_plan_id||0;$('match-scope').value=settings.match_categories?.length?'core':'all';$('only-new').checked=!!settings.only_new;$('show-ignored').checked=settings.exclude_ignored===false;$('workflow-filter').value=settings.workflow_status||'';$('sort').value=settings.sort||'relevance';settings.rules.forEach(addRule);syncPresetUI();renderPlans();renderCompanies();renderChannels();renderSources();try{if(matchMedia('(min-width:1001px)').matches&&localStorage.getItem('job-hunter-scope-collapsed')===null&&settings.companies.length&&settings.sources.length)setScopeCollapsed(true);}catch{}await search({save:false});schedulePoll();}catch(e){showError(e.message);$('results').innerHTML='<div class="empty"><h3>工作区加载失败</h3><p>请确认本地程序仍在运行，然后刷新页面。</p></div>';}}
boot();
