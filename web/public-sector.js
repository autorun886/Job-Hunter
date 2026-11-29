'use strict';
const el=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const link=v=>{try{const u=new URL(v);return ['https:','http:'].includes(u.protocol)?u.href:'#';}catch{return '#';}};
const when=v=>v?String(v).replace('T',' ').slice(0,16):'未注明';
const statusNames={open:'已知截止前',closing:'7 天内截止',closed:'已截止',upcoming:'尚未开始',unknown:'时间待核对',notice:'后续通知'};
const taskNames={running:'更新中',success:'已完成',cancelled:'已暂停',interrupted:'上次更新中断',needs_login:'需原站认证',rate_limited:'原站限流',error:'更新异常'};
let state,rows=[],favorite=false,limit=50,sequence=0,controller,timer,submitting=false,selected=null,savingSources=false,sourceFocus='';
let sourceQueue=Promise.resolve();
const fields={'public-query':'query','public-sector':'sector','public-city':'city','public-recruitment':'recruitment_type','public-education':'education','public-registration':'status','public-regex':'regex','public-exclude':'exclude_regex','public-sort':'sort'};
const draftKey='job-hunter-public-draft-';
function error(message){el('public-error').textContent=message;el('public-error').hidden=!message;}
function toast(message){el('public-toast').textContent=message;el('public-toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>el('public-toast').hidden=true,4000);}
async function api(path='',body,signal){
 const r=await fetch('/api/public-sector'+path,body===undefined?{cache:'no-store',signal}:{method:'POST',headers:{'Content-Type':'application/json','X-Job-Hunter-Token':state.token},body:JSON.stringify(body),signal});
 const data=await r.json();if(!r.ok)throw new Error(typeof data.error==='string'?data.error:data.error?.message||'操作失败');return data;
}
function filters(){return {...Object.fromEntries(Object.entries(fields).map(([id,key])=>[key,el(id).value.trim()])),include_notices:el('public-notices').checked,include_unspecified:el('public-unknown').checked,favorite,limit};}
function persist(){try{localStorage.setItem('job-hunter-public-filters',JSON.stringify(filters()));}catch{}}
function sourceName(id){return state.sources.find(s=>s.id===id)?.name||id;}
function locationText(row){return row.location||(row.region?'发布范围：'+row.region:'');}
function bodyKind(row){return row.detail_kind==='poster'?'图片海报':'正文待补充';}
function renderState(){
 const focused=document.activeElement?.dataset.publicSource?document.activeElement.id:sourceFocus;
 const checked=new Set(state.settings.sources);
 el('public-source-list').innerHTML=state.sources.map(s=>`<div class="public-source-option"><input id="source-${esc(s.id)}" type="checkbox" data-public-source="${esc(s.id)}" ${checked.has(s.id)?'checked':''} ${savingSources?'disabled':''}><div><label for="source-${esc(s.id)}"><strong>${esc(s.name)}</strong></label><small>${esc(s.scope)} · ${s.count} 条已保存 · ${s.last_run?esc(taskNames[s.last_run.status]||s.last_run.status):'尚未更新'}</small><a href="${esc(link(s.url))}" target="_blank" rel="noopener noreferrer">打开官方入口 ↗</a></div></div>`).join('');
 el('public-tasks').innerHTML=state.sources.map(s=>{const t=s.last_run;return `<div class="public-task-row"><strong>${esc(s.name)}</strong> · ${t?esc(taskNames[t.status]||t.status):'尚未更新'}<p>${esc(s.budget)}</p>${t?`<p>${esc(t.message)} · 本轮 ${t.count} 条 · ${esc(when(t.started))}</p>`:''}</div>`;}).join('');
 const running=state.runs.filter(t=>!t.ended);
 el('public-update-status').textContent=running.length?`${running.length} 个来源正在更新，已到达的结果可立即搜索。`:state.total?`本机已保存 ${state.total} 条岗位与公告；企业职位页面的数据和设置保持独立。`:'选择来源后点击“更新所选来源”，首次更新需等待原站加载。';
 el('public-refresh').disabled=submitting||savingSources||!state.settings.sources.length||state.settings.sources.every(sid=>running.some(t=>t.source===sid));
 el('public-refresh').textContent=submitting?'正在提交…':running.length?'↻ 后台更新中':'↻ 更新所选来源';
 if(focused&&el(focused)&&!el(focused).disabled){el(focused).focus({preventScroll:true});sourceFocus='';}
}
async function loadState(){const data=await api();state=data;renderState();}
function renderResults(data,append=false){
 rows=append?[...rows,...data.records]:data.records;
 el('public-summary').textContent=`${data.total} 条匹配 · ${data.coverage.full} 条有完整正文 · ${data.coverage.deadline_known} 条有明确截止时间${favorite?' · 仅显示已关注信息':''}`;
 el('public-more').hidden=!data.has_more;
 if(!rows.length){el('public-results').innerHTML=`<div class="empty"><h3>${!state.settings.sources.length?'尚未选择来源':state.total?'这组条件暂无匹配':'先获取第一批招聘信息'}</h3><p>${!state.settings.sources.length?'勾选一个官方来源，再搜索或更新。':state.total?'可以清空关键词、放宽时间状态，或切换来源。未注明时间的信息不计入“已知截止前”。':'点击上方“更新所选来源”。已有企业职位不会出现在这里。'}</p></div>`;return;}
 el('public-results').innerHTML=rows.map(r=>`<article class="public-record"><div><div class="public-record-tags"><span class="tag">${esc(state.sectors[r.sector]||'性质待核对')}</span><span class="tag">${r.kind==='job'?'具体岗位':r.kind==='notice'?'公示 / 后续通知':'招聘公告'}</span>${r.recruitment.type!=='unspecified'?`<span class="tag">${esc(r.recruitment.type_label)}</span>`:''}${r.detail_kind!=='full'?'<span class="tag">'+esc(bodyKind(r))+'</span>':''}</div><h3><button data-open="${r.id}">${esc(r.title)}</button></h3><p>${esc([r.unit,locationText(r),r.education,r.experience].filter(Boolean).join(' · ')||'具体岗位、地区与资格条件请核对公告及附件')}</p><p>${esc(sourceName(r.source))} · 发布 ${esc(when(r.published_at))}</p></div><div class="public-record-side"><span class="${r.registration_status==='closing'?'closing':''}">${esc(statusNames[r.registration_status])}</span>${r.deadline?`<time datetime="${esc(r.deadline)}">${esc(when(r.deadline))}</time><span>报名截止</span>`:'<span>未取得明确截止时间</span>'}<button class="text-button" data-favorite="${r.id}" aria-pressed="${r.favorite}">${r.favorite?'★ 已关注':'☆ 关注'}</button></div></article>`).join('');
}
async function search(reset=true,append=false){
 if(!state)return;
 if(reset)limit=50;
 const seq=++sequence;controller?.abort();controller=new AbortController();
 el('public-search').disabled=true;error('');persist();
 try{const result=await api('/search',{...filters(),limit:50,offset:append?rows.length:0},controller.signal);if(seq===sequence)renderResults(result,append);}
 catch(e){if(e.name!=='AbortError')error(e.message);}
 finally{if(seq===sequence)el('public-search').disabled=false;}
}
function schedule(){clearTimeout(timer);if(!document.hidden)timer=setTimeout(poll,state?.runs.some(t=>!t.ended)?3000:30000);}
async function poll(){try{if(!savingSources){const running=state.runs.some(t=>!t.ended);await loadState();if(running)await search(false);}}catch(e){error(e.message);}finally{schedule();}}
async function favoriteRow(row){await api('/records/'+row.id+'/state',{favorite:!row.favorite});row.favorite=!row.favorite;if(selected?.id===row.id)el('public-detail-favorite').textContent=row.favorite?'★ 已关注':'☆ 关注这条信息';await search(false);}
function openDetail(id){
 selected=rows.find(r=>r.id===id);if(!selected)return;
 const r=selected;
 el('public-detail-title').textContent=r.title;el('public-detail-source').textContent=sourceName(r.source);
 el('public-detail-meta').textContent=[state.sectors[r.sector],r.kind==='job'?'具体岗位':'公告，岗位表未拆分',r.unit,locationText(r),r.education,r.recruitment.type!=='unspecified'?r.recruitment.type_label:''].filter(Boolean).join(' · ');
 el('public-original').href=link(r.url);
 el('public-deadline-evidence').textContent=`${statusNames[r.registration_status]}${r.deadline?' · 截止 '+when(r.deadline):' · 请以原公告为准'}\n${r.deadline_evidence||'尚未取得明确报名截止时间。'}${r.registration_start?'\n报名开始：'+when(r.registration_start):''}`;
 el('public-detail-body').textContent=(r.detail_kind==='poster'?'本公告主要以图片海报发布。请打开下方的原站海报或前往原站核对岗位与报名要求。\n\n':'')+(r.description|| (r.detail_kind==='poster'?'':'本轮已保存标题与原始链接，尚未取得正文。请到原站阅读完整公告和附件，再核对报名资格。'));
 el('public-attachment-list').innerHTML=(r.attachments||[]).map(a=>`<li><a href="${esc(link(a.url))}" target="_blank" rel="noopener noreferrer">${esc(a.name)} ↗</a></li>`).join('');
 el('public-attachments').hidden=!r.attachments?.length;
 el('public-detail-favorite').textContent=r.favorite?'★ 已关注':'☆ 关注这条信息';
 const draft=sessionStorage.getItem(draftKey+r.id);el('public-note').value=draft??r.note;
 el('public-note-status').textContent=draft!==null&&draft!==r.note?'已恢复未保存草稿；点击保存写入本机。':'';
 el('public-detail-observed').textContent=`首次发现：${when(r.first_seen)} · 最近观察：${when(r.last_seen)}。${r.sector_evidence||''}；招聘状态以原站为准。`;
 el('public-detail').showModal();
}
el('public-search-form').addEventListener('submit',e=>{e.preventDefault();search();});
Object.keys(fields).filter(id=>el(id).tagName==='SELECT').forEach(id=>el(id).addEventListener('change',()=>search()));
['public-notices','public-unknown'].forEach(id=>el(id).addEventListener('change',()=>search()));
el('public-source-list').addEventListener('change',e=>{
 if(!e.target.dataset.publicSource)return;
 sourceFocus=e.target.id;
 const ids=[...el('public-source-list').querySelectorAll('input:checked')].map(n=>n.dataset.publicSource);
 savingSources=true;state.settings.sources=ids;renderState();
 sourceQueue=sourceQueue.catch(()=>{}).then(async()=>{try{await api('/settings',{sources:ids});await loadState();await search();}catch(err){error(err.message);await loadState();}finally{savingSources=false;renderState();schedule();}});
});
el('public-refresh').onclick=async()=>{submitting=true;renderState();try{await sourceQueue;await api('/collections',{sources:state.settings.sources});await loadState();toast('已在后台开始更新，可继续搜索本地信息。');}catch(e){error(e.message);}finally{submitting=false;renderState();schedule();}};
function sourcePanel(open){el('public-source-options').hidden=!open;el('public-toggle-sources').setAttribute('aria-expanded',String(open));el('public-toggle-sources').textContent=open?'收起来源':'展开来源';}
el('public-toggle-sources').onclick=()=>{const open=el('public-source-options').hidden;sourcePanel(open);localStorage.setItem('job-hunter-public-sources-open',String(open));};
el('public-reset').onclick=()=>{el('public-search-form').reset();el('public-sort').value='recent';search();};
function tab(value){favorite=value;el('public-all').setAttribute('aria-pressed',String(!value));el('public-favorites').setAttribute('aria-pressed',String(value));el('public-all').classList.toggle('active',!value);el('public-favorites').classList.toggle('active',value);search();}
el('public-all').onclick=()=>tab(false);el('public-favorites').onclick=()=>tab(true);
el('public-more').onclick=()=>search(false,true);
el('public-results').onclick=async e=>{const open=e.target.closest('[data-open]'),fav=e.target.closest('[data-favorite]');try{if(open)openDetail(open.dataset.open);if(fav){fav.disabled=true;await favoriteRow(rows.find(r=>r.id===fav.dataset.favorite));}}catch(err){error(err.message);}finally{if(fav)fav.disabled=false;}};
el('public-close').onclick=()=>el('public-detail').close();
el('public-detail-favorite').onclick=async()=>{el('public-detail-favorite').disabled=true;try{await favoriteRow(selected);}catch(e){error(e.message);}finally{el('public-detail-favorite').disabled=false;}};
el('public-note').oninput=()=>{if(selected){sessionStorage.setItem(draftKey+selected.id,el('public-note').value);el('public-note-status').textContent='草稿已暂存，点击保存写入本机。';}};
el('public-save-note').onclick=async()=>{if(!selected)return;el('public-save-note').disabled=true;try{await api('/records/'+selected.id+'/state',{note:el('public-note').value});selected.note=el('public-note').value;sessionStorage.removeItem(draftKey+selected.id);el('public-note-status').textContent='备注已保存';toast('备注已保存');await search(false);}catch(e){el('public-note-status').textContent=e.message;}finally{el('public-save-note').disabled=false;}};
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(timer);else poll();});
(async()=>{try{const saved=JSON.parse(localStorage.getItem('job-hunter-public-filters')||'{}');for(const [id,key] of Object.entries(fields))if(typeof saved[key]==='string')el(id).value=saved[key];if(typeof saved.include_notices==='boolean')el('public-notices').checked=saved.include_notices;if(typeof saved.include_unspecified==='boolean')el('public-unknown').checked=saved.include_unspecified;}catch{}try{await loadState();const open=localStorage.getItem('job-hunter-public-sources-open');sourcePanel(open===null?!(state.total&&matchMedia('(max-width:650px)').matches):open==='true');await search();schedule();}catch(e){error(e.message);}})();
