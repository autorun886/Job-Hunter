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
let detailSequence=0, detailHistory=[];
let companyCategory='all', expandedSelected=false;
const companyMedia=matchMedia('(max-width:650px)');
companyMedia.addEventListener('change',()=>{if(state)renderCompanies();});
const industryNames=['AI 与大模型','互联网大厂','电商与生活','游戏','内容与媒体','金融科技','云与企业服务','手机与硬件','汽车与机器人','教育与服务'];
const noteDrafts=new Map();
// City suggestions are local and optional; arbitrary location text remains supported.
const locationGroups={
  "北京":["北京"],
  "天津":["天津"],
  "上海":["上海"],
  "重庆":["重庆"],
  "河北":["石家庄","唐山","秦皇岛","邯郸","邢台","保定","张家口","承德","沧州","廊坊","衡水"],
  "山西":["太原","大同","阳泉","长治","晋城","朔州","晋中","运城","忻州","临汾","吕梁"],
  "内蒙古":["呼和浩特","包头","乌海","赤峰","通辽","鄂尔多斯","呼伦贝尔","巴彦淖尔","乌兰察布","兴安盟","锡林郭勒盟","阿拉善盟"],
  "辽宁":["沈阳","大连","鞍山","抚顺","本溪","丹东","锦州","营口","阜新","辽阳","盘锦","铁岭","朝阳","葫芦岛"],
  "吉林":["长春","吉林","四平","辽源","通化","白山","松原","白城","延边"],
  "黑龙江":["哈尔滨","齐齐哈尔","鸡西","鹤岗","双鸭山","大庆","伊春","佳木斯","七台河","牡丹江","黑河","绥化","大兴安岭"],
  "江苏":["南京","无锡","徐州","常州","苏州","南通","连云港","淮安","盐城","扬州","镇江","泰州","宿迁"],
  "浙江":["杭州","宁波","温州","嘉兴","湖州","绍兴","金华","衢州","舟山","台州","丽水"],
  "安徽":["合肥","芜湖","蚌埠","淮南","马鞍山","淮北","铜陵","安庆","黄山","滁州","阜阳","宿州","六安","亳州","池州","宣城"],
  "福建":["福州","厦门","莆田","三明","泉州","漳州","南平","龙岩","宁德"],
  "江西":["南昌","景德镇","萍乡","九江","新余","鹰潭","赣州","吉安","宜春","抚州","上饶"],
  "山东":["济南","青岛","淄博","枣庄","东营","烟台","潍坊","济宁","泰安","威海","日照","临沂","德州","聊城","滨州","菏泽"],
  "河南":["郑州","开封","洛阳","平顶山","安阳","鹤壁","新乡","焦作","濮阳","许昌","漯河","三门峡","南阳","商丘","信阳","周口","驻马店","济源"],
  "湖北":["武汉","黄石","十堰","宜昌","襄阳","鄂州","荆门","孝感","荆州","黄冈","咸宁","随州","恩施","仙桃","潜江","天门","神农架"],
  "湖南":["长沙","株洲","湘潭","衡阳","邵阳","岳阳","常德","张家界","益阳","郴州","永州","怀化","娄底","湘西"],
  "广东":["广州","深圳","珠海","汕头","佛山","韶关","河源","梅州","惠州","汕尾","东莞","中山","江门","阳江","湛江","茂名","肇庆","清远","潮州","揭阳","云浮"],
  "广西":["南宁","柳州","桂林","梧州","北海","防城港","钦州","贵港","玉林","百色","贺州","河池","来宾","崇左"],
  "海南":["海口","三亚","三沙","儋州","五指山","琼海","文昌","万宁","东方","定安","屯昌","澄迈","临高","白沙","昌江","乐东","陵水","保亭","琼中"],
  "四川":["成都","自贡","攀枝花","泸州","德阳","绵阳","广元","遂宁","内江","乐山","南充","眉山","宜宾","广安","达州","雅安","巴中","资阳","阿坝","甘孜","凉山"],
  "贵州":["贵阳","六盘水","遵义","安顺","毕节","铜仁","黔西南","黔东南","黔南"],
  "云南":["昆明","曲靖","玉溪","保山","昭通","丽江","普洱","临沧","楚雄","红河","文山","西双版纳","大理","德宏","怒江","迪庆"],
  "西藏":["拉萨","日喀则","昌都","林芝","山南","那曲","阿里"],
  "陕西":["西安","铜川","宝鸡","咸阳","渭南","延安","汉中","榆林","安康","商洛"],
  "甘肃":["兰州","嘉峪关","金昌","白银","天水","武威","张掖","平凉","酒泉","庆阳","定西","陇南","临夏","甘南"],
  "青海":["西宁","海东","海北","黄南","海南藏族自治州","果洛","玉树","海西"],
  "宁夏":["银川","石嘴山","吴忠","固原","中卫"],
  "新疆":["乌鲁木齐","克拉玛依","吐鲁番","哈密","昌吉","博尔塔拉","巴音郭楞","阿克苏","克孜勒苏","喀什","和田","伊犁","塔城","阿勒泰","石河子","阿拉尔","图木舒克","五家渠","北屯","铁门关","双河","可克达拉","昆玉","胡杨河","新星","白杨"],
  "香港":["香港"],
  "澳门":["澳门"],
  "台湾":["台北","新北","桃园","台中","台南","高雄","基隆","新竹","嘉义","宜兰","苗栗","彰化","南投","云林","屏东","台东","花莲","澎湖","金门","连江"],
  "海外与远程":["远程","新加坡","东京","大阪","首尔","伦敦","巴黎","柏林","都柏林","阿姆斯特丹","纽约","西雅图","旧金山","洛杉矶","波士顿","奥斯汀","多伦多","温哥华","悉尼","墨尔本","迪拜","班加罗尔","雅加达","吉隆坡","曼谷","胡志明市","河内","马尼拉","圣保罗","墨西哥城"],
};
const workflowLabels={new:'未处理',researching:'待研究',applied:'已投递',interviewing:'面试中',closed:'已结束'};

function notify(message) {
  $('toast').textContent = message; $('toast').hidden = false;
  clearTimeout(notify.timer); notify.timer = setTimeout(() => $('toast').hidden = true, 4200);
}
const popularLocations=['北京','上海','深圳','广州','杭州','成都','武汉','南京','苏州','西安','长沙','重庆','天津','合肥','厦门','远程'];
let locationRegion='常用城市',locationDraft=new Set();
const splitLocations=value=>value.split(/[,，、;；\s]+/).map(s=>s.trim()).filter(Boolean);
$('city-options').innerHTML=[...new Set([...popularLocations,...Object.values(locationGroups).flat()])].map(city=>`<option value="${escapeHTML(city)}"></option>`).join('');
function renderLocations(){
  const query=$('location-search').value.trim().toLocaleLowerCase();
  $('location-regions').innerHTML=['常用城市',...Object.keys(locationGroups)].map(region=>`<button type="button" class="location-region" data-location-region="${escapeHTML(region)}" aria-pressed="${!query&&region===locationRegion}">${escapeHTML(region)}</button>`).join('');
  const groups=query?Object.entries(locationGroups).map(([region,cities])=>[region,cities.filter(city=>(city+' '+region).toLocaleLowerCase().includes(query))]).filter(([,cities])=>cities.length):[[locationRegion,locationRegion==='常用城市'?popularLocations:locationGroups[locationRegion]]];
  $('location-cities').innerHTML=groups.length?groups.map(([region,cities])=>`<section class="location-city-group"><h3>${escapeHTML(region)}</h3><div>${cities.map(city=>`<button type="button" class="location-option" data-location="${escapeHTML(city)}" aria-pressed="${locationDraft.has(city)}">${escapeHTML(city)}</button>`).join('')}</div></section>`).join(''):'<p class="muted">没有找到该地点，可关闭后在工作地点输入框直接填写。</p>';
  $('location-selected').innerHTML=locationDraft.size?[...locationDraft].map(city=>`<button class="selected-company" type="button" data-location="${escapeHTML(city)}" aria-label="移除地点 ${escapeHTML(city)}">${escapeHTML(city)} <span aria-hidden="true">×</span></button>`).join(''):'<span class="muted">当前不限地点</span>';
  $('location-count').textContent=locationDraft.size?`已选 ${locationDraft.size} 个地点`:'不限工作地点';
}
$('choose-city').onclick=()=>{
  locationDraft=new Set(splitLocations($('city').value));locationRegion='常用城市';$('location-search').value='';
  renderLocations();$('location-dialog').showModal();$('location-search').focus();
};
$('close-locations').onclick=()=>$('location-dialog').close();
$('location-search').oninput=renderLocations;
$('clear-locations').onclick=()=>{locationDraft.clear();renderLocations();};
$('location-dialog').addEventListener('click',event=>{
  const region=event.target.closest('[data-location-region]');
  if(region){locationRegion=region.dataset.locationRegion;$('location-search').value='';renderLocations();$('location-cities').scrollTop=0;[...$('location-regions').children].find(button=>button.dataset.locationRegion===locationRegion)?.focus();return;}
  const button=event.target.closest('[data-location]');
  if(!button)return;
  const city=button.dataset.location;
  if(locationDraft.has(city))locationDraft.delete(city);else locationDraft.add(city);
  // Update selection without replacing the focused city button.
  $('location-dialog').querySelectorAll('[data-location]').forEach(el=>{if(el.hasAttribute('aria-pressed'))el.setAttribute('aria-pressed',String(locationDraft.has(el.dataset.location)));});
  const focusSelected=button.closest('#location-selected');
  const selection=$('location-selected');
  selection.innerHTML=locationDraft.size?[...locationDraft].map(value=>`<button class="selected-company" type="button" data-location="${escapeHTML(value)}" aria-label="移除地点 ${escapeHTML(value)}">${escapeHTML(value)} <span aria-hidden="true">×</span></button>`).join(''):'<span class="muted">当前不限地点</span>';
  $('location-count').textContent=locationDraft.size?`已选 ${locationDraft.size} 个地点`:'不限工作地点';
  if(focusSelected)(selection.querySelector('button')||$('clear-locations')).focus();
});
$('apply-locations').onclick=async()=>{
  const value=[...locationDraft].join('、');
  if(value.length>500)return notify('地点选择过多，请减少后再应用');
  $('city').value=value;$('location-dialog').close();await applyImmediate(['city']);
};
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
function companyWebsites(company){return state.company_sources?.[company]||state.sources.filter(s=>s.adapter&&s.companies.includes(company)).map(s=>s.id);}
function syncSources(){
  if(settings.source_mode!=='auto')return;
  const wanted=new Set(settings.companies.flatMap(companyWebsites));
  if(settings.companies.length)(settings.platform_sources||[]).forEach(id=>wanted.add(id));
  settings.sources=state.sources.filter(s=>s.adapter&&wanted.has(s.id)&&!(settings.disabled_sources||[]).includes(s.id)).map(s=>s.id);
}
function currentFilters() {
  if(view==='favorites')return {...settings,companies:[...new Set(state.groups.flatMap(g=>g.companies))],sources:state.sources.map(s=>s.id),source_mode:'manual',education:'',experience:'',include_unspecified:false,recruitment_type:'',recruitment_season:'',query:$('favorites-query').value.trim(),city:'',rules:[],preset:'',match_categories:[],mode:'all',favorite:true,only_new:false,exclude_ignored:false,workflow_status:'',sort:$('favorites-sort').value,query_mode:'literal',since:''};
  syncSources();
  return {...settings,query:$('query').value.trim(),city:$('city').value.trim(),recruitment_type:$('recruitment-type').value,recruitment_season:$('recruitment-season').value,education:$('education').value,experience:$('experience').value,include_unspecified:$('include-unspecified').checked,rules:readRules(),mode:$('rule-mode').value,collection_keywords:$('collection-keywords').value.split(/[,，\n]/).map(s=>s.trim()).filter(Boolean),favorite:false,preset:activePreset,match_categories:activePreset==='reverse'&&$('match-scope').value==='core'?['direct_title','technical_description']:[],only_new:$('only-new').checked,exclude_ignored:!$('show-ignored').checked,workflow_status:$('workflow-filter').value,sort:$('sort').value,active_plan_id:selectedPlanId};
}
function portableFilters(all=currentFilters()) {
  const keys=['companies','sources','source_mode','disabled_sources','platform_sources','education','experience','include_unspecified','recruitment_type','recruitment_season','query','city','rules','mode','favorite','preset','match_categories','only_new','exclude_ignored','workflow_status','sort','query_mode','since','collection_keywords'];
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
  $('preset-label').hidden=selected==='preset-all';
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
function visibleCompanies(category=companyCategory){
  const all=[...new Set(state.groups.flatMap(g=>g.companies))];
  const base=category==='selected'?settings.companies:category==='all'?all:state.groups[Number(category)]?.companies||[];
  const query=$('company-search').value.trim().toLowerCase();
  const sourceNames=new Map(state.sources.map(s=>[s.id,(s.name+' '+s.id).toLowerCase()]));
  return base.filter(c=>(c.toLowerCase().includes(query)||companyWebsites(c).some(id=>sourceNames.get(id)?.includes(query)))&&($('show-unavailable').checked||companyWebsites(c).length||category==='selected'));
}
function renderCompanies() {
  const focused=document.activeElement;
  const focusCompany=focused?.dataset.company;
  const focusArea=focused?.closest('#selected-companies')?'selected-companies':'company-groups';
  const focusCategory=focused?.dataset.category;
  const query=$('company-search').value.trim();
  const unavailableCount=settings.companies.filter(c=>!companyWebsites(c).length).length;
  $('selected-count').textContent=`已选 ${settings.companies.length} 家${unavailableCount?` · ${unavailableCount} 家待接入`:''}`;
  const selectedLimit=companyMedia.matches?4:8;
  const selected=expandedSelected?settings.companies:settings.companies.slice(0,selectedLimit);
  $('selected-companies').innerHTML=settings.companies.length?selected.map(c=>`<button class="selected-company" data-company="${escapeHTML(c)}" aria-label="移除意向公司 ${escapeHTML(c)}">${escapeHTML(c)} <span aria-hidden="true">×</span></button>`).join('')+(settings.companies.length>selectedLimit?`<button class="text-button" id="show-all-selected" aria-expanded="${expandedSelected}">${expandedSelected?'收起':`还有 ${settings.companies.length-selectedLimit} 家 ↓`}</button>`:''):'<p class="company-selection-empty">选择意向公司，对应招聘官网会自动关联。</p>';
  $('show-unavailable').closest('label').hidden=companyCategory==='selected';
  const categories=[['all','全部公司'],['selected','已选公司'],...state.groups.map((g,i)=>[String(i),industryNames[i]||g.name])];
  $('company-categories').innerHTML=categories.map(([key,name])=>`<button class="company-category" data-category="${key}" aria-pressed="${companyCategory===key}">${escapeHTML(name)}<span>${visibleCompanies(key).length}</span></button>`).join('');
  const companies=visibleCompanies();
  $('company-list-caption').textContent=(query?`“${query}”的搜索结果`:categories.find(([key])=>key===companyCategory)?.[1]||'全部公司')+` · ${companies.length} 家`;
  $('select-category').hidden=!companies.length;
  const allSelected=companies.length&&companies.every(c=>settings.companies.includes(c));
  $('select-category').textContent=query?(allSelected?'取消搜索结果':'全选搜索结果'):(allSelected?'清空该分类':'全选该分类');
  $('company-groups').innerHTML=companies.length?companies.map(c=>{
    const count=companyWebsites(c).length, selected=settings.companies.includes(c);
    return `<button class="company-option ${count?'':'company-unavailable'}" data-company="${escapeHTML(c)}" aria-pressed="${selected}"><span class="company-option-check" aria-hidden="true">${selected?'✓':''}</span><span class="company-option-copy"><strong>${escapeHTML(c)}</strong><small>${count?`${count} 个招聘入口`:'官网待接入'}</small></span></button>`;
  }).join(''):'<div class="company-list-empty">'+(companyCategory==='selected'?'还没有选择意向公司。':'没有符合条件的公司，试试其他名称或分类。')+'</div>';
  if(focusCompany){const matches=[...$(focusArea).querySelectorAll('[data-company]')];(matches.find(b=>b.dataset.company===focusCompany)||$('company-groups').querySelector(`[data-company="${CSS.escape(focusCompany)}"]`)||$('company-search')).focus({preventScroll:true});}
  if(focusCategory!==undefined)$('company-categories').querySelector(`[data-category="${focusCategory}"]`)?.focus({preventScroll:true});
  renderScopeSummary();
}
function renderChannels() {
  syncSources();
  const websites=state.sources.filter(s=>settings.sources.includes(s.id)&&s.companies.length);
  const unavailable=settings.companies.filter(c=>!companyWebsites(c).length);
  $('company-source-status').innerHTML=!settings.companies.length?'选择公司后，会自动关联可用官网。':unavailable.length?`${escapeHTML(unavailable.slice(0,2).join('、'))}${unavailable.length>2?`等 ${unavailable.length} 家`:''}官网待接入。<button class="text-button" data-view="sources">连接招聘平台补充 ↗</button>`:`已自动关联 ${websites.length} 个官网。<button class="text-button" data-view="sources">查看网站与账号 ↗</button>`;
  renderScopeSummary();
}
function renderScopeSummary() {
  const companies=settings.companies;

  $('scope-summary').textContent=companies.length?`已关联 ${settings.sources.length} 个招聘网站`:'从下方分类中添加意向公司';
}
function setScopeCollapsed(collapsed) {
  $('scope-options').hidden=collapsed;
  $('scope-summary').hidden=!collapsed;
  $('toggle-scope').setAttribute('aria-expanded',String(!collapsed));
  $('toggle-scope').textContent=collapsed?'调整意向公司 ↓':'收起公司列表 ↑';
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
  row.innerHTML = `<div class="rule-head"><select data-kind aria-label="条件方式"><option value="include">包含任一词</option><option value="exclude">排除这些词</option></select><select data-field aria-label="查找位置">${Object.entries(labels).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select><button class="rule-remove" aria-label="删除条件">×</button></div><input form="search-form" data-terms aria-label="条件关键词" placeholder="输入关键词，多个词用逗号分隔"><p class="template-condition" hidden>方案内置条件；输入关键词可替换</p>`;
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
function renderActiveFilters(){
  const applied=discoveryApplied;
  if(view!=='search'||!applied){$('active-filters').hidden=true;return;}
  const items=[];
  for(const [key,id,label] of [['recruitment_type','recruitment-type','类型'],['recruitment_season','recruitment-season','批次'],['education','education','学历'],['experience','experience','经验']]){
    if(applied[key]){const option=[...$(id).options].find(o=>o.value===applied[key]);items.push([key,`${label}：${option?.textContent||applied[key]}`]);}
  }
  if(applied.city)items.push(['city','地点：'+applied.city]);
  if(applied.query)items.push(['query','关键词：'+applied.query]);
  if(applied.preset==='reverse')items.push(['direction','逆向岗位']);
  else if(applied.rules?.length)items.push(['direction',`岗位关键词 ${applied.rules.length} 项`]);
  $('active-filters').hidden=!items.length;
  $('active-filters').innerHTML='<span>已应用</span>'+items.map(([key,label])=>`<button class="applied-filter" data-clear-filter="${key}" aria-label="移除${escapeHTML(label)}">${escapeHTML(label)} <span aria-hidden="true">×</span></button>`).join('');
}
async function clearAppliedFilter(key){
  if(key==='direction'){$('rules').replaceChildren();useCustomRules();return applyImmediate(['rules','preset','match_categories']);}
  const ids={recruitment_type:'recruitment-type',recruitment_season:'recruitment-season',education:'education',experience:'experience',city:'city',query:'query'};
  if(!ids[key])return;$(ids[key]).value='';return applyImmediate([key]);
}
function renderResults() {
  renderCoverage();renderActiveFilters();
  let jobs = rejected ? [...result.rejected,...(result.category_excluded||[])] : result.jobs;
  if ((view==='favorites'?$('favorites-sort'):$('sort')).value==='company') jobs=[...jobs].sort((a,b)=>a.company.localeCompare(b.company,'zh-CN'));
  $('result-count').textContent=jobs.length;
  $('result-summary').textContent = `${rejected?'被排除':'匹配'} ${jobs.length} 个职位${result.rejected.length+(result.category_excluded_count||0)?` · 已排除 ${result.rejected.length+(result.category_excluded_count||0)} 个`:''}`;
  if(!rejected&&lastAppliedFilters?.sort==='relevance')$('result-summary').textContent+=' · 关键词优先排序';
  $('query-hint').textContent=result.query_hint||'';
  if (view!=='favorites'&&(!settings.companies.length || !settings.sources.length)) {
    $('results').innerHTML=settings.companies.length?'<div class="empty"><h3>这组公司暂时没有可用网站</h3><p>可以换一家已接入的公司，或连接招聘平台补充职位。已暂停的网站也可在账号页恢复。</p><button class="outline" data-view="sources">查看网站与账号</button></div>':'<div class="empty"><h3>先设置意向公司</h3><p>点击“调整意向公司”，按行业分类选择，官网会自动关联。</p><button class="outline" id="choose-companies">选择公司</button></div>'; return;
  }
  if (!jobs.length && view==='favorites') {
    $('results').innerHTML='<div class="empty"><h3>'+($('favorites-query').value?'收藏中没有匹配结果':'还没有收藏职位')+'</h3><p>收藏独立于发现页的公司与求职条件。</p><button class="outline" data-view="search">去发现职位</button></div>';return;
  }
  if (!jobs.length) {
    const count=result.coverage?.scope_count||0;
    const active=state.sources.some(s=>settings.sources.includes(s.id)&&s.status==='running');
    const failed=state.sources.some(s=>settings.sources.includes(s.id)&&['error','needs_login'].includes(s.status));
    const heading=!count?(active?'正在获取最新职位':failed?'采集尚未成功，暂无可搜索数据':'当前范围还没有采集数据'):result.total&&!rejected?'候选职位被条件排除':'本地筛选暂未命中';
    const hint=!count?'点击“获取最新职位”开始更新，或到官网搜索当前关键词。':'试试放宽工作地点、学历或经验要求，也可以重置筛选。';
    $('results').innerHTML=`<div class="empty"><div class="empty-symbol">⌕</div><h3>${heading}</h3><p>${hint}</p><div class="empty-actions">${$('query').value?'<button id="clear-query" class="outline">清空关键词</button>':''}${readRules().length?'<button id="clear-rules" class="outline">清空筛选条件</button>':''}<button class="outline" data-view="sources">查看网站与更新状态 ↗</button></div></div>`;return;
  }
  $('results').innerHTML=jobs.slice(0,visibleLimit).map(j=>`<article class="job-row ${j.seen_at?'':'job-unread'}"><div class="company-initial" aria-hidden="true">${escapeHTML(j.company.slice(0,2))}</div><div class="job-body"><div class="job-top"><button class="job-title" data-job="${j.id}">${escapeHTML(j.title)}</button><span class="salary">${escapeHTML(j.salary||'薪资未公开')}</span></div><div class="job-meta"><span>${escapeHTML(j.company)}</span><span>${escapeHTML(j.location||'地点见原站')}</span><span>${escapeHTML(j.education_requirement?.label||'未注明学历')}</span><span>${escapeHTML(j.experience_requirement?.label||'未注明经验')}</span></div><div class="job-tags">${j.recruitment?.type&&j.recruitment.type!=='unspecified'?`<span class="tag">${escapeHTML(j.recruitment.type_label)}</span>`:''}${j.recruitment?.season&&j.recruitment.season!=='unspecified'?`<span class="tag">${escapeHTML(j.recruitment.season_label)}</span>`:''}${j.match_reason?`<span class="tag match-badge">${escapeHTML(j.match_reason)}</span>`:''}${j.workflow_status&&j.workflow_status!=='new'?`<span class="tag">${escapeHTML(workflowLabels[j.workflow_status])}</span>`:''}<span class="tag">${escapeHTML(sourceName(j.source))}</span>${j.department?`<span class="tag">${escapeHTML(j.department)}</span>`:''}${j.evidence.filter(e=>e.matched).slice(0,2).map(e=>`<span class="tag">${e.kind==='exclude'?'排除':'命中'} ${escapeHTML(labels[e.field]||'方案条件')}</span>`).join('')}</div><div class="job-bottom"><span>发现于 ${date(j.first_seen)}</span><button class="favorite" data-favorite="${j.id}" aria-pressed="${!!j.favorite}" aria-label="${j.favorite?'取消收藏':'收藏'}${escapeHTML(j.title)}">${j.favorite?'★':'☆'}</button></div></div></article>`).join('') + (jobs.length>visibleLimit ? `<button id="load-more" class="outline full">加载更多（已显示 ${visibleLimit} / ${jobs.length}）</button>` : '');
}
function renderCoverage() {
  if(!state||!settings)return;
  const sources=state.sources.filter(s=>settings.sources.includes(s.id));
  const uncovered=settings.companies.filter(c=>!sources.some(s=>companyWebsites(c).includes(s.id)||!s.companies.length));
  const count=result.coverage?.scope_count??0;
  const expanded=$('coverage').querySelector('details')?.open||false;
  $('coverage').innerHTML=`<details ${expanded?'open':''}><summary>本地 ${count} 个职位 · ${sources.length} 个网站${sources.some(s=>s.status==='running')?' · 采集中':sources.some(s=>['error','needs_login'].includes(s.status))?' · 有网站需处理':''}</summary><div class="coverage-details">${sources.map(s=>`<p><span class="status ${s.status}">${escapeHTML(s.name)} · ${s.adapter?statuses[s.status]:'待接入'}</span> ${escapeHTML(s.message||'尚未完成首轮采集')}</p>`).join('')}${uncovered.length?`<p>所选 ${uncovered.length} 家公司尚无可用招聘网站：${escapeHTML(uncovered.slice(0,5).join('、'))}${uncovered.length>5?'等':''}。</p>`:''}${result.coverage?.missing_description?`<p>${result.coverage.missing_description} 条职位缺少描述，描述规则可能漏掉这些职位。</p>`:''}</div></details>`;
}
async function search({save=true,filtersOverride=null}={}) {
  const sequence=++searchSequence;
  searchController?.abort();
  const controller=searchController=new AbortController();
  showError('');
  $('search-submit').disabled=true;$('search-submit').textContent='搜索中…';
  $('save-plan').disabled=true;$('update-plan').disabled=true;$('subscribe').disabled=true;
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
  finally{if(sequence===searchSequence){$('search-submit').disabled=false;$('search-submit').textContent='搜索职位';$('save-plan').disabled=false;$('update-plan').disabled=!selectedPlanId;$('subscribe').disabled=false;$('results').setAttribute('aria-busy','false');}}
}
async function applyImmediate(keys) {
  const current=currentFilters();
  const base=structuredClone(view==='favorites'?current:(discoveryApplied||current));
  for(const key of keys)base[key]=structuredClone(current[key]);
  // Keep manual keyword/template edits as drafts until explicit submission.
  return search({filtersOverride:base});
}
function renderSources() {
  const renderSource=s=>{
    const platform=!s.companies.length, paused=(settings.disabled_sources||[]).includes(s.id);
    const enabled=platform?(settings.platform_sources||[]).includes(s.id):!paused;
    return `<article class="source-row"><div class="source-info"><h3>${escapeHTML(s.name)}<span class="status ${s.status}">${s.adapter?statuses[s.status]:'待接入'}</span></h3><p class="muted">${s.login?'账号会话 · '+(s.session_saved?'已加密保存':'尚未登录'):'公开招聘官网 · 选择公司后自动关联'} · 已保存 ${s.count} 个职位</p><p class="muted">${escapeHTML(s.message||(!s.adapter?'该网站正在等待接入。':platform?'连接账号后，可补充所选公司的职位。':paused?'已暂停使用此官网。':'在发现职位中选择对应公司即可使用。'))}</p><a href="${safeLink(s.url)}" target="_blank" rel="noopener noreferrer">打开网站 ↗</a></div><div class="source-actions"><button class="outline" data-source="${s.id}" aria-pressed="${enabled}" ${s.adapter?'':'disabled'}>${!s.adapter?'待接入':platform?(enabled?'停用平台':'使用平台'):(paused?'恢复使用':'暂停网站')}</button>${s.login&&s.adapter?`<button class="outline" data-action="${s.status==='waiting_login'?'complete':'login'}" data-id="${s.id}">${s.status==='waiting_login'?'完成登录':s.session_saved?'重新登录':'连接账号'}</button>`:''}${s.session_saved||s.status==='waiting_login'?`<button class="outline" data-action="disconnect" data-id="${s.id}">断开连接</button>`:''}<button class="outline" data-action="refresh" data-id="${s.id}" ${!s.adapter||!settings.sources.includes(s.id)||['running','waiting_login','needs_login'].includes(s.status)?'disabled':''}>更新职位</button></div></article>`;
  };
  const groups=[
    {id:'login',title:'需要登录的平台',description:'首次使用请连接账号；登录状态会保存在本机，失效后可重新登录。',sources:state.sources.filter(s=>s.login)},
    {id:'official',title:'官方招聘网站',description:'无需连接账号，选择意向公司后自动关联对应官网。',sources:state.sources.filter(s=>!s.login)},
  ];
  $('source-list').innerHTML=groups.filter(group=>group.sources.length).map(group=>`<section class="source-group" aria-labelledby="source-group-${group.id}"><div class="source-group-heading"><h2 id="source-group-${group.id}">${group.title}<span>${group.sources.length} 个网站</span></h2><p class="muted">${group.description}</p></div>${group.sources.map(renderSource).join('')}</section>`).join('');renderTaskRuns();
}
function renderSubscriptions() {
  $('subscription-list').innerHTML=state.subscriptions.length?state.subscriptions.map(s=>`<div class="activity-row"><div><strong>${escapeHTML(s.name)}</strong><p>创建于 ${date(s.created)} · 采集时检查新增职位</p></div><button class="text-button" data-delete-sub="${s.id}">删除订阅</button></div>`).join(''):'<div class="empty"><h3>把一组规则保存下来</h3><p>在“发现职位”中选择公司、地点、学历和经验，然后订阅这组条件。提醒从订阅创建之后开始。</p><button class="outline" data-view="search">设置求职条件</button></div>';
  $('notification-list').innerHTML=state.notifications.length?state.notifications.map(n=>`<div class="activity-row ${n.seen?'':'notification-unread'}"><div><button class="job-title" data-job="${n.job}">${escapeHTML(n.title)}</button><p>${escapeHTML(n.company)} · ${escapeHTML(n.name)}</p></div><span class="muted">${date(n.created)}</span></div>`).join(''):'<p class="muted">尚无新职位提醒。程序运行并发现匹配职位后，会在这里显示。</p>';
  const count=state.notifications.filter(n=>!n.seen).length;$('unread').textContent=count||'';
}
function renderPlans() {
  const plans=state.plans||[];
  if(selectedPlanId&&!plans.some(p=>p.id===selectedPlanId))selectedPlanId=0;
  $('saved-plan').innerHTML='<option value="">当前搜索（未套用方案）</option>'+plans.map(p=>`<option value="${p.id}">${escapeHTML(p.name)}</option>`).join('');
  $('saved-plan').value=selectedPlanId||'';
  $('update-plan').disabled=!selectedPlanId;$('delete-plan').disabled=!selectedPlanId;
  if(selectedPlanId&&!$('plan-name').value)$('plan-name').value=plans.find(p=>p.id===selectedPlanId).name;
}
function renderTaskRuns() {
  $('run-list').innerHTML=state.runs.length?state.runs.map(r=>`<div class="activity-row"><div><strong>${escapeHTML(sourceName(r.source))}</strong><p>${escapeHTML(r.message||'任务执行中')} · 已读取 ${r.count||0} 条</p></div><div class="task-controls"><span class="muted">${date(r.started)}</span>${!r.ended?`<button class="text-button" data-task-action="cancel" data-task-id="${r.id}">取消采集</button>`:['stopped','interrupted','error'].includes(r.status)&&!r.request?.login?`<button class="text-button" data-task-action="resume" data-task-id="${r.id}">继续任务</button>`:''}</div></div>`).join(''):'<div class="empty"><p>还没有采集任务。</p></div>';
}
function applyPlan(plan) {
  const filters=plan.filters;
  settings={...settings,...filters,source_mode:filters.source_mode||'manual'};selectedPlanId=plan.id;
  $('recruitment-type').value=filters.recruitment_type||'';$('recruitment-season').value=filters.recruitment_season||'';$('education').value=filters.education||'';$('experience').value=filters.experience||'';$('include-unspecified').checked=!!filters.include_unspecified;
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
  for(const selector of ['#save-options','.plan-bar','.scope','.collection-options','#search-form','.daily-filters','.result-utility','.rules-panel','#active-filters','#coverage','#show-rejected','#sort'])document.querySelector(selector).hidden=favorite;
  $('favorites-form').hidden=!favorite;
  $('results-title').firstChild.textContent=favorite?'已收藏职位 ':'职位结果 ';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  $('search-view').hidden=!['search','favorites'].includes(view);$('sources-view').hidden=view!=='sources';$('subscriptions-view').hidden=view!=='subscriptions';
  const copy={search:['发现职位','找到适合你的职位。','选公司、定条件，在这里集中查看职位。'],favorites:['我的收藏','值得留意的机会。','所有收藏集中在这里，不受发现页筛选条件影响。'],sources:['网站与账号','让机会保持更新。','连接招聘平台账号，管理官网更新状态。'],subscriptions:['订阅提醒','把关注留给新机会。','订阅保存独立规则，提醒新发现的匹配职位。']}[view];
  $('crumb').textContent=copy[0];$('page-title').textContent=copy[1];$('page-description').textContent=copy[2];
  if(view==='favorites')await search({save:false});
  else if(view==='search')await search({save:false,filtersOverride:discoveryApplied||currentFilters()});
}
async function openDetail(id,{recommended=false}={}) {
  const sequence=++detailSequence;
  if($('job-dialog').open){cacheNoteDraft();if(recommended&&detailJob)detailHistory.push(detailJob.id);}
  else detailHistory=[];
  const previous=[...result.jobs,...result.rejected,...(result.category_excluded||[])].find(j=>j.id===id);
  const full=(await api('jobs/'+id)).job;
  if(sequence!==detailSequence)return;
  const job=detailJob={...previous,...full,evidence:previous?.evidence||[]};
  $('detail-source').textContent=sourceName(job.source);$('detail-title').textContent=job.title;
  $('detail-meta').textContent=[job.company,job.location,job.salary,job.recruitment?.type_label,job.recruitment?.season_label,job.education_requirement?.label,job.experience_requirement?.label,job.department].filter(Boolean).join(' · ');
  $('detail-meta').title=job.recruitment?.evidence?'招聘分类依据：'+job.recruitment.evidence:'原站暂未注明招聘类型或批次';
  $('detail-description').textContent=job.description||'此来源尚未采集到完整职位描述。描述字段的包含规则会将此职位排除；请前往原站查看完整要求。';
  $('detail-evidence').innerHTML=job.evidence.length?job.evidence.map(e=>`<div class="evidence"><strong>${e.kind==='exclude'?'排除':'包含'} · ${escapeHTML(labels[e.field])} · ${e.matched?'已命中':'未命中'}</strong>${e.snippet?`<p>${escapeHTML(e.snippet)}</p>`:''}</div>`).join(''):`<p class="muted">${previous?'当前条件未使用关键词规则。':'此岗位未应用发现页筛选条件。'}</p>`;
  $('detail-time').textContent=`首次发现 ${date(job.first_seen)} · 最近采集 ${date(job.last_seen)}`;
  if(job.relevance)$('detail-evidence').insertAdjacentHTML('afterbegin',`<div class="evidence"><strong>相关度排序依据</strong><p>${escapeHTML(job.relevance.reason)}${job.relevance.matched_keywords.length?' · '+escapeHTML(job.relevance.matched_keywords.join('、')):''}</p><p>先比较搜索词命中位置与包含词覆盖；同级再比较岗位匹配类别、详情完整度、新鲜度和发现时间。</p></div>`);
  $('detail-link').href=safeLink(job.url);if(!$('job-dialog').open)$('job-dialog').showModal();
  $('detail-back').hidden=!detailHistory.length;
  document.querySelector('.detail-layout').scrollTop=0;
  $('similar-count').textContent='';$('similar-jobs').innerHTML='<div class="similar-loading" aria-busy="true">正在寻找相似岗位…</div>';
  renderSimilar(id,sequence);
  const draft=noteDrafts.get(String(id));
  $('detail-workflow').value=draft?.workflow_status||job.workflow_status||'new';$('detail-note').value=draft?.note??job.note??'';
  $('note-draft-status').hidden=!draft;$('note-draft-status').textContent=draft?'已恢复本次会话中未保存的草稿':'';
  $('toggle-ignore').textContent=job.ignored?'恢复显示':'不感兴趣';
  if(!job.seen_at){await api('jobs/'+id+'/state',{seen:true});if(lastAppliedFilters)await search({save:false,filtersOverride:lastAppliedFilters});}
}
async function renderSimilar(id,sequence){
  try{
    const response=await api('jobs/'+id+'/similar');
    if(sequence!==detailSequence||!$('job-dialog').open)return;
    $('similar-count').textContent=response.jobs.length?`${response.jobs.length} 个`:'';
    $('similar-jobs').innerHTML=response.jobs.length?response.jobs.map(j=>`<article class="similar-job"><p class="similar-company">${escapeHTML(j.company)}<span>${escapeHTML(j.location||'地点未注明')}</span></p><button class="similar-job-title" data-similar-job="${j.id}">${escapeHTML(j.title)} <span aria-hidden="true">↗</span></button><p class="similar-requirements">${escapeHTML([j.salary,j.education_requirement?.label,j.experience_requirement?.label].filter(Boolean).join(' · '))}</p><div class="shared-keywords"><span>共同关键词</span>${j.shared_keywords.map(word=>`<b>${escapeHTML(word)}</b>`).join('')}</div></article>`).join(''):'<div class="similar-empty"><strong>暂时没有足够相近的岗位</strong><p>更新更多公司的职位后，这里会出现有共同关键词的机会。</p></div>';
  }catch(error){if(sequence!==detailSequence)return;$('similar-jobs').innerHTML='<div class="similar-empty"><strong>相似岗位加载失败</strong><p>职位正文仍可查看。</p><button id="retry-similar" class="outline">重试</button></div>';}
}
async function toggleSource(id) {
  settings.source_mode='auto';
  const platform=!state.sources.find(s=>s.id===id).companies.length;
  const key=platform?'platform_sources':'disabled_sources';
  const ids=settings[key]||[];settings[key]=ids.includes(id)?ids.filter(x=>x!==id):[...ids,id];
  renderChannels();renderSources();
  const source=state.sources.find(s=>s.id===id);
  if(settings.sources.includes(id)&&source.login&&source.adapter&&!source.session_saved)notify('平台已启用，请在“网站与账号”连接账号');
  if(view==='search')await applyImmediate(['sources','source_mode','disabled_sources','platform_sources']);
  else await saveSettings({...settings,sources:settings.sources});
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('button');if(!button||!state)return;
  try {
    if(button.dataset.clearFilter)return await clearAppliedFilter(button.dataset.clearFilter);
    if(button.dataset.view)return await changeView(button.dataset.view);
    if(button.dataset.category!==undefined){companyCategory=button.dataset.category;renderCompanies();return;}
    if(button.id==='show-all-selected'){expandedSelected=!expandedSelected;renderCompanies();$('show-all-selected')?.focus({preventScroll:true});return;}
    if(button.dataset.similarJob)return await openDetail(button.dataset.similarJob,{recommended:true});
    if(button.id==='retry-similar')return await renderSimilar(detailJob.id,detailSequence);
    if(button.id==='choose-companies'){setScopeCollapsed(false);$('company-search').focus();return;}
    if(button.id==='load-more'){visibleLimit+=50;renderResults();return;}
    if(button.id==='clear-query'){$('query').value='';return await search();}
    if(button.id==='clear-rules'){useCustomRules();$('rules').replaceChildren();return await search();}
    if(button.dataset.company){const c=button.dataset.company;settings.companies=settings.companies.includes(c)?settings.companies.filter(x=>x!==c):[...settings.companies,c];settings.source_mode='auto';renderCompanies();renderChannels();return await applyImmediate(['companies','sources','source_mode','disabled_sources','platform_sources']);}
    if(button.dataset.group!==undefined){const cs=state.groups[Number(button.dataset.group)].companies.filter(c=>companyWebsites(c).length||$('show-unavailable').checked);settings.companies=cs.every(c=>settings.companies.includes(c))?settings.companies.filter(c=>!cs.includes(c)):[...new Set([...settings.companies,...cs])];settings.source_mode='auto';renderCompanies();renderChannels();return await applyImmediate(['companies','sources','source_mode','disabled_sources','platform_sources']);}
    if(button.dataset.source)return await toggleSource(button.dataset.source);
    if(button.dataset.job)return openDetail(button.dataset.job);
    if(button.dataset.taskAction){button.disabled=true;await api('collections/'+button.dataset.taskId+'/'+button.dataset.taskAction,{});notify(button.dataset.taskAction==='cancel'?'已请求取消；当前页面处理结束后停止':'已提交续跑任务');await loadState();return;}
    if(button.dataset.favorite){const job=[...result.jobs,...result.rejected].find(j=>j.id===button.dataset.favorite);await api('favorite',{id:job.id,favorite:!job.favorite});job.favorite=!job.favorite;if(view==='favorites')await search({save:false});else renderResults();return;}
    if(button.dataset.action){const action=button.dataset.action;button.disabled=true;const path={login:'login',complete:'login/complete',disconnect:'disconnect',refresh:'refresh'}[action];if(action==='login'){const id=button.dataset.id;settings.source_mode='auto';settings.disabled_sources=(settings.disabled_sources||[]).filter(x=>x!==id);if(!state.sources.find(s=>s.id===id).companies.length)settings.platform_sources=[...new Set([...(settings.platform_sources||[]),id])];syncSources();await saveSettings({...settings});}const response=await api(path,{source:button.dataset.id});notify(action==='complete'?'正在核验会话':action==='disconnect'?'正在断开并删除会话':response.queued===false?'该来源已有任务':action==='refresh'&&!response.queued.length?'该来源未启用或未选对应公司':'任务已提交');await loadState();return;}
    if(button.dataset.deleteSub){await api('subscriptions/delete',{id:Number(button.dataset.deleteSub)});await loadState();notify('订阅已删除');}
  }catch(error){showError(error.message);button.disabled=false;}
});
$('company-search').oninput=()=>{companyCategory='all';renderCompanies();};
$('select-category').onclick=async()=>{const cs=visibleCompanies();settings.companies=cs.every(c=>settings.companies.includes(c))?settings.companies.filter(c=>!cs.includes(c)):[...new Set([...settings.companies,...cs])];settings.source_mode='auto';renderCompanies();renderChannels();await applyImmediate(['companies','sources','source_mode','disabled_sources','platform_sources']);};
$('show-unavailable').onchange=renderCompanies;
for(const [id,key] of [['recruitment-type','recruitment_type'],['recruitment-season','recruitment_season'],['education','education'],['experience','experience'],['include-unspecified','include_unspecified']])$(id).onchange=()=>applyImmediate([key]);
$('use-recommended-sources').onclick=async()=>{settings.source_mode='auto';settings.disabled_sources=[];syncSources();renderChannels();renderSources();await saveSettings({...settings});notify('已恢复自动关联官网');};
$('all-companies').onclick=async()=>{settings.companies=[...new Set(state.groups.flatMap(g=>g.companies).filter(c=>companyWebsites(c).length))];settings.source_mode='auto';renderCompanies();renderChannels();await applyImmediate(['companies','sources','source_mode','disabled_sources','platform_sources']);};
$('clear-companies').onclick=async()=>{settings.companies=[];settings.source_mode='auto';renderCompanies();renderChannels();await applyImmediate(['companies','sources','source_mode','disabled_sources','platform_sources']);};
$('search-form').onsubmit=event=>{event.preventDefault();search();};
$('favorites-form').onsubmit=event=>{event.preventDefault();search({save:false});};
$('favorites-sort').onchange=()=>search({save:false});
$('add-rule').onclick=()=>{useCustomRules();addRule();$('rules').lastElementChild?.querySelector('[data-terms]').focus();updateFilterStatus();};
$('preset-security').onclick=async()=>{
  activePreset='reverse';syncPresetUI();
  $('rules').replaceChildren();(state.reverse_rules||[]).forEach(addRule);
  $('query').value='';$('rule-mode').value='all';$('collection-keywords').value='逆向';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  if(!$('subscription-name').value)$('subscription-name').value='逆向与客户端安全';
  await search();notify('已选择逆向方向；点击获取最新职位可按“逆向”更新');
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
$('detail-back').onclick=()=>{const id=detailHistory.pop();if(id)openDetail(id).catch(error=>showError(error.message));};
$('job-dialog').addEventListener('close',()=>{detailSequence++;});
$('jump-similar').onclick=()=>document.querySelector('.similar-panel').scrollIntoView({block:'start'});
let collectionSubmitting=false;
function setCollectionSubmitting(busy) {
  collectionSubmitting=busy;
  for(const id of ['refresh','collect-search'])$(id).disabled=busy;
  $('refresh').textContent=busy?'正在提交…':'↻ 获取最新职位';
}
$('refresh').onclick=async()=>{
  if(collectionSubmitting)return;
  showError('');setCollectionSubmitting(true);
  try{await saveSettings({...settings,collection_keywords:$('collection-keywords').value.split(/[,，\n]/).map(s=>s.trim()).filter(Boolean)});const value=await api('refresh',{});notify(value.queued.length?`已提交 ${value.queued.length} 个网站更新`:'没有可更新的渠道，请检查选择、连接状态或正在执行的任务');await loadState();}
  catch(e){showError(e.message);}
  finally{setCollectionSubmitting(false);}
};
$('collect-search').onclick=async()=>{
  const keyword=$('query').value.trim();
  if(collectionSubmitting)return;
  if(!keyword){$('query').focus();return notify('先输入要去原站搜索的关键词');}
  if(keyword.length>60)return showError('原站关键词最多60字符；更多条件请在求职条件中设置');
  $('collection-keywords').value=keyword;
  showError('');setCollectionSubmitting(true);
  try{await saveSettings();const response=await api('refresh',{});notify(response.queued.length?'已提交原站关键词采集，结果会自动更新':'没有启动新任务，请查看渠道是否已启用、已登录或正在采集');await loadState();await search({save:false});}catch(e){showError(e.message);}
  finally{setCollectionSubmitting(false);}
};
$('save-schedule').onclick=async()=>{try{settings.auto_refresh=$('auto-refresh').checked;settings.interval_minutes=Number($('interval').value);await saveSettings();notify('更新设置已保存');}catch(e){showError(e.message);}};
$('subscribe').onclick=async()=>{if($('search-submit').disabled||hasPendingFilters())return notify('请先搜索，确认当前结果后再订阅');try{const filters=portableFilters(lastAppliedFilters||currentFilters());const plan=(state.plans||[]).find(p=>p.id===selectedPlanId);const linked=plan&&Object.keys({...plan.filters,...filters}).filter(k=>k!=='favorite').every(k=>JSON.stringify(plan.filters[k])===JSON.stringify(filters[k]));await api('subscriptions',{name:$('subscription-name').value,filters,...(linked?{plan_id:selectedPlanId}:{})});$('subscription-name').value='';await loadState();notify(linked?'已订阅所选方案；更新方案后订阅同步生效':'已按当前筛选保存订阅，将提醒后续发现的新职位');}catch(e){showError(e.message);}};
$('mark-read').onclick=async()=>{try{await api('notifications/read',{});await loadState();}catch(e){showError(e.message);}};
$('saved-plan').onchange=async()=>{
  try{const plan=state.plans.find(p=>p.id===Number($('saved-plan').value));if(plan)applyPlan(plan);else{selectedPlanId=0;renderPlans();}await search();}catch(e){showError(e.message);}
};
async function savePlan(update=false) {
  if($('search-submit').disabled||hasPendingFilters())return notify('请先搜索，确认当前结果后再保存方案');
  $('save-plan').disabled=true;$('update-plan').disabled=true;
  try{
    const path=update?'search-plans/'+selectedPlanId+'/update':'search-plans';
    const applied=structuredClone(lastAppliedFilters||currentFilters());
    const saved=await api(path,{name:$('plan-name').value,filters:portableFilters(applied)});
    selectedPlanId=saved.plan.id;
    await saveSettings({...applied,active_plan_id:selectedPlanId});
    if(lastAppliedFilters)lastAppliedFilters.active_plan_id=selectedPlanId;
    if(discoveryApplied)discoveryApplied.active_plan_id=selectedPlanId;
    await loadState();renderPlans();notify(update?'方案已更新，关联订阅同步生效':'当前搜索已保存为方案，下次可直接使用');
  }catch(e){showError(e.message);}finally{$('save-plan').disabled=false;renderPlans();}
}
$('save-plan').onclick=()=>savePlan();$('update-plan').onclick=()=>savePlan(true);
$('delete-plan').onclick=async()=>{try{await api('search-plans/'+selectedPlanId+'/delete',{});selectedPlanId=0;await loadState();renderPlans();await saveSettings();notify('方案已删除；已有订阅保留原筛选条件');}catch(e){showError(e.message);}};
$('match-scope').onchange=()=>applyImmediate(['match_categories']);
for(const [id,key] of [['only-new','only_new'],['show-ignored','exclude_ignored'],['workflow-filter','workflow_status']])$(id).onchange=()=>applyImmediate([key]);
$('reset-filters').onclick=async()=>{
  $('recruitment-type').value='';$('recruitment-season').value='';$('education').value='';$('experience').value='';$('include-unspecified').checked=false;
  $('query').value='';$('city').value='';$('rules').replaceChildren();
  $('only-new').checked=false;$('show-ignored').checked=false;
  $('workflow-filter').value='';$('rule-mode').value='all';$('sort').value='relevance';
  rejected=false;$('show-rejected').setAttribute('aria-pressed','false');$('show-rejected').textContent='查看被排除职位';
  useCustomRules();await search();
};
function useCustomRules(){activePreset='';$('match-scope').value='all';syncPresetUI();}
$('rules').addEventListener('input',()=>{useCustomRules();updateFilterStatus();});$('rules').addEventListener('change',()=>{useCustomRules();updateFilterStatus();});
for(const id of ['query','city','rule-mode'])$(id).addEventListener('input',updateFilterStatus);
function hasPendingFilters(){
  if(!lastAppliedFilters||view!=='search')return false;
  const current=currentFilters();
  return ['query','city','education','experience','include_unspecified','recruitment_type','recruitment_season','rules','mode'].some(key=>JSON.stringify(current[key])!==JSON.stringify(lastAppliedFilters[key]));
}
function updateFilterStatus(){
  const pending=hasPendingFilters();
  $('filter-status').hidden=!pending;
  $('filter-status').textContent='有修改尚未搜索，点击“搜索职位”或按 Ctrl / ⌘ + Enter 更新结果';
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
document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key==='Enter'&&event.target.closest('#search-form,.filters-panel')){event.preventDefault();search();}});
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
async function boot(){try{await loadState();settings=structuredClone(state.settings);const migrated=settings.source_ui_version!==1;if(migrated){settings.source_mode='auto';settings.source_ui_version=1;settings.platform_sources=state.sources.filter(s=>!s.companies.length&&settings.sources.includes(s.id)&&s.adapter).map(s=>s.id);}syncSources();$('recruitment-type').value=settings.recruitment_type||'';$('recruitment-season').value=settings.recruitment_season||'';$('education').value=settings.education||'';$('experience').value=settings.experience||'';$('include-unspecified').checked=!!settings.include_unspecified;const saved={...state.settings};delete saved.favorite;lastSavedSettings=JSON.stringify(saved);$('query').value=settings.query;$('city').value=settings.city;$('collection-keywords').value=(settings.collection_keywords||[]).join(', ');$('rule-mode').value=settings.mode;$('auto-refresh').checked=settings.auto_refresh;$('interval').value=settings.interval_minutes;activePreset=settings.preset||'';selectedPlanId=settings.active_plan_id||0;$('match-scope').value=settings.match_categories?.length?'core':'all';$('only-new').checked=!!settings.only_new;$('show-ignored').checked=settings.exclude_ignored===false;$('workflow-filter').value=settings.workflow_status||'';$('sort').value=settings.sort||'relevance';settings.rules.forEach(addRule);syncPresetUI();renderPlans();renderCompanies();renderChannels();renderSources();try{if(matchMedia('(min-width:1001px)').matches&&localStorage.getItem('job-hunter-scope-collapsed')===null&&settings.companies.length&&settings.sources.length)setScopeCollapsed(true);}catch{}await search({save:migrated||settings.source_mode==='auto'});schedulePoll();}catch(e){showError(e.message);$('results').innerHTML='<div class="empty"><h3>工作区加载失败</h3><p>请确认本地程序仍在运行，然后刷新页面。</p></div>';}}
boot();
