'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, x => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
  const icons = {
    folder:'M2 7V5a1 1 0 0 1 1-1h6l3 3h9a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2ZM2 10h20',
    all:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    spark:'M10 3Q10 12 2 12 10 12 10 21 10 12 18 12 10 12 10 3ZM19 2v6m-3-3h6',
    taste:'M12 20 3.9 12A5.5 5.5 0 0 1 12 4.7 5.5 5.5 0 0 1 20.1 12Z',
    gem:'m3 9 4-5h10l4 5-9 11L3 9Zm0 0h18M9 9l3 11 3-11-3-5-3 5',
    verify:'M12 2 4 5v6c0 5 3 8 8 11 5-3 8-6 8-11V5zM8.5 12l2.5 2.5 5-5',
    layers:'m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5',
    star:'m12 2 3.1 6.7 7.2.8-5.3 5 1.4 7.1-6.4-3.7-6.4 3.7L7 14.5l-5.3-5 7.2-.8z',
    trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
    check:'m4 12 5 5L20 6', close:'M6 6l12 12M6 18 18 6', reject:'M5 5l14 14M5 19 19 5',
    review:'M10.2 4.6a2 2 0 0 1 3.6 0l8 14A1.7 1.7 0 0 1 20.2 21H3.8a1.7 1.7 0 0 1-1.6-2.4zM12 10v4m0 3h.01',
    saved:'M5 3h13a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm2 9 3 3 6-6',
    disk:'M5 4h14l3 10v5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-5zM2 14h20M6 17h1m3 0h1',
    search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6', menu:'M3 6h18M3 12h18M3 18h18',
    help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 4.3 2.7A2.1 2.1 0 0 0 12 14m0 3h.01',
    refresh:'M21 10a9 9 0 0 0-16-4L3 9m0-6v6h6M3 14a9 9 0 0 0 16 4l2-3m0 6v-6h-6',
    copy:'M4 3h11v4M3 4v11h4M8 8h13v13H8zm3 6 2.5 2.5L18 12',
    sort:'M5 4v16m-3-3 3 3 3-3m2-12h11m-11 6h8m-8 6h5',
    grid:'M3 3h4v4H3zM10 3h4v4h-4zM17 3h4v4h-4zM3 10h4v4H3zM10 10h4v4h-4zM17 10h4v4h-4zM3 17h4v4H3zM10 17h4v4h-4zM17 17h4v4h-4z',
    tiles:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',large:'M3 4h18v16H3zM7 8h.1M3 17l6-5 5 4 3-3 4 4',
    left:'m15 5-7 7 7 7',right:'m9 5 7 7-7 7',minus:'M5 12h14',plus:'M5 12h14M12 5v14',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 11v6m0-10h.01',
    link:'m10 14 4-4M8 11l-3 3a4 4 0 0 0 5 5l3-3m-2-8 3-3a4 4 0 0 1 5 5l-3 3',
    compare:'M12 2v20M8 5H3v14h5m8-14h5v14h-5',undo:'M3 11h11a6 6 0 0 1 6 6v2M8 6l-5 5 5 5',
    aperture:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM14 2l-5 9M22 12l-6-9M20 18H9M3 17l5-9M3 7h11M11 22l5-9'
  };
  const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name] || icons.all}"/></svg>`;
  document.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); });
  const num = n => Number(n).toLocaleString('zh-CN');
  const size = n => {
    if (n == null || n < 0 || !Number.isFinite(Number(n))) return '未知';
    const i = Math.min(4, Math.max(0, Math.floor(Math.log2(+n || 1) / 10)));
    return `${+(n / 1024 ** i).toFixed(i < 2 ? 0 : i === 2 ? 1 : 2)} ${['B','KiB','MiB','GiB','TiB'][i]}`;
  };
  const sum = rows => rows.reduce((s, a) => s + (+a.bytes || 0), 0);
  const norm = s => String(s || '').trim().toLocaleLowerCase();
  const collate = new Intl.Collator('zh-CN', {numeric:true, sensitivity:'base'}).compare;
  const thumbUrl = id => `/thumb/${encodeURIComponent(id)}`;
  const previewUrl = id => `/preview/${encodeURIComponent(id)}`;
  const shortAlbum = path => path.split(/[\\/]/).filter(Boolean).pop() || '根目录';
  const fmtDate = s => (s || '').replace(/^(\d{4}):(\d{2}):(\d{2})/, '$1-$2-$3').replace('T', ' ');
  const flags = [
    ['all','全部照片','all',() => true],
    ['pick','技术精选','spark',a => a.kind === 'pick' && a.mark!==-1],
    ['taste','审美精选','taste',a => !!a.tastePick && a.mark!==-1],
    ['gem','遗珠推荐','gem',a => !!a.gemPick && a.mark!==-1],
    ['alt','备选','layers',a => a.kind === 'alt'], ['chosen','已精选','star',a => a.mark === 1],
    ['excluded','已排除','reject',a => a.mark === -1], ['review','待检查','review',a => a.kind === 'review' || !a.ok],
    ['saved','已备份','saved',a => a.backed]
  ];
  const flagMap = new Map(flags.map(x => [x[0],x]));
  const groupId = a => String(a.group || `@${a.id}`);
  const lanes = new Map([
    ['pick', ['tech','技术评分','看清晰度、曝光和对比度，不计个人偏好。']],
    ['taste',['taste','审美评分','偏好占 60%，优先找符合你口味的画面。']],
    ['gem',  ['gem','遗珠评分','关注偏好、稀缺性和可能被漏选的瞬间。']]
  ]);
  const laneKey = () => lanes.has(st.filter) ? st.filter : 'pick';
  const lane = () => lanes.get(laneKey())[0];
  const scoreTitle = () => lanes.get(st.filter)?.[1] || '综合评分';
  const score = a => Number((lanes.has(st.filter) ? a[lane()] : a.score) ?? a.score) || 0;
  const batchEligible = a => a.ok && !a.backed && a.mark===0 && flagMap.get(laneKey())[3](a);
  const compareRank = (a,b) => (lanes.has(st.filter) ? score(b)-score(a) : 0) || a.rank-b.rank || b.score-a.score;
  const st = {
    all:[], map:new Map(), groups:new Map(), albums:new Map(), cameras:new Map(), index:new Map(),
    scoped:[], matches:[], rows:[], matchingGroups:new Map(), albumsOn:new Set(), expanded:new Set(),
    filter:'all', folded:true, focus:null, pin:null, waiting:[], recommend:[],
    token:'', refs:0, free:null, progress:{}, loaded:false, loading:false, timer:null, revision:0,
    saving:0, copying:false, queue:Promise.resolve(), needsRefresh:false, etaSample:null, etaRate:0,
    learning:null, epoch:null, anchors:new Map(), closedFolders:new Set(), folderRev:''
  };
  const vw = {ids:[], active:0, flow:[], state:[], sync:true, info:window.innerWidth > 940};
  const box = $('lightbox'), pop = $('popup');
  const viewerOpen = () => box.open;
  const current = () => st.map.get(viewerOpen() ? vw.ids[vw.active] : st.focus);
  const getGroup = a => st.groups.get(groupId(a)) || [a];
  const reviewFilters=['moment','issue','native'];
  const majorIssues=['近全黑','近全白','近乎纯色','严重模糊'];
  const burstBest=a=>a.ok && a.rank===1 && getGroup(a).length>1;
  let toastTimer, backupRequest, batchRequest, filterTimer, recycleRequest;
  function toast(text, ms=3000) {
    clearTimeout(toastTimer);
    const el = $('toast');
    (pop.open ? pop : viewerOpen() ? box : document.body).append(el);
    el.textContent = text; el.hidden = false;
    toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }
  function popup(title, html, buttons='') {
    $('pop-title').textContent = title;
    $('pop-content').innerHTML = html;
    $('pop-actions').innerHTML = buttons || '<button class="button primary" data-action="close-pop">知道了</button>';
    if (!pop.open) pop.showModal();
  }
  function showHelp() {
    popup('如何使用光选', `<p>先在左侧多选相册或按机身筛选，再按评分或时间浏览。点击缩略图左下角的连拍数量，可展开这组的匹配照片。</p>
      <div class="help-keys">${[['← →','切换照片'],['空格','放大 / 返回'],['P','精选原片'],['X','排除照片'],['U','清除标记'],['C','对比照片'],['/','搜索文件名'],['Esc','退出当前视图']].map(([key,text]) => `<div><kbd>${key}</kbd>${text}</div>`).join('')}</div>
      <div class="rule"></div><p>点击两张照片右上角的对比按钮，或在大图中直接对比同组。点击 A / B 照片切换操作对象，滚轮缩放、拖动平移、双击切换 1:1。</p>
      <p>「瞬间与风险」可叠加筛选连拍、合照候选、画面风险和原片复查状态。连拍首选是组内建议，不是 P 标记。合照候选只统计检测到的人脸，可能包括背景路人。疑似拖影也可能是有意追焦，不计入明显问题候选。</p>
      <p>打开大图详情可复查单张或整组（最多 10 张，含筛选外组员）。RAW 解码可能较慢。原片分和预览分分别显示，只有全组具备可比数据时才用原片结果调整组内排名。风险和复查均不会自动排除照片。</p>
      <p>综合分：清晰度 36%、曝光 22%、对比度 12%、偏好 30%。清晰度和曝光有主体时以局部为主，无主体时回退全图。技术精选不含偏好，审美精选偏好占 60%，遗珠推荐补看可能漏掉的瞬间。入口会重叠，推荐不等于 P 标记。</p>
      <p>「主体复核」按检测类别、清晰度、眼睛对焦或曝光筛选。严格度仅影响筛选阈值，不重算评分，按图库保存。未知不算偏软或曝光异常。旧库请点击「扫描更新」。在大图详情中点「定位主体」查看检测框，点击下方缩放百分比恢复适应窗口。</p>
      <p>暗部与过曝占比统计主体内灰度 ≤ 12 和 ≥ 250 的像素。主脸双眼均可判断时，眼睛对焦取较清晰一眼。依据预览细节估计，并非相机对焦点，不能替代 RAW 检查。</p>
      <p>逐张按 P / X 提供正负样本，U 撤回。批量、旧版标记不自动学习；再按同一键可转为逐张标记。修图参考与无有效特征的照片仅保存标记，不参与学习。${st.refs?`使用 ${num(st.refs)} 张参考图作为初始偏好。`:'未设置有效参考图时，初始偏好为中性。'}学习完成后点击刷新查看新排序。</p>
      <p>备份仅复制确认的精选，不覆盖已有文件。排除或撤回不删除原片或副本。「已备份」是历史记录，可用「核验备份」检查副本。</p>`);
  }
  async function api(path, payload) {
    const options = {cache:'no-store', credentials:'same-origin'};
    if (payload) Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-Token':st.token},body:JSON.stringify(payload)});
    const res = await fetch(path,options);
    let data;
    try { data = await res.json(); } catch { throw new Error(`本地服务响应异常 (${res.status})`); }
    if (!res.ok || !data || data.error || data.ok === false) throw new Error(data?.error || `本地服务返回 ${res.status}`);
    return data;
  }
  let lastCatalog = 0;
  window.gxPost = (path,body) => api(path,body);
  window.gxCompare = (id,other,flow) => {
    if (!st.map.has(id) || (other && !st.map.has(other))) return false;
    menu(false);
    openViewer(id,other,flow?.filter(key=>st.map.has(key)));
    return true;
  };
  function learning(data, fromCatalog=false) {
    if (!data) return;
    if (fromCatalog) st.epoch=Number(data.epoch||0);
    const old=st.learning;
    if (!old || +data.rev>=+old.rev && +data.epoch>=+old.epoch) st.learning=data;
    const x=st.learning;
    $('learning').hidden=false;
    const busy=x.busy || x.rev>x.trained;
    const n=+x.positive + +x.negative;
    $('learn-status').textContent=x.error?'更新失败':x.busy?'学习中':busy?'待更新':n?'已更新':st.refs?'参考模式':'等待标记';
    $('learn-status').classList.toggle('warn',!!x.error);
    $('learn-status').title=String(x.error||'');
    $('learn-stats').textContent=`P ${num(x.positive||0)} · X ${num(x.negative||0)} · 批量 ${num(x.batch||0)}`;
    $('learn-hint').textContent=x.error?'本次学习未完成，标记仍保留。':'逐张 P / X 学习，U 撤回。批量与旧标记不自动学习；修图参考、无特征照片仅保存标记。';
    $('adopt').hidden=!(x.legacy>0);
    $('adopt').textContent=`将 ${num(x.legacy||0)} 个旧标记纳入学习`;
    const fresh=st.epoch!=null && Number(x.epoch)>st.epoch;
    $('ready').hidden=!fresh;
    $('reload').classList.toggle('updated',fresh);
  }
  function schedule() {
    clearTimeout(st.timer);
    st.timer = setTimeout(async () => {
      if (document.hidden || st.loading || st.copying) { schedule();return; }
      if (!st.loaded || !$('system-error').hidden) { if (!pop.open && !st.saving) await load(); schedule();return; }
      try {
        const progress = await api('/api/progress');
        if (st.loading) { schedule();return; }
        const previous = st.progress;
        st.progress=progress; setProgress();learning(progress.learning);
        if ((progress.folderRev || '') !== st.folderRev) st.needsRefresh=true;
        if (!progress.running && (previous.running || previous.at !== progress.at)) {
          st.needsRefresh=true;toast(progress.stage,6000);
        }
        const partial = progress.running && progress.total>0 && progress.done>0 && Date.now()-lastCatalog > (st.all.length ? 30000 : 9000);
        if (!pop.open && !viewerOpen() && !st.saving && (st.needsRefresh || partial && ($('ready').hidden || st.albumsOn.size))) await load();
      } catch { /* 手动刷新仍可使用；扫描不依赖此页面存活。 */ }
      schedule();
    }, st.progress.running || st.learning?.busy || st.learning?.rev>st.learning?.trained ? 2200 : 12000);
  }
  function setProgress() {
    const p = st.progress;
    $('scan').hidden = !p.running;
    if (!p.running) $('stop-scan').disabled=false;
    $('rescan').disabled=!!p.running || st.copying || !st.loaded;
    $('scan-stage').textContent = p.stage || '正在扫描';
    $('scan-stage').title = p.stage || '';
    const done = Number(p.done) || 0, total = Number(p.total) || 0;
    let eta = '';
    if (p.running && total && done > 0 && done < total) {
      // progress.at is the indexer's clock (seconds), not the browser clock.
      if (!st.etaSample || p.at < st.etaSample.at || done < st.etaSample.done) {
        st.etaSample = {done, at:p.at};
      } else if (done > st.etaSample.done && p.at > st.etaSample.at) {
        const rate = (done - st.etaSample.done) / (p.at - st.etaSample.at);
        st.etaRate = st.etaRate > 0 ? st.etaRate * .65 + rate * .35 : rate;
        st.etaSample = {done, at:p.at};
      }
      if (st.etaRate > 0) {
        const seconds = (total - done) / st.etaRate;
        eta = seconds < 60 ? '不到 1 分钟' : seconds < 3600 ? `约 ${Math.ceil(seconds / 60)} 分钟` : `约 ${(seconds / 3600).toFixed(1)} 小时`;
      }
    } else {
      st.etaSample = null;
      if (!p.running) st.etaRate = 0;
    }
    $('scan-count').textContent = (total ? `${num(done)} / ${num(total)}` : done ? `已检查 ${num(done)} 个文件` : '正在统计总数…') + (eta ? ` · ${eta}` : '');
    if (total) { $('progress').max = total; $('progress').value = done; } else $('progress').removeAttribute('value');
  }
  function indexCatalog(items,folders={}) {
    const tags = new Map(), hints = new Map(), types = new Map();
    st.all = items;
    st.map = new Map(); st.groups = new Map(); st.albums = new Map(); st.cameras = new Map();
    function folder(path) {
      if (!st.albums.has(path)) {
        const split=path.lastIndexOf('/');
        const parent=split<0 ? null : folder(path.slice(0,split));
        const node={path,parent,children:[],direct:0,total:0,expected:0,planned:0,depth:parent?parent.depth+1:0};
        st.albums.set(path,node);
        if (parent) parent.children.push(node);
      }
      return st.albums.get(path);
    }
    for (const [path,n] of Object.entries(folders)) if (path || n) folder(path).expected=n;
    for (const a of items) {
      a.id = String(a.id); a.album = String(a.album || ''); a.camera = String(a.camera || '未记录');
      if (a.path) { const path=a.path.replaceAll('\\','/');a.album=path.substring(0,path.lastIndexOf('/')); }
      a.name = a.name || String(a.path || '').split(/[\\/]/).pop() || '未命名';
      a.date = fmtDate(a.date); a.mark = Number(a.mark) || 0;
      a.ok = a.ok !== false && a.ok !== 0;
      st.map.set(a.id,a);
      const g = groupId(a);
      if (!st.groups.has(g)) st.groups.set(g,[]);
      st.groups.get(g).push(a);
      folder(a.album).direct++;
      st.cameras.set(a.camera,(st.cameras.get(a.camera) || 0)+1);
      const topic=a.insights?.topic;
      const label=a.insights?.target?.label;
      if (label) types.set(label,(types.get(label)||0)+1);
      if(topic) tags.set(topic,(tags.get(topic)||0)+1);
      for(const hint of a.insights?.flags||[]) hints.set(hint,(hints.get(hint)||0)+1);
    }
    for (const g of st.groups.values()) if (g.length > 1) g.sort((a,b) => a.rank-b.rank || b.score-a.score);
    for (const node of st.albums.values()) {
      for (let p=node;p;p=p.parent) {p.total+=node.direct;p.planned+=node.expected;}
      node.children.sort((a,b)=>collate(a.path,b.path));
    }
    st.roots=[...st.albums.values()].filter(n=>!n.parent).sort((a,b)=>collate(a.path,b.path));
    for (const id of st.albumsOn) if (!st.albums.has(id)) st.albumsOn.delete(id);
    if (!st.map.has(st.pin)) st.pin = null;
    const cam = $('camera').value;
    $('camera').innerHTML = '<option value="">全部机身</option>' + [...st.cameras].sort(([a],[b]) => collate(a,b)).map(([c,n]) => `<option value="${esc(c)}">${esc(c)} · ${num(n)}</option>`).join('');
    if (st.cameras.has(cam)) $('camera').value = cam;
    const type=$('subject-type').value;
    $('subject-type').replaceChildren(new Option('全部主体类别',''));
    for (const [label,n] of [...types].sort((a,b)=>b[1]-a[1])) $('subject-type').append(new Option(`${label} · ${num(n)}`,label));
    restoreType(type);
    for (const option of $('eyes').options) {
      if (!option.value) continue;
      const tag=option.value;
      option.value=tag;
      option.textContent=`${tag} · ${num(hints.get(tag)||0)}`;
      hints.delete(tag);
    }
    const last=$('topic').value;
    $('topic').replaceChildren(new Option('全部题材',''));
    for (const [name,values,prefix] of [['推测题材',tags,'t:'],['画面提示',hints,'f:']]) {
      if (!values.size) continue;
      const group=document.createElement('optgroup');group.label=name;
      for (const [tag,n] of [...values].sort((a,b)=>b[1]-a[1])) group.append(new Option(`${tag} · ${num(n)}`,prefix+tag));
      $('topic').append(group);
    }
    if(last) {$('topic').value=last;if($('topic').selectedIndex<0)$('topic').selectedIndex=0;}
    albums();
  }
  async function load(manual=false, force=false) {
    if (st.loading || st.saving || (st.copying && !force)) { if (manual) toast('操作进行中，请稍候刷新'); return; }
    const rev = st.revision;
    st.loading = true; controls();
    try {
      const data = await api('/api/catalog');
      if (rev !== st.revision || st.saving) return;
      if (!Array.isArray(data.items)) throw new Error('未能读取照片目录');
      st.progress = data.progress || {}; setProgress();
      if (!force && (viewerOpen() || pop.open)) { st.needsRefresh=true;return; }
      const anchor=st.loaded ? snapshot() : restoreSession();
      st.token = data.token; st.free = data.free; st.refs = data.refs || 0;
      st.source=data.source; st.destination=data.destination;
      $('collection-name').textContent=shortAlbum(st.source);$('collection-name').title=st.source;
      $('storage').title=`图库：${st.source}\n备份：${st.destination || '未设置，请在启动器中选择'}`;
      learning(data.learning || data.progress?.learning,true);
      st.loaded = true; lastCatalog=Date.now();st.needsRefresh=false; $('system-error').hidden = true;
      st.folderRev=st.progress.folderRev || '';
      indexCatalog(data.items,data.folders);
      $('strictness').value=Object.hasOwn(limits,data.strictness)?data.strictness:'normal';
      if (anchor?.subjectType) restoreType(anchor.subjectType);
      if (anchor?.subject && [...$('subject').options].some(o=>o.value===anchor.subject)) $('subject').value=anchor.subject;
      for (const key of reviewFilters) {
        const saved=anchor?.reviews?.[key];
        if (saved && [...$(key).options].some(o=>o.value===saved)) $(key).value=saved;
      }
      if (anchor?.camera && st.cameras.has(anchor.camera)) $('camera').value=anchor.camera;
      if (anchor?.eyes) $('eyes').value=anchor.eyes;
      if (anchor?.topic && [...$('topic').options].some(o=>o.value===anchor.topic)) $('topic').value=anchor.topic;
      render(anchor);
      if (manual) toast(`图库已刷新 · ${num(st.all.length)} 张`);
      return true;
    } catch (err) {
      $('system-error').hidden = false;
      $('system-error').textContent = `图库刷新失败：${err.message}。请确认本地服务已启动，再点击刷新。`;
      if (!st.loaded) empty('连接不到本地图库','请确认本地程序正在运行。','reload','重试');
    } finally { st.loading = false; controls(); schedule(); }
  }
  function counts(node) {
    return $('recursive').checked ? [node.total,node.planned] : [node.direct,node.expected];
  }
  function albums() {
    const q = norm($('album-search').value).replaceAll('\\','/');
    $('album-count').textContent = st.albumsOn.size ? `· 已选 ${st.albumsOn.size}` : `· ${num(st.albums.size)}`;
    $('album-clear').hidden = !st.albumsOn.size;
    const nodes=[...st.albums.values()], matches=new Set(), ancestors=new Set();
    for (const node of nodes) {
      if (q && norm(node.path || '根目录直属').includes(q)) for(let p=node;p;p=p.parent) matches.add(p);
      if (st.albumsOn.has(node.path)) for(let p=node.parent;p;p=p.parent) ancestors.add(p);
    }
    const toggle=$('folders-toggle');
    toggle.hidden=!!q || !nodes.some(n=>n.children.length);
    toggle.textContent=nodes.some(n=>n.children.length && st.closedFolders.has(n.path))?'全部展开':'全部收起';
    const pending=nodes.some(n=>n.expected>n.direct);
    $('folder-status').textContent=pending ? '已入库 / 已发现 · '+(st.progress.running?'正在扫描':'扫描未完成') : st.progress.running && !st.folderRev?'正在清点文件夹…':'可多选 · 数字为已入库张数';
    function row(node) {
      if(q && !matches.has(node))return '';
      const name=node.path,leaf=name?shortAlbum(name):'根目录直属', selected=st.albumsOn.has(name);
      const open=!!q || !st.closedFolders.has(name), [n,expected]=counts(node);
      const branch=node.children.length?`<button class="branch" data-action="folder-toggle" data-path="${esc(name)}" aria-expanded="${open}" aria-label="${open?'收起':'展开'} ${esc(leaf)}" ${q?'disabled':''}>${icon('right')}</button>`:'<span class="branch"></span>';
      const label=`<label class="album${selected?' active':''}" title="${esc(name || '根目录直属')} · 直属 ${num(node.direct)} 张 · 含子目录 ${num(node.total)} 张"><input type="checkbox" value="${esc(name)}" ${selected?'checked':''}><span class="album-name">${esc(leaf)}</span><span class="count${n<expected?' pending':''}">${num(n)}${n<expected?'/'+num(expected):''}</span></label>`;
      return `<div class="folder-row${ancestors.has(node)?' ancestor':''}" style="--depth:${node.depth}">${branch}${label}</div>`+(open?node.children.map(row).join(''):'');
    }
    $('albums').innerHTML=(st.roots||[]).map(row).join('') || '<p class="muted">暂无匹配相册</p>';
  }
  function sortItems(rows) {
    const order = $('order').value;
    return rows.sort((a,b) => {
      if (order==='score') return score(b)-score(a) || b.date.localeCompare(a.date) || collate(a.name,b.name);
      if (order==='name') return collate(a.name,b.name) || collate(a.path,b.path);
      if (!a.date !== !b.date) return a.date ? -1 : 1;
      return (order==='old' ? 1 : -1) * (a.date.localeCompare(b.date) || collate(a.name,b.name));
    });
  }
  const limits={loose:{focus:35,exposure:30},normal:{focus:50,exposure:15},strict:{focus:65,exposure:5}};
  function restoreType(type) {
    // Never widen the exclusion list after the last match of a category is removed.
    if (!type) return;
    const select=$('subject-type');
    if (![...select.options].some(o=>o.value===type)) select.append(new Option(`${type} · 0`,type));
    select.value=type;
  }
  function subjectMatch(t,key,{focus,exposure}) {
    switch (key) {
      case 'soft':return Number.isFinite(t?.sharp) && t.sharp<focus;
      case 'sharp':return Number.isFinite(t?.sharp) && t.sharp>=focus;
      case 'unknown':return !Number.isFinite(t?.sharp);
      case 'eye-soft':return Number.isFinite(t?.eye) && t.eye<focus;
      case 'eye-sharp':return Number.isFinite(t?.eye) && t.eye>=focus;
      case 'eye-unknown':return !Number.isFinite(t?.eye);
      case 'dark':return Number.isFinite(t?.dark) && t.dark>exposure;
      case 'bright':return Number.isFinite(t?.bright) && t.bright>exposure;
      case 'exposure-unknown':return !Number.isFinite(t?.dark) || !Number.isFinite(t?.bright);
      case 'none':return t===null;
      case 'legacy':return t===undefined;
      default:return !key;
    }
  }
  async function setStrictness() {
    const level=$('strictness').value;
    st.saving++;st.revision++;render();
    try {await api('/api/strictness',{level});}
    catch {toast('严格度未保存，仅本次筛选生效');}
    finally {st.saving--;controls();}
  }
  function momentMatch(a,key) {
    const m=a.moment;
    switch (key) {
      case 'best':return burstBest(a);
      case 'burst':return getGroup(a).length>1;
      case 'close':return m?.closeCall && getGroup(a).length>1;
      case 'group':return m?.groupPhoto;
      case 'open':return m?.groupPhoto && m.total>1 && m.open===m.total && !m.unknown && !m.closed;
      case 'closed':return m?.groupPhoto && m.closed>0;
      case 'unknown':return m?.groupPhoto && m.unknown>0;
      default:return !key;
    }
  }
  function issueMatch(issues,key) {
    if (key==='any') return issues?.length>0;
    if (key==='major') return issues?.some(x=>majorIssues.includes(x));
    return issues?.includes(key);
  }
  function nativeMatch(a,key,limit) {
    const review=a.insights?.nativeReview;
    if (key==='pending') return a.ok && !review;
    if (key==='fallback') return review?.native===false;
    return review?.native===true && (key==='reviewed' || subjectMatch(review,key,limit));
  }
  function buildRows() {
    const q = norm($('search').value), cam = $('camera').value;
    const topic=$('topic').value,tag=topic.slice(2),eyes=$('eyes').value;
    const subject=$('subject').value,type=$('subject-type').value,limit=limits[$('strictness').value];
    const moment=$('moment').value,issue=$('issue').value,native=$('native').value;
    $('subject-hint').textContent=`低于 ${limit.focus} 分为偏软，暗部或过曝占比超过 ${limit.exposure}% 提示风险。仅影响筛选，不重算评分。`;
    const included=new Set(st.albumsOn);
    if ($('recursive').checked && included.size) {
      // Ancestors are inserted before children. Match whole segments, never name prefixes.
      for (const n of st.albums.values()) if(n.parent && included.has(n.parent.path)) included.add(n.path);
    }
    st.scoped = st.all.filter(a => (!included.size || included.has(a.album)) && (!cam || cam === a.camera) && (!q || norm(a.name).includes(q)) &&
      (!type || a.insights?.target?.label===type) && (!subject || subjectMatch(a.insights?.target,subject,limit)) &&
      (!moment || momentMatch(a,moment)) && (!issue || issueMatch(a.insights?.issues,issue)) && (!native || nativeMatch(a,native,limit)) &&
      (!eyes || a.insights?.flags?.includes(eyes)) && (!topic || (topic.startsWith('t:') ? a.insights?.topic===tag : a.insights?.flags?.includes(tag))));
    st.matches = st.filter === 'all' ? st.scoped.slice() : st.scoped.filter(flagMap.get(st.filter)[3]);
    st.recommend = st.matches.filter(batchEligible);
    const groupMap = new Map();
    for (const a of st.matches) {
      const g = groupId(a);
      if (!groupMap.has(g)) groupMap.set(g,[]);
      groupMap.get(g).push(a);
    }
    st.matchingGroups = groupMap;
    if (st.folded) {
      const leads = [];
      for (const rows of groupMap.values()) {
        if (rows.length>1) rows.sort(compareRank);
        leads.push(rows[0]);
      }
      st.rows = [];
      for (const a of sortItems(leads)) {
        const g = groupId(a);
        if (st.expanded.has(g)) { for (const b of groupMap.get(g)) st.rows.push(b); }
        else st.rows.push(a);
      }
    } else st.rows = sortItems(st.matches.slice());
    st.index = new Map(st.rows.map((a,i) => [a.id,i]));
  }
  function controls() {
    const writing=st.copying || !!st.saving;
    const pending=writing || st.loading || !st.loaded;
    $('library-open').disabled=$('duplicates-open').disabled=pending;
    $('reload').disabled=$('ready').disabled=writing || st.loading;
    $('verify').disabled=$('adopt').disabled=$('batch').disabled=pending;
    $('rescan').disabled=pending || !!st.progress.running;
    $('verify').disabled=pending || st.free==null;
    $('backup').disabled=pending || !st.waiting.length;
    $('strictness').disabled=pending;
    $('recycle').hidden=st.filter!=='excluded';
    $('recycle').disabled=pending || !!st.progress.running || !st.matches?.length;
  }
  function summary() {
    const chosen = st.all.filter(a => a.mark === 1);
    st.waiting = chosen.filter(a => !a.backed);
    $('backup-count').textContent = num(st.waiting.length);
    controls();
    $('backup').title = `全部相册中待备份的人工精选：${num(st.waiting.length)} 张，${size(sum(st.waiting))}`;
    $('free').textContent = !st.destination?'未设置':st.free==null?'未连接':size(st.free);
    $('selected-size').textContent = `已精选 ${num(chosen.length)} 张 · ${size(sum(chosen))}`;
    $('title').textContent = flagMap.get(st.filter)[1];
    $('lane-title').textContent=lanes.has(st.filter)?flagMap.get(st.filter)[1]+' · 推荐不等于 P':'推荐不等于精选。';
    $('lane-hint').textContent=lanes.get(st.filter)?.[2] || '按 P 精选、X 排除、U 撤回。排除不会删除原片。';
    $('order').options[0].textContent=scoreTitle();
    $('filters').innerHTML = flags.map(([k,t,ic,test]) => {
      const count = st.scoped.reduce((n,a) => n + (test(a)?1:0),0);
      return `<button data-action="filter" data-filter="${k}" aria-pressed="${st.filter===k}" class="${st.filter===k?'active':''}">${icon(ic)}${t}<span class="count">${num(count)}</span></button>`;
    }).join('');
    const grouped = st.folded && st.matches.length !== st.rows.length;
    $('result-count').innerHTML = `<strong>${num(st.matches.length)}</strong> 张${grouped?` · ${num(st.matchingGroups.size)} 组`:''} · ${size(sum(st.matches))}`;
    $('result-count').title = `筛选后 ${num(st.matches.length)} 张，当前展开 ${num(st.rows.length)} 张`;
    $('grouping').setAttribute('aria-pressed',st.folded);
    $('group-label').textContent = st.folded ? '已折叠连拍' : '折叠连拍';
    $('batch').hidden = !st.recommend.length;
    $('batch').title = `精选当前筛选内 ${num(st.recommend.length)} 张未标记的${flagMap.get(laneKey())[1]}（含折叠组）`;
    $('reset').hidden = !(st.filter !== 'all' || st.albumsOn.size || $('camera').value || $('search').value || $('topic').value || $('eyes').value || $('subject').value || $('subject-type').value || reviewFilters.some(k=>$(k).value));
    const chips = [...st.albumsOn].slice(0,3).map(n => `<button class="chip" data-action="album-remove" data-album="${esc(n)}" title="${esc(n)}"><span class="clamp">${esc(shortAlbum(n))}</span>${icon('close')}</button>`);
    if (st.albumsOn.size>3) chips.push(`<button class="chip" data-action="albums-clear">另 ${st.albumsOn.size-3} 个 · 清空${icon('close')}</button>`);
    if ($('camera').value) chips.push(`<button class="chip" data-action="camera-clear">${esc($('camera').value)}${icon('close')}</button>`);
    if ($('topic').value) chips.push(`<button class="chip" data-action="topic-clear">${esc($('topic').value.slice(2))}${icon('close')}</button>`);
    if ($('eyes').value) chips.push(`<button class="chip" data-action="eyes-clear">${esc($('eyes').value)}${icon('close')}</button>`);
    for (const key of reviewFilters) if ($(key).value) {
      const threshold=key==='native' && ['soft','sharp','eye-soft'].includes($(key).value)?' · '+$('strictness').selectedOptions[0].textContent:'';
      chips.push(`<button class="chip" data-action="review-clear" data-key="${key}">${esc($(key).selectedOptions[0].textContent+threshold)}${icon('close')}</button>`);
    }
    if ($('subject-type').value) chips.push(`<button class="chip" data-action="type-clear">主体：${esc($('subject-type').value)}${icon('close')}</button>`);
    if ($('subject').value) chips.push(`<button class="chip" data-action="subject-clear">${esc($('subject').selectedOptions[0].textContent)} · ${esc($('strictness').selectedOptions[0].textContent)}${icon('close')}</button>`);
    $('scope').hidden = !chips.length; $('scope').innerHTML = chips.join('');
  }
  function badge(a, type='badge') {
    const tag=lanes.has(st.filter) && flagMap.get(st.filter)[3](a) ? st.filter : a.kind==='pick' ? 'pick' : a.tastePick ? 'taste' : a.gemPick ? 'gem' : a.kind;
    const key = a.mark===-1 ? 'excluded' : a.backed ? 'saved' : a.mark===1 ? 'chosen' : !a.ok ? 'review' : tag;
    const [,label,ic] = flagMap.get(key) || flagMap.get('review');
    return `<span class="${type} ${key}">${icon(ic)}${label}</span>`;
  }
  function markButton(a,m,full=false) {
    const [kind,ic,title,k] = m===1 ? ['picked','star','精选','P'] : m===-1 ? ['reject','reject','排除','X'] : ['neutral','undo','撤回','U'];
    const active = m!==0 && a.mark===m;
    const label = active ? (a.origin==='manual' ? `取消${title}` : `转为逐张${title}`) : title;
    return `<button class="mark ${kind}${active?' active':''}" data-action="mark" data-id="${esc(a.id)}" data-mark="${m}" aria-pressed="${active}" aria-label="${label}" title="${label} (${k})" ${st.copying?'disabled':''}>${icon(ic)}${full?`${title}<kbd>${k}</kbd>`:''}</button>`;
  }
  function card(a,i) {
    const group = groupId(a), list=st.matchingGroups.get(group) || [a], id=esc(a.id);
    const pin = st.pin===a.id, expanded = st.folded && st.expanded.has(group), focused = st.focus===a.id;
    const reason = a.reason || (!a.ok ? '无法读取预览，请检查原片' : '点击照片查看技术分');
    const count = list.length, fullCount = getGroup(a).length;
    const showGroup = st.folded && count>1;
    const risk=a.insights?.issues?.join(' · '),best=burstBest(a);
    const pinLabel = pin ? '取消对比' : st.pin ? '与已选照片对比' : '加入对比';
    return `<article role="listitem" aria-posinset="${i+1}" aria-setsize="${st.rows.length}" class="card${pin?' pinned':''}${focused?' focused':''}${expanded?' expanded':''}${a.mark === -1?' excluded':''}" data-id="${id}">
      <div class="photo"><button class="photo-open" data-action="view" data-id="${id}" title="${esc(a.path)}" aria-label="查看 ${esc(a.name)}">${a.ok?`<img loading="lazy" decoding="async" draggable="false" alt="${esc(a.name)}" src="${thumbUrl(a.id)}">`:`<span class="missing">${icon('large')}暂无缩略图</span>`}</button>
        ${badge(a)}
        ${best?`<span class="best-label" title="连拍首选 · 同组第 1 / ${fullCount} 张">连拍首选</span>`:''}
        ${showGroup?`<button class="stack ${expanded?'active':''}" data-action="expand" data-id="${id}" title="组内匹配 ${count} / ${fullCount} 张" aria-expanded="${expanded}">${icon('layers')}${expanded?'收起 · ':''}${num(count)} 张</button>`:''}
        <button class="pin ${pin?'active':''}" data-action="pin" data-id="${id}" aria-label="${pinLabel}" title="${pinLabel}" aria-pressed="${pin}">${icon(pin?'check':'compare')}</button>
      </div>
      <div class="card-info"><div class="line"><span class="filename" title="${esc(a.path)}">${esc(a.name)}</span><span class="score ${lanes.has(st.filter)?st.filter:a.kind==='pick'?'pick':''}" title="${scoreTitle()}">${a.ok?Math.round(score(a)):'—'}<small>分</small></span></div>
      <div class="clamp reason" title="${esc(reason)}">${esc(reason)}</div><div class="line">${risk?`<span class="clamp meta card-risk" title="${esc(risk)}">${icon('review')}${esc(risk)}</span>`:`<span class="clamp meta" title="${esc([a.date,a.camera,a.exif].filter(Boolean).join(' · '))}">${esc(a.date.slice(0,10) || '时间未记录')}<span class="meta-camera"> · ${esc(a.camera)}</span></span>`}
      <div class="card-tools">${markButton(a,1)}${markButton(a,-1)}</div></div></div></article>`;
  }
  function empty(title,text,action='',label='') {
    $('empty').hidden = false;
    $('empty').innerHTML = `<div>${icon('aperture')}</div><h2>${esc(title)}</h2><p>${esc(text)}</p>${action?`<button class="button" data-action="${action}">${esc(label)}</button>`:''}`;
  }
  // Keep the full scroll height but mount only visible rows and two guard rows per side.
  const scroller=$('scroll'), grid=$('grid');
  const layout={cols:1,step:200,gap:10,count:0,mounted:new Map(),frame:0};
  const rowY = index => Math.floor(index/layout.cols)*layout.step;
  function inView(id) {
    const i=st.index.get(id);
    if (i===undefined || !scroller.clientHeight) return false;
    const top=rowY(i)-scroller.scrollTop;
    const height=layout.step-layout.gap;
    return Math.min(top+height,scroller.clientHeight)-Math.max(0,top)>=Math.min(height,scroller.clientHeight)*.5;
  }
  function firstVisible() {
    return Math.max(0,Math.min(st.rows.length-1,Math.round(scroller.scrollTop/layout.step)*layout.cols));
  }
  function snapshot() {
    const focused=inView(st.focus);
    const i=focused?st.index.get(st.focus):firstVisible();
    return {id:st.rows[i]?.id,offset:rowY(i)-scroller.scrollTop,i,focused};
  }
  const sessionKey='gx:contact:v3';
  function saveSession() {
    if (!st.loaded) return;
    try {
      sessionStorage.setItem(sessionKey,JSON.stringify({...snapshot(),filter:st.filter,albums:[...st.albumsOn],
        order:$('order').value,query:$('search').value,camera:$('camera').value,topic:$('topic').value,eyes:$('eyes').value,folded:st.folded,
        subjectType:$('subject-type').value,subject:$('subject').value,
        reviews:Object.fromEntries(reviewFilters.map(key=>[key,$(key).value])),
        expanded:[...st.expanded],size:grid.dataset.size,recursive:$('recursive').checked,closed:[...st.closedFolders]}));
    } catch { /* A browser can disable session storage; in-memory anchors still work. */ }
  }
  function restoreSession() {
    try {
      const a=JSON.parse(sessionStorage.getItem(sessionKey));
      if (!a || !flagMap.has(a.filter) || !Number.isFinite(a.offset) || !Number.isInteger(a.i)) return null;
      st.filter=a.filter;st.albumsOn=new Set(a.albums);st.expanded=new Set(a.expanded);st.folded=!!a.folded;
      $('recursive').checked=a.recursive!==false;st.closedFolders=new Set(a.closed);
      $('search').value=a.query||'';
      if (['score','name','old','new'].includes(a.order)) $('order').value=a.order;
      if (['small','medium','large'].includes(a.size)) setSize(a.size);
      return {...a,focused:false};
    } catch {return null;}
  }
  function setSize(size) {
    grid.dataset.size=size;
    for (const b of $('density').children) b.setAttribute('aria-pressed',b.dataset.size===size);
  }
  function paintWindow() {
    const {step,count,cols,mounted}=layout;
    const y=scroller.scrollTop, endY=y+scroller.clientHeight;
    const first=Math.max(0,Math.floor(y/step)-2),last=Math.min(count,Math.ceil(endY/step)+2);
    for (const [r,el] of mounted) {
      if (r<first || r>=last) { el.remove();mounted.delete(r); }
    }
    if (!viewerOpen() && !inView(st.focus)) st.focus=null;
    let next=null;
    for (let r=last-1;r>=first;r--) {
      let el=mounted.get(r);
      if (!el) {
        el=document.createElement('div');el.className='grid-row';el.setAttribute('role','presentation');
        el.style.top=`${r*step}px`;
        const start=r*cols;
        el.innerHTML=st.rows.slice(start,start+cols).map((a,j)=>card(a,start+j)).join('');
        grid.insertBefore(el,next);mounted.set(r,el);
      }
      next=el;
    }
    for (const el of grid.querySelectorAll('.card.focused')) {
      if (el.dataset.id!==st.focus) el.classList.remove('focused');
    }
    if (st.focus) {
      const i=st.index.get(st.focus);
      mounted.get(Math.floor(i/cols))?.children[i%cols]?.classList.add('focused');
    }
    const from=Math.floor(y/step)*cols+1,to=Math.min(st.rows.length,Math.ceil(endY/step)*cols);
    const label=to?`${num(from)} – ${num(to)} / ${num(st.rows.length)}`:'';
    if ($('position').textContent!==label) $('position').textContent=label;
    const compare = $('tray').querySelector('[data-action="compare-focused"]');
    if (compare) compare.disabled = !st.focus || st.pin===st.focus;
  }
  function reflow(anchor,reset=false) {
    const css=getComputedStyle(grid),width=grid.clientWidth;
    const read = name => parseFloat(css.getPropertyValue('--'+name));
    const gap=read('gap'),cols=Math.max(1,Math.floor((width+gap)/(read('min')+gap)));
    const imageH=Math.max(1,Math.round(((width+gap)/cols-gap)/read('ratio')));
    const step=imageH+read('info')+gap;
    if (reset || cols!==layout.cols) {
      grid.replaceChildren();layout.mounted.clear();
    } else if (step!==layout.step) {
      for (const [r,el] of layout.mounted) el.style.top=`${r*step}px`;
    }
    Object.assign(layout,{cols,step,gap,count:Math.ceil(st.rows.length/cols)});
    grid.style.setProperty('--cols',cols);
    grid.style.setProperty('--image-h',`${imageH}px`);
    grid.style.height=`${Math.max(0,layout.count*step-gap)}px`;
    let i=anchor?st.index.get(anchor.id):0;
    if (i===undefined) {
      const old=st.map.get(anchor.id),lead=old&&st.matchingGroups.get(groupId(old))?.[0];
      i=st.index.get(lead?.id) ?? Math.max(0,Math.min(st.rows.length-1,anchor.i));
    }
    // Restoring scroll position never authorizes marking a replacement card.
    st.focus=anchor?.focused && st.rows[i]?.id===anchor.id ? anchor.id : null;
    scroller.scrollTop=anchor?rowY(i)-anchor.offset:0;
    paintWindow();
  }
  function tray() {
    const pin = st.map.get(st.pin);
    $('tray').hidden = !pin;
    $('tray').innerHTML = pin ? `<img src="${thumbUrl(pin.id)}" alt=""><span class="clamp">A · ${esc(pin.name)}　请选择另一张照片右上角的对比按钮</span><button class="button" data-action="compare-focused" ${st.focus===pin.id || !st.focus?'disabled':''}>比较当前</button><button class="icon-button compact" data-action="unpin" aria-label="取消对比">${icon('close')}</button>` : '';
    for (const el of grid.querySelectorAll('.card')) {
      const active=el.dataset.id===st.pin;
      el.classList.toggle('pinned',active);
      const btn=el.querySelector('.pin');
      btn.classList.toggle('active',active); btn.setAttribute('aria-pressed',active);
      btn.innerHTML=icon(active?'check':'compare');
      btn.title=active?'取消对比':st.pin?'与已选照片对比':'加入对比';btn.setAttribute('aria-label',btn.title);
    }
  }
  function render(anchor=null) {
    buildRows();summary();tray();
    $('empty').hidden = true;
    if (!st.rows.length) {
      const picked=[...st.albumsOn].map(k=>st.albums.get(k)).filter(Boolean);
      if (picked.length && picked.every(n=>!counts(n)[0])) {
        if (picked.some(n=>counts(n)[1])) empty('照片尚未入库',st.progress.running?'文件夹已发现，扫描到这里后照片会自动出现。':'扫描尚未完成，点击「扫描更新」继续。',st.progress.running?'reload':'rescan',st.progress.running?'刷新进度':'扫描更新');
        else if (!$('recursive').checked && picked.some(n=>n.total || n.planned)) empty('照片在子文件夹中','开启「含子文件夹」即可一起查看。','include-children','含子文件夹');
        else empty('文件夹中没有支持的照片','空目录和只有视频等文件的目录也会显示在相册列表。','albums-clear','清空选择');
      } else if (st.all.length) empty('没有匹配的照片','试试切换状态、减少相册限制或更改文件名。','reset','查看全部照片');
      else if (st.progress.running) empty('正在建立照片库','首批照片处理完成后会显示在这里，你也可以点击刷新。','reload','刷新进度');
      else empty('还没有照片',st.progress.stage || '点击扫描更新，原片只读。','rescan','扫描更新');
    }
    reflow(anchor,true);
  }
  function reset() {
    st.filter='all';st.albumsOn.clear();st.expanded.clear();
    for (const key of reviewFilters) $(key).value='';
    $('subject-type').value = $('subject').value = $('eyes').value = $('topic').value = $('camera').value = $('search').value = $('album-search').value = '';
    st.anchors.clear();albums();render();
  }
  function focusCard(id,reveal=true) {
    if (!st.index.has(id)) return;
    st.focus = id;
    if (reveal) {
      const top=rowY(st.index.get(id)),bottom=top+layout.step-layout.gap;
      const height=scroller.clientHeight;
      if (top<scroller.scrollTop || bottom-top>height) scroller.scrollTop=top;
      else if (bottom>scroller.scrollTop+height) scroller.scrollTop=bottom-height;
    }
    paintWindow();
  }
  function moveCard(delta) {
    const i = inView(st.focus)?st.index.get(st.focus)+delta:firstVisible();
    const a = st.rows[Math.min(st.rows.length-1,Math.max(0,i))];
    if (a) focusCard(a.id);
  }
  function expandGroup(id) {
    const a = st.map.get(id);if (!a) return;
    const g = groupId(a);
    const i=st.index.get(id),offset=rowY(i)-scroller.scrollTop;
    if (st.expanded.has(g)) st.expanded.delete(g);else st.expanded.add(g);
    const lead = st.matchingGroups.get(g)[0];
    render({id:st.expanded.has(g)?id:lead.id,i,offset,focused:true});
  }
  function pinPhoto(id) {
    if (id === st.pin || !id) st.pin = null;
    else if (st.pin) { const other = st.pin;st.pin = null;tray();openViewer(other,id);return; }
    else st.pin = id;
    tray();
  }
  const cap = (n,min,max) => Math.max(min,Math.min(max,n));
  function viewerFlow(id) {
    return st.index.has(id) ? st.rows.map(a => a.id) : [id,...st.rows.map(a => a.id)];
  }
  function openViewer(id,other=null,flow=null) {
    if (!st.map.has(id)) return;
    const two = other && other!==id && st.map.has(other);
    vw.ids = two ? [id,other] : [id];vw.active = two?1:0;
    vw.flow = flow || viewerFlow(id);
    for (const x of vw.ids) if (!vw.flow.includes(x)) vw.flow.push(x);
    if (!box.open) box.showModal();
    $('inspector').hidden = !vw.info;
    drawPanes();
  }
  function closeViewer() {
    if (!box.open) return;
    const a=current();box.close();
    $('panes').replaceChildren(); $('strip').replaceChildren();vw.state=[];
    if (a && !st.index.has(a.id) && st.matchingGroups.get(groupId(a))?.includes(a)) {
      st.expanded.add(groupId(a));render(snapshot());
    }
    if (a && st.index.has(a.id)) focusCard(a.id);
    else {st.focus=null;paintWindow();}
    if (st.needsRefresh && !st.saving) load();
  }
  function selectPane(i) {
    if (!vw.ids[i] || vw.active===i) return;
    vw.active=i;viewerMeta();
  }
  function navigate(delta) {
    const index=vw.flow.indexOf(vw.ids[vw.active]);
    if (vw.flow.length===2 && vw.ids.length===2) { selectPane(1-vw.active);return; }
    for (let i=index+delta;i>=0 && i<vw.flow.length;i+=delta) {
      const id=vw.flow[i];if (!vw.ids.includes(id) && st.map.has(id)) { viewerSelect(id);return; }
    }
    toast(delta<0?'已经是第一张':'已经是最后一张',1200);
  }
  function viewerSelect(id) {
    if (!st.map.has(id)) return;
    if (vw.ids.includes(id)) { selectPane(vw.ids.indexOf(id));return; }
    if (!vw.flow.includes(id)) vw.flow.splice(vw.flow.indexOf(vw.ids[vw.active])+1,0,id);
    vw.ids[vw.active]=id;
    if (vw.ids.length===2) {
      const linkFrom = vw.sync ? vw.state[1-vw.active] : null;
      initPane(vw.active,linkFrom);
      viewerMeta();
    } else drawPanes();
  }
  function compare() {
    const a=current();if (!a) return;
    if (!viewerOpen()) { pinPhoto(a.id);return; }
    if (vw.ids.length>1) { openViewer(a.id,null,vw.flow);return; }
    if (st.pin && st.pin!==a.id) { const first=st.pin; st.pin=null;tray();openViewer(first,a.id);return; }
    const group=getGroup(a);
    if (group.length>1) {
      const other=group.find(x=>x.id!==a.id);
      openViewer(a.id,other.id,group.map(x=>x.id));
    } else {
      closeViewer();st.pin=a.id;tray();toast('已选 A，点击另一张照片右上角的对比按钮');
    }
  }
  function actualFit(s) {
    if (!s?.img.naturalWidth || !s.pane.clientWidth) return 1;
    return Math.min(s.pane.clientWidth/s.img.naturalWidth,s.pane.clientHeight/s.img.naturalHeight,1);
  }
  function transform(s) {
    if (!s?.img.naturalWidth || !s.pane.isConnected) return;
    const fit=actualFit(s), w=s.img.naturalWidth*fit*s.z, h=s.img.naturalHeight*fit*s.z;
    const dx=Math.max(0,(w-s.pane.clientWidth)/2),dy=Math.max(0,(h-s.pane.clientHeight)/2);
    s.x=cap(s.x,-dx/w,dx/w);s.y=cap(s.y,-dy/h,dy/h);
    s.img.style.width=`${w}px`;s.img.style.height=`${h}px`;
    s.img.style.transform=`translate(${w*s.x}px,${h*s.y}px)`;
    if (s.frame) {
      const [x,y,u,v]=s.rect;
      Object.assign(s.frame.style,{
        left:`${s.pane.clientWidth/2+w*(s.x+x-.5)}px`,top:`${s.pane.clientHeight/2+h*(s.y+y-.5)}px`,
        width:`${w*(u-x)}px`,height:`${h*(v-y)}px`
      });
    }
    s.pane.style.cursor=s.z>1.001?'grab':'zoom-in';
    if (s===vw.state[vw.active]) $('zoom-size').textContent=s.z<=1.001?'适应':`${Math.round(100*fit*s.z)}%`;
  }
  function paint(s) {
    transform(s);
    if (vw.sync) for (const other of vw.state) if (other!==s && other) {
      Object.assign(other,{z:s.z,x:s.x,y:s.y});transform(other);
    }
  }
  function zoom(factor,anchor=null) {
    const s=vw.state[vw.active];if (!s?.img.naturalWidth) return;
    const fit=actualFit(s), z=cap(factor==='fit'?1:factor==='one'?1/fit:s.z*factor,1,Math.max(12,2/fit));
    if (anchor) {
      const rect=s.pane.getBoundingClientRect();
      s.x+=(anchor.clientX-rect.left-rect.width/2)*(1/z-1/s.z)/(s.img.naturalWidth*fit);
      s.y+=(anchor.clientY-rect.top-rect.height/2)*(1/z-1/s.z)/(s.img.naturalHeight*fit);
    }
    if (z<=1.001) {
      s.x=s.y=0;
      for (const pane of vw.sync?vw.state:[s]) {pane.frame?.remove();pane.frame=null;}
    }
    s.z=z;paint(s);
  }
  function initPane(i,linked=null) {
    const a=st.map.get(vw.ids[i]),pane=$('panes').children[i];
    const state={pane,z:linked?.z||1,x:linked?.x||0,y:linked?.y||0};vw.state[i]=state;
    const label=vw.ids.length>1?`<div class="tag"><b>${i?'B':'A'}</b><span class="clamp">${esc(a.name)}</span><span class="pane-score">${a.ok?Math.round(score(a)):'—'} 分</span></div>`:'';
    pane.innerHTML=`<img alt="${esc(a.name)}" draggable="false">${label}<div class="loading">读取高清预览…</div>`;
    const status=pane.querySelector('.loading'),img=pane.querySelector('img');state.img=img;
    let fallback=false,drag=null;
    img.onload=()=>{
      if (vw.state[i]!==state) return;
      if (!fallback) status.hidden=true;
      transform(state);
    };
    img.onerror=()=>{
      if (vw.state[i]!==state) return;
      if (!fallback) { fallback=true;status.textContent='高清预览不可用 · 已显示缩略图';img.src=thumbUrl(a.id); }
      else { img.hidden=true;status.textContent='预览不可用，请检查原片'; }
    };
    if (a.ok) img.src=previewUrl(a.id);
    else {img.hidden=true;status.textContent='预览不可用，请检查原片';}
    pane.onpointerdown=e=>{
      if (e.button!==0) return;
      selectPane(i);drag={x:e.clientX,y:e.clientY,px:state.x,py:state.y,id:e.pointerId};
      pane.setPointerCapture(e.pointerId);
    };
    pane.onpointermove=e=>{
      if (!drag || e.pointerId!==drag.id || !img.naturalWidth || state.z<=1) return;
      const factor=actualFit(state)*state.z;
      state.x=drag.px+(e.clientX-drag.x)/(img.naturalWidth*factor);
      state.y=drag.py+(e.clientY-drag.y)/(img.naturalHeight*factor);
      paint(state);pane.style.cursor='grabbing';
    };
    pane.onpointerup=pane.onpointercancel=pane.onlostpointercapture=()=>{drag=null;transform(state);};
    pane.ondblclick=e=>{ selectPane(i);zoom(state.z>1.001?'fit':actualFit(state)<.99?'one':2,e); };
    pane.onwheel=e=>{e.preventDefault();selectPane(i);zoom(e.deltaY>0 ? .83 : 1.2,e);};
  }
  function drawPanes() {
    vw.state=[];
    $('panes').classList.toggle('comparing',vw.ids.length===2);
    $('panes').innerHTML=vw.ids.map(()=>'<div class="pane"></div>').join('');
    vw.ids.forEach((_,i)=>initPane(i));viewerMeta();
  }
  function thumb(a) {
    const active=a.id===vw.ids[vw.active],other=vw.ids.includes(a.id);
    const state=a.mark===1?'P':a.mark===-1?'X':a.backed?'已备':flagMap.get(laneKey())[3](a)?'荐':'';
    return `<button class="thumb${active?' active':other?' second':''}" data-action="select-photo" data-id="${esc(a.id)}" title="${esc(a.name)} · ${scoreTitle()} ${Math.round(score(a))}">${a.ok?`<img src="${thumbUrl(a.id)}" alt="${esc(a.name)}" loading="lazy" draggable="false">`:icon('large')}${state?`<span class="corner">${state}</span>`:''}</button>`;
  }
  const focusText=n=>Number.isFinite(n)?`${n} 分 · ${n<limits[$('strictness').value].focus?'偏软':'清晰'}`:'未知';
  function momentReview(a,group) {
    const m=a.moment,burst=group.length>1;
    if (!burst && !m?.groupPhoto) return '';
    const best=group.find(burstBest),other=best===a?group.find(x=>x!==a):best;
    const people=m?.groupPhoto?`<p class="people-count">合照候选 · 检出 ${num(m.total)} 张脸<br><b>睁眼 ${num(m.open)}</b>　<span class="${m.closed?'risk':''}">疑似闭眼 ${num(m.closed)}</span>　待确认 ${num(m.unknown)}</p>`:'';
    return `<section class="moment-review"><div class="line">
      <h3>${burst?burstBest(a)?'连拍首选':`连拍第 ${num(a.rank)} 名`:'多人复核'}</h3>
      ${burst?`<span class="muted">共 ${num(group.length)} 张</span>${Number.isFinite(m?.score)?`<b class="moment-score" title="组内瞬间评分">瞬间 ${num(m.score)}</b>`:''}`:''}</div>
      ${people}
      ${m?.reasons?.length?`<p>${esc(m.reasons.join(' · '))}</p>`:!m?'<p>暂无瞬间分析，请扫描更新。</p>':''}
      ${burst?`<p class="smallprint">${m?.usesNative?'已采用原片复查结果':'按预览评估'}${m?.closeCall?' · 差距较小，建议对比':''}。下方含筛选外的同组照片。</p>
        <div class="group-grid">${group.map((x,i)=>`<div class="moment-thumb">${thumb(x)}<span>${i===0 && best===x?'首选':'#'+num(x.rank)}</span></div>`).join('')}</div>
        ${other?`<button class="button" data-action="compare-best">${icon('compare')}${best===a?'与第二名对比':'与首选对比'}</button>`:''}
        <button class="button" data-action="group-view">浏览本组全部照片</button>`:''}
      </section>`;
  }
  function issueReview({issues,issueNotes}={}) {
    if (!issues?.length) return '';
    return `<section class="issue-review"><h3>${icon('review')}${esc(issues.join(' · '))}</h3>
      ${issueNotes?.length?`<p>${esc(issueNotes.join('；'))}</p>`:''}
      <p class="smallprint">仅提示风险，请核对原片，不会自动排除。</p></section>`;
  }
  function nativeReview(r,count) {
    const field=(key,value)=>`<dt>${key}</dt><dd>${esc(value)}</dd>`;
    const prefix=r?.native?'原片':'预览';
    const measured=r?`<dl class="specs">
      ${field('来源',r.source)}${field('尺寸',`${num(r.width)} × ${num(r.height)}`)}${field('区域',r.label)}
      ${field(prefix+'清晰度',focusText(r.sharp))}
      ${Number.isFinite(r.eye) || r.eyeScores?.some(Number.isFinite)?`${field(prefix+'眼睛对焦',focusText(r.eye))}${field('画面左眼',focusText(r.eyeScores?.[0]))}${field('画面右眼',focusText(r.eyeScores?.[1]))}`:''}
      </dl>${r.note?`<p>${esc(r.note)}</p>`:''}
      ${r.crop?`<button class="button" data-action="crop">${icon('large')}${r.native?'局部原尺寸 · JPEG 取样':'局部预览取样'}</button>`:''}
      ${validBox(r.box)?`<button class="button" data-action="native-zoom">${icon('plus')}在预览图定位复查区域</button>`:''}`:'';
    return `<section class="native-review"><div class="line"><h3>原片复查</h3><span class="muted">${r?r.native?'已复查':'仅预览':'未复查'}</span></div>
      ${measured}
      <div class="native-actions"><button class="button" data-action="review-one">${r?'重新复查':'复查本张'}</button>
      ${count>1?`<button class="button" data-action="review-group" ${count>10?'disabled':''}>整组复查 · ${num(count)}</button>`:''}</div>
      <p class="smallprint">RAW 解码可能较慢。${count>1?'整组含筛选外照片，最多 10 张。只有全组数据可比时才用原片分调整组内排名。':'原片分与预览分分开显示。'}</p></section>`;
  }
  function openCrop() {
    const a=current(),r=a?.insights?.nativeReview;
    if (!r?.crop || !viewerOpen()) return;
    popup(r.native?'局部原尺寸 · JPEG 取样':'局部预览取样',`<p>${esc(a.name)} · ${esc(r.label)}</p>
      <div class="crop-scroll" tabindex="0" aria-label="局部取样，可滚动查看"><img alt="正在读取局部取样…"></div>
      <p>${num(r.crop.width)} × ${num(r.crop.height)} px · 1:1，可滚动查看</p>
      ${r.crop.split===true?'<p>左右眼分区并排 · 中间为分隔线</p>':''}`);
    const img=pop.querySelector('.crop-scroll img');
    img.onload=()=>{const frame=img.parentElement;frame.scrollLeft=(frame.scrollWidth-frame.clientWidth)/2;};
    img.onerror=()=>{img.parentElement.textContent='局部图不可用，请重新复查。';};
    img.src='/crop/'+encodeURIComponent(a.id);
  }
  async function reviewNative(wholeGroup) {
    const a=current();
    if (!a?.ok || !viewerOpen() || pop.open) return;
    if (st.loading || st.saving || st.copying || st.progress.running) return toast('请等待扫描或当前操作完成后再复查');
    const photos=wholeGroup?getGroup(a):[a];
    if (photos.length>10) return toast('整组最多复查 10 张，请改为单张复查');
    const ids=photos.map(x=>x.id);
    st.copying=true;st.revision++;controls();
    popup(`正在复查 ${num(ids.length)} 张照片`,`<p>RAW 解码可能较慢，请保持窗口打开。原片不会被修改。</p>
      <p id="review-time" class="numeric">已等待 0 秒</p><progress aria-label="正在复查原片"></progress>`, '<button class="button" disabled>请稍候…</button>');
    const clock=$('review-time'),start=Date.now(),timer=setInterval(()=>{clock.textContent=`已等待 ${num(Math.floor((Date.now()-start)/1000))} 秒`;},1000);
    const close=pop.querySelector('[data-action="close-pop"]');close.disabled=true;
    const errors=[];
    let data,refreshed=false,completed=0;
    try {
      data=await api('/api/native-review',{ids});
      for (const p of photos) {
        const result=data.results?.find(x=>x.id===p.id);
        if (result?.review) completed++;
        else errors.push(`${p.name}：${result?.error || '未返回复查结果'}`);
      }
    } catch (err) {errors.push(err.message);}
    finally {
      try {
        refreshed=await load(false,true);
      } finally {
        clearInterval(timer);st.copying=false;close.disabled=false;controls();schedule();
      }
    }
    if (refreshed) {
      // Rebuild cards now that writes are unlocked. Preserve each active image,
      // even if a new best frame removed it from the contact sheet filter.
      reflow(snapshot(),true);
      const members=getGroup(st.map.get(a.id) || a).map(x=>x.id);
      const wasGroup=vw.flow.length===members.length && members.every(id=>vw.flow.includes(id));
      vw.flow=wasGroup?members:vw.flow.filter(id=>st.map.has(id));
      if (vw.ids.some(id=>!st.map.has(id))) {
        if (st.map.has(a.id)) openViewer(a.id,null,vw.flow);
        else {closeViewer();errors.push('照片已不在图库中。');}
      } else viewerMeta();
      $('inspector').querySelector('.native-review')?.scrollIntoView({block:'start'});
    } else errors.push('图库刷新失败，请手动刷新核对。');
    const summary=`已复查 ${num(completed)} / ${num(ids.length)} 张${completed>0 && data?.ranked===false?' · 后台排序中，请稍后刷新':''}`;
    if (errors.length) popup('复查结果待确认',`<p>${summary}</p><ul>${errors.map(s=>`<li>${esc(s)}</li>`).join('')}</ul><p>若有旧结果，仅代表上次复查；文件变化请重扫。</p>`);
    else {pop.close();toast(summary,data.ranked===false?6000:3000);}
  }
  function subjectReview(t) {
    if (!t) return `<section class="subject-review"><h3>主体复核</h3><p>${t===null?'未定位主体，清晰度与曝光回退全图。':'尚无主体分析，请扫描更新。'}</p></section>`;
    const level=limits[$('strictness').value];
    const reading=(label,key,value)=>`<dt>${label}</dt><dd class="${subjectMatch(t,key,level)?'risk':''}">${value}</dd>`;
    const percent=(n,warning)=>Number.isFinite(n)?`${n}%${n>level.exposure?' · '+warning:''}`:'未知';
    return `<section class="subject-review"><h3>预览主体 · ${esc(t.label || '未分类')}</h3>
      <dl class="specs">${reading('主体清晰度','soft',focusText(t.sharp))}${reading('眼睛对焦','eye-soft',focusText(t.eye))}
        ${reading('暗部占比','dark',percent(t.dark,'过暗'))}${reading('过曝占比','bright',percent(t.bright,'过曝'))}
        <dt>检测置信度</dt><dd>${Number.isFinite(t.confidence)?Math.round(t.confidence*100)+'%':'未知'}</dd></dl>
      ${validBox(t.box)?`<button class="button" data-action="subject-zoom">${icon('plus')}定位主体</button>`:''}
      <p class="smallprint">${esc($('strictness').selectedOptions[0].textContent)}阈值 · ${t.label==='主脸'?'双眼可判断时取较清晰一眼。':''}依据预览细节估计，并非相机对焦点。</p></section>`;
  }
  function faceReview({people,detected}={}) {
    if (!people?.length) return '';
    return `<section class="face-review"><h3>人像复核 · 检出 ${num(detected)} 张脸</h3>
      <p>点击放大面部${detected>people.length?` · 另有 ${num(detected-people.length)} 张脸未检查`:''}</p>
      ${people.map((p,i)=>`<button data-action="face-zoom" data-index="${i}">${i?`人脸 ${i+1}`:'主脸'} · <b class="${p.state==='疑似闭眼'?'warning':''}">${esc(p.state)}</b>
        <small>${esc(p.why || p.focus || (p.state==='睁眼'?'眼部细节未评估':'请核对表情'))}</small>
        ${Array.isArray(p.eyeScores)?`<small>画面左眼：${focusText(p.eyeScores[0])}<br>画面右眼：${focusText(p.eyeScores[1])}</small>`:''}</button>`).join('')}</section>`;
  }
  function validBox(rect) {
    return Array.isArray(rect) && rect.length===4 && rect.every(n=>Number.isFinite(n) && n>=0 && n<=1) && rect[2]>rect[0] && rect[3]>rect[1];
  }
  function zoomRegion(rect,showFrame=false) {
    const s=vw.state[vw.active];
    if (!validBox(rect)) return toast('没有可用的定位框');
    if (!s?.img.naturalWidth) return toast('请等预览加载完成');
    if (matchMedia('(max-width:940px)').matches) {vw.info=false;viewerMeta();}
    s.frame?.remove();s.frame=null;
    if (showFrame) {
      s.rect=rect;s.frame=document.createElement('div');s.frame.className='subject-frame';
      s.pane.append(s.frame);
    }
    const [x,y,u,v]=rect,fit=actualFit(s);
    const scale=Math.min(s.pane.clientWidth/((u-x)*s.img.naturalWidth),s.pane.clientHeight/((v-y)*s.img.naturalHeight));
    s.z=cap(.72*scale/fit,1,Math.max(12,2/fit));
    s.x=.5-(x+u)/2;s.y=.5-(y+v)/2;paint(s);
  }
  function viewerMeta() {
    const a=current();if (!a || !box.open) return;
    const group=getGroup(a),two=vw.ids.length>1,index=vw.flow.indexOf(a.id);
    $('view-name').textContent=a.name;$('view-name').title=a.path;
    $('view-position').textContent=`${num(index+1)} / ${num(vw.flow.length)}`;
    $('compare').innerHTML=icon('compare')+(two?'退出对比':st.pin && st.pin!==a.id?'对比已选':group.length>1?'同组对比':'选作对比');
    $('compare').setAttribute('aria-pressed',two);
    $('details-button').setAttribute('aria-pressed',vw.info);
    $('link-zoom').hidden=!two;$('link-zoom').setAttribute('aria-pressed',vw.sync);
    $('view-marks').innerHTML=[1,-1,0].map(m=>markButton(a,m,true)).join('');
    for (const [i,s] of vw.state.entries()) {
      s.pane.classList.toggle('active',i===vw.active);transform(s);
      const label=s.pane.querySelector('.pane-score'),item=st.map.get(vw.ids[i]);
      if (label && item) label.textContent=`${burstBest(item)?'首选 · ':''}${item.ok?Math.round(score(item)):'—'} 分`;
    }
    if (!vw.state[vw.active]?.img.naturalWidth) $('zoom-size').textContent='适应';
    const start=Math.max(0,Math.min(index-9,vw.flow.length-19));
    $('strip').innerHTML=vw.flow.slice(start,start+19).map(id=>thumb(st.map.get(id))).join('');
    const active=$('strip').querySelector('.active');
    if (active) $('strip').scrollLeft=active.offsetLeft-$('strip').offsetLeft-($('strip').clientWidth-active.offsetWidth)/2;
    const detail=$('inspector'); detail.hidden=!vw.info;
    const metric=(label,score)=>`<div class="metric"><span>${label}</span><meter min="0" max="100" value="${cap(+score||0,0,100)}"></meter><b>${score==null || !a.ok?'—':Math.round(+score || 0)}</b></div>`;
    const groupAvailable=group.some(batchEligible);
    const ref=a.pref!=null?'偏好融合了逐张标记和参考图。':a.style!=null?`暂无学习分，使用 ${num(st.refs)} 张修图参考的相似度。`:'无参考分，仍可手动精选。';
    const why=(lanes.get(st.filter)?.[2] || '清晰 36% · 曝光 22% · 对比 12% · 偏好 30%。')+' 清晰度和曝光有主体时以局部为主，无主体时回退全图。';
    const params=[['日期',a.date],['机身',a.camera],['参数',a.exif],['容量',size(a.bytes)]];
    if (a.mark) params.push(['标记来源',a.origin==='batch'?'批量精选':a.origin==='legacy'?'旧版标记':'逐张标记']);
    const audit=new Map([['valid','核验通过'],['missing','文件缺失'],['changed','内容变化']]);
    if (a.checkState || a.backed) params.push(['备份核验',audit.get(a.checkState)||'未核验']);
    if (a.checkState && +a.checkedAt>0) params.push(['核验时间',new Date(+a.checkedAt*1000).toLocaleString('zh-CN')]);
    const tags=[...lanes.keys()].filter(k=>flagMap.get(k)[3](a));
    const primary=a.mark===-1?'excluded':a.backed?'saved':a.mark===1?'chosen':tags.includes(st.filter)?st.filter:tags[0];
    detail.innerHTML=`<div class="line">${badge(a,'tag')}${tags.filter(k=>k!==primary).map(k=>`<span class="tag ${k}">${flagMap.get(k)[1]}</span>`).join('')}${a.backed && a.mark===1?'<span class="tag chosen">已精选</span>':''}${two?`<b class="muted">${vw.active?'B':'A'} 片</b>`:''}</div>
      <h2>${esc(a.name)}</h2><div class="path">${esc(a.album || '根目录')}</div>
      ${issueReview(a.insights || {})}
      ${momentReview(a,group)}
      ${a.ok?nativeReview(a.insights?.nativeReview,group.length):''}
      ${a.ok?subjectReview(a.insights?.target):''}
      ${faceReview(a.insights || {})}
      ${a.insights?.topic?`<section class="diagnosis"><h3>${icon('spark')}画面分析 · ${esc(a.insights.topic)}</h3><p>${esc(a.insights.detail)}</p>${(a.insights.flags||[]).map(flag=>`<span>${esc(flag)}</span>`).join('')}</section>`:''}
      <div class="rule"></div><div class="line"><h3>${scoreTitle()}</h3><span class="total-score numeric">${a.ok?Math.round(score(a)):'—'}</span></div>
      <p>${esc(a.reason || (a.ok?'暂无推荐说明。':'请检查原片是否可读。'))}</p>
      ${metric('清晰度',a.sharp)}${metric('曝光',a.exposure)}${metric('参考相似度',a.style)}${metric('学习偏好',a.pref)}
      <p class="smallprint">${why} ${ref}</p><div class="rule"></div>
      <h3>拍摄信息</h3><dl class="specs">${params.map(([label,text])=>`<dt>${label}</dt><dd>${esc(text || '未记录')}</dd>`).join('')}</dl>
      ${group.length>1 && groupAvailable?'<button class="button" data-action="group-batch">精选本组未标记推荐</button>':''}
      <button class="button" data-action="use-pin">${icon('compare')}选作 A，返回图库选 B</button>
      <p class="smallprint">${two?'点击 A 或 B 切换操作对象。':''}滚轮缩放 · 拖动平移 · 双击切换 1:1。查看的是预览图，不是 RAW 解码原图。</p>`;
    detail.scrollTop=0;
  }
  function updateMarks(changes) {
    const membership=flagMap.get(st.filter)[3];
    if (changes.some(a=>membership(a)!==!!st.matchingGroups.get(groupId(a))?.includes(a))) {
      render(snapshot());
    } else {
      st.recommend=st.matches.filter(batchEligible);
      const dirty=new Set(changes.map(a=>a.id));
      for (const el of grid.querySelectorAll('.card')) {
        const a=st.map.get(el.dataset.id);
        if (!a) continue;
        if (dirty.has(a.id)) el.outerHTML=card(a,st.index.get(a.id));
      }
      summary();
    }
    if (viewerOpen()) viewerMeta();
  }
  // Queue mark writes so a quick sequence such as P → X → U always settles in order.
  function mark(ids,value,source='manual',channel) {
    if (st.copying || !ids.length) return;
    const rows=[...new Set(ids)].map(id=>st.map.get(id)).filter(Boolean).filter(a=>source==='batch' ? batchEligible(a) : a.mark!==value || (value!==0 && a.origin!=='manual'));
    if (!rows.length) return;
    const rev=++st.revision;
    const origin=value===0?'':source;
    for (const a of rows) {
      if (a.persisted===undefined) a.persisted={mark:a.mark,origin:a.origin};
      a.mark=value;a.origin=origin;a.revision=rev;
    }
    st.saving++;updateMarks(rows);
    st.queue=st.queue.then(async()=>{
      let failed=false;
      try {
        const result=await api('/api/mark',{ids:rows.map(a=>a.id),mark:value,source,lane:channel});
        for (const a of rows) a.persisted={mark:value,origin};
        learning(result.learning);schedule();
        if (source==='batch') toast(`已批量精选 ${num(rows.length)} 张，不自动参与学习`);
        else if (value && (rows[0].ref || !rows[0].ok)) toast('标记已保存。修图参考或无有效特征照片不参与学习。');
      } catch(err) {
        failed=true;
        for (const a of rows) if (a.revision===rev) Object.assign(a,a.persisted);
        toast(`${source==='batch'?'批量操作未确认，已撤回本页修改':'标记保存失败'}：${err.message}。请刷新核对。`,7000);
      } finally {
        st.saving--;st.revision++;
        if (failed) updateMarks(rows);
        controls();
      }
    });
  }
  function batchPrompt(groupOnly=false) {
    if (st.saving || st.copying) {toast('请等待上一项操作完成');return;}
    // An immediate click after typing must use the visible query, not the previous result set.
    if (!groupOnly && filterTimer) { clearTimeout(filterTimer);filterTimer=null;render(); }
    const rows=groupOnly?getGroup(current()).filter(batchEligible):st.recommend;
    if (!rows.length) {toast('没有未标记的推荐照片');return;}
    batchRequest={ids:rows.map(a=>a.id),lane:lane()};
    const scope=groupOnly?'当前连拍组（含筛选外的组员）':`${st.albumsOn.size?`已选 ${num(st.albumsOn.size)} 个相册`:'全部相册'} · ${flagMap.get(st.filter)[1]}${$('camera').value?' · '+esc($('camera').value):''}${$('search').value?' · 文件名含 '+esc($('search').value):''}（含折叠和未滚动到的照片）`;
    popup('批量标记为精选',`<div class="stat"><b>${num(rows.length)} 张</b> ${size(sum(rows))}</div><p>范围：${scope}</p><p>仅将<b>${flagMap.get(laneKey())[1]}</b>中未标记、未备份且可预览的照片设为 P。批量标记不自动参与学习。此操作不会复制或删除原片。</p>`, '<button class="button" data-action="close-pop">取消</button><button class="button primary" data-action="confirm-batch">确认精选</button>');
  }
  async function recycle(confirm=false) {
    if (st.filter!=='excluded' || st.loading || st.copying || st.saving || st.progress.running) return;
    if (filterTimer) {clearTimeout(filterTimer);filterTimer=null;render();}
    const ids=st.matches.map(a=>a.id);
    if (!ids.length) return;
    const request=recycleRequest;
    recycleRequest=null;
    if (confirm && (!request || request.ids.join()!==ids.join())) {popup('范围已变化','请重新核对删除清单。');return;}
    st.copying=true;st.revision++;controls();
    popup(confirm?'正在移入回收站':'正在核对原片', '<p>请保持窗口打开，不要断开磁盘。</p><progress></progress>','<button class="button" disabled>请稍候…</button>');
    let data,error;
    try {data=await api(confirm?'/api/recycle':'/api/recycle-plan',confirm?request:{ids});}
    catch(err){error=err;}
    finally {
      if (confirm) await load(false,true);
      st.copying=false;controls();
      if (confirm) render(snapshot());
    }
    if (error) {popup(confirm?'请核对回收站和原片':'未执行删除',`<p>${esc(error.message)}</p>${confirm?'<p>请扫描更新后再操作。</p>':''}`);return;}
    if (confirm) {
      popup(data.problem?'已停止，请核对文件':'已移入回收站',`<p>完整处理 ${num(data.done)} / ${num(ids.length)} 张，共移入 ${num(data.moved)} 个文件。</p>${data.problem?`<p>${esc(data.problem)}</p><p>部分关联文件可能已移入回收站，请核对后扫描更新。</p>`:''}<p>如需还原，请在 Windows 回收站还原原片及关联文件，再点「扫描更新」。</p>`);
      return;
    }
    recycleRequest={ids,ticket:data.ticket};
    popup('删除已排除的原片？',`<div class="stat"><b>${num(ids.length)} 张</b>${num(data.files.length)} 个文件 · ${size(data.bytes)}</div>
      <p>将当前筛选的全部已排除照片移入 Windows 回收站，包含折叠连拍和未滚动到的照片。已配对的 RAW、JPEG 和修图文件一并处理，不动备份。</p>
      <p>图库：${esc(st.source)}</p><div class="file-list">${esc(data.files.join('\n'))}</div>
      ${data.kept.length?`<p>保留共享的关联文件：</p><div class="file-list">${esc([...new Set(data.kept)].join('\n'))}</div>`:''}
      <p>这会从磁盘原位置移走文件，不能用 U 撤回。请确认重要原片已有备份。</p>`, '<button class="button" data-action="close-pop">取消</button><button class="button recycle" data-action="confirm-recycle">确认移入回收站</button>');
    $('pop-actions').firstElementChild.focus();
  }
  function askBackup() {
    if (st.saving || st.copying || !st.waiting.length) return;
    if (st.loading) { toast('图库刷新中，请稍候重试');return; }
    if (st.free==null) {popup('备份目录不可用',st.destination?`<p>请连接原备份盘并刷新图库：${esc(st.destination)}</p>`:'<p>请先退出光选启动器，重新打开时选择备份目录。已有标记会保留。</p>');return;}
    const rows=st.waiting,bytes=sum(rows),low=st.free<bytes+256*1024*1024;
    backupRequest=rows.map(a=>a.id);
    const albumCount=new Set(rows.map(a=>a.album)).size;
    popup('确认备份精选',`<p style="overflow-wrap:anywhere">目标：<b>${esc(st.destination)}</b></p><div class="stat"><b>${num(rows.length)} 张精选</b> ${size(bytes)}<span class="fill"></span>${num(albumCount)} 个相册</div>
      <p>将复制<b>所有相册</b>中已手动确认 P 标且尚未备份的照片，不受当前筛选限制。仅有推荐、未标记的照片不会复制。</p>
      <p>原片与同名的 NEF、DNG、JPG、XMP 等关联文件（如有）一同复制，保留原目录结构。不会移动原片，也不会覆盖目标盘已有文件；同名内容不同时会报告冲突。</p>
      <p>当前可用 <b>${size(st.free)}</b>，预留 256 MiB。${low?'剩余空间不足，请先释放空间或减少精选数量。':'备份期间请不要断开硬盘。'}</p>`, `<button class="button" data-action="close-pop">取消</button><button class="button primary" data-action="confirm-backup" ${low?'disabled':''}>确认复制 ${num(rows.length)} 张</button>`);
  }
  async function backup() {
    if (st.copying || st.saving || !backupRequest?.length) return;
    const ids=backupRequest;backupRequest=null;st.copying=true;st.revision++;summary();
    popup('正在备份',`<p>正在复制 ${num(ids.length)} 张精选及关联文件。请保持本页打开，完成后会刷新备份状态。</p><progress aria-label="正在复制"></progress>`,'<button class="button" disabled>请稍候…</button>');
    pop.querySelector('[data-action="close-pop"]').disabled=true;
    let result,error;
    try { result=await api('/api/backup',{ids}); }
    catch(err) { error=err; }
    finally {
      await load(false,true);st.copying=false;render(snapshot());
      pop.querySelector('[data-action="close-pop"]').disabled=false;
    }
    if (error) { popup('备份状态待确认',`<p>${esc(error.message)}</p><p>请先刷新图库核对备份状态，避免重复提交。</p>`);return; }
    const errors=Array.isArray(result.errors)?result.errors:[];
    popup(errors.length?'备份完成，有项目待检查':'备份完成',`<div class="stat"><b>已复制 ${num(result.copied||0)}</b> 已跳过 ${num(result.skipped||0)} · 错误 ${num(errors.length)}</div>${errors.length?`<p>未覆盖冲突文件，请检查下列项目：</p><ul>${errors.map(e=>`<li>${esc(e)}</li>`).join('')}</ul>`:''}<p>${$('system-error').hidden?'备份状态已刷新。':'图库刷新失败，请稍后手动刷新。'}原片保持不变。</p>`);
  }
  function askAction(action) {
    if (st.loading || st.copying || st.saving || !st.loaded) return;
    const verify=action==='verify';
    const message=verify?'核验全部已备份的照片及关联文件，不限当前筛选。只检查和更新状态，不会自动复制、覆盖或删除文件。大批量核验可能需要较长时间。':
      `将 <b>${num(st.learning?.legacy||0)} 个</b>有效旧版 P / X 标记作为个人偏好样本。旧标记可能包含历史批量操作，请确认它们代表你的口味。不会更改精选或备份状态。`;
    popup(verify?'核验备份':'纳入旧版标记',`<p>${message}</p>`,`<button class="button" data-action="close-pop">取消</button><button class="button primary" data-action="confirm-${action}">${verify?'开始核验':'确认纳入'}</button>`);
  }
  async function runAction(action) {
    if (st.loading || st.copying || st.saving) return;
    const verify=action==='verify';
    st.copying=true;st.revision++;controls();
    popup(verify?'正在核验备份':'正在纳入标记','<p>请保持此页打开，完成后会显示结果。</p><progress aria-label="正在处理"></progress>','<button class="button" disabled>请稍候…</button>');
    pop.querySelector('[data-action="close-pop"]').disabled=true;
    try {
      const r=await api('/api/'+action,{});
      if (verify) {
        await load(false,true);
        const errors=Array.isArray(r.errors)?r.errors:[];
        const refreshed=$('system-error').hidden;
        popup('备份核验完成',`<div class="stat"><b>已核验 ${num(r.checked)} 项</b> 通过 ${num(r.valid)} 项</div><p>缺失 ${num(r.missing)} · 变化 ${num(r.changed)} · 无法确认 ${num(r.unknown)}</p><p>${refreshed?'图库已刷新。':'请刷新图库核对结果。'}缺失的精选可重新备份。内容不同的文件不会被覆盖。</p>${errors.length?`<ul>${errors.map(e=>`<li>${esc(e)}</li>`).join('')}</ul>`:''}`);
      } else {
        learning(r.learning);
        for (const a of st.all) if (a.origin==='legacy' && a.ok && !a.ref && a.mark) a.origin='manual';
        popup('已纳入学习','<p>旧标记已纳入学习。学习完成后可刷新推荐，不影响当前浏览顺序。</p>');
      }
    } catch(err) {
      popup('操作未确认',`<p>${esc(err.message)}</p><p>请刷新图库核对状态。</p>`);
    } finally {
      st.copying=false;controls();schedule();
      pop.querySelector('[data-action="close-pop"]').disabled=false;
      reflow(snapshot(),true);
    }
  }
  function menu(show=!document.body.classList.contains('show-side')) {
    document.body.classList.toggle('show-side',show);
  }
  function command(action,d={}) {
    const id=d.id || current()?.id;
    switch(action) {
      case 'libraries':
        popup('返回图库管理',`<p>当前图库：<b>${esc(shortAlbum(st.source))}</b></p><p>将停止扫描与比选，关闭当前图库。已保存的标记会保留。可以切换图库、迁移偏好或恢复快照。</p>`, '<button class="button" data-action="close-pop">取消</button><button class="button primary" data-action="confirm-library">返回管理</button>');break;
      case 'confirm-library':
        if (st.saving || st.copying) {toast('请等待标记和备份完成');break;}
        api('/api/manage',{}).then(()=>{clearTimeout(st.timer);document.body.inert=true;document.body.textContent='已关闭当前图库，请在光选窗口中继续。';}).catch(err=>toast(err.message));break;
      case 'stop-scan':
        $('stop-scan').disabled=true;
        api('/api/stop',{}).then(()=>toast('正在停止扫描，已完成的批次会保留')).catch(err=>{$('stop-scan').disabled=false;toast(err.message);});break;
      case 'topic-clear':$('topic').value='';render();break;
      case 'eyes-clear':$('eyes').value='';render();break;
      case 'type-clear':$('subject-type').value='';render();break;
      case 'subject-clear':$('subject').value='';render();break;
      case 'review-clear':if (reviewFilters.includes(d.key)) {$(d.key).value='';render();}break;
      case 'face-zoom':zoomRegion(current()?.insights?.people?.[+d.index]?.box);break;
      case 'subject-zoom':zoomRegion(current()?.insights?.target?.box,true);break;
      case 'native-zoom':zoomRegion(current()?.insights?.nativeReview?.box,true);break;
      case 'crop':openCrop();break;
      case 'review-one':reviewNative(false);break;
      case 'review-group':reviewNative(true);break;
      case 'compare-best': {
        const a=current(),group=getGroup(a),other=burstBest(a)?group.find(x=>x!==a):group.find(burstBest);
        if (other) {
          if (matchMedia('(max-width:940px)').matches) vw.info=false;
          openViewer(other.id,a.id,group.map(x=>x.id));
        }
        break;
      }
      case 'menu':menu();break;
      case 'folders-jump':$('album-search').focus({preventScroll:true});$('album-count').closest('.album-head').scrollIntoView({block:'start'});break;
      case 'folder-toggle':
        if (!st.closedFolders.delete(d.path)) st.closedFolders.add(d.path);
        albums();break;
      case 'folders-toggle':
        if ([...st.albums.values()].some(n=>n.children.length && st.closedFolders.has(n.path))) st.closedFolders.clear();
        else for(const n of st.albums.values()) if(n.children.length) st.closedFolders.add(n.path);
        albums();break;
      case 'include-children':$('recursive').checked=true;albums();render();break;
      case 'reload':load(true);break;
      case 'rescan':
        if(st.loaded && !st.progress.running && !st.copying) {
          $('rescan').disabled=true;
          api('/api/scan',{}).then(()=>{st.progress={running:true,stage:'正在启动扫描'};setProgress();render(snapshot());schedule();})
            .catch(e=>{toast(e.message);controls();});
        }break;
      case 'help':showHelp();break;
      case 'close-pop':if (!st.copying) pop.close();break;
      case 'dismiss':$('intro').hidden=true;break;
      case 'filter':
        st.anchors.set(st.filter,snapshot());st.filter=d.filter;
        render(st.anchors.get(st.filter));menu(false);break;
      case 'reset':reset();menu(false);break;
      case 'albums-clear':st.albumsOn.clear();$('album-search').value='';albums();render();break;
      case 'album-remove':st.albumsOn.delete(d.album);albums();render();break;
      case 'camera-clear':$('camera').value='';render();break;
      case 'group':st.folded=!st.folded;st.expanded.clear();render(snapshot());break;
      case 'expand':expandGroup(id);break;
      case 'density': {
        const anchor=snapshot();setSize(d.size);reflow(anchor);
        break;
      }
      case 'view':focusCard(id,false);openViewer(id);break;
      case 'pin':pinPhoto(id);break;
      case 'unpin':pinPhoto(null);break;
      case 'compare-focused':if (id && st.pin && st.pin!==id) pinPhoto(id);break;
      case 'use-pin':closeViewer();st.pin=id;tray();break;
      case 'select-photo':viewerSelect(id);break;
      case 'view-prev':navigate(-1);break;
      case 'view-next':navigate(1);break;
      case 'group-view':openViewer(id,null,getGroup(current()).map(a=>a.id));break;
      case 'compare':compare();break;
      case 'zoom-in':zoom(1.35);break;
      case 'zoom-out':zoom(1/1.35);break;
      case 'fit':zoom('fit');break;
      case 'one':zoom('one');break;
      case 'details':vw.info=!vw.info;viewerMeta();requestAnimationFrame(()=>vw.state.forEach(transform));break;
      case 'sync':vw.sync=!vw.sync;$('link-zoom').setAttribute('aria-pressed',vw.sync);paint(vw.state[vw.active]);break;
      case 'close-view':closeViewer();break;
      case 'mark': {
        const a=st.map.get(id);if (!a) break;
        if (!viewerOpen()) focusCard(id,false);
        const m=Number(d.mark);mark([id],a.mark===m && a.origin==='manual'?0:m);break;
      }
      case 'batch':batchPrompt();break;
      case 'group-batch':batchPrompt(true);break;
      case 'confirm-batch':pop.close();if (batchRequest) mark(batchRequest.ids,1,'batch',batchRequest.lane);batchRequest=null;break;
      case 'adopt':case 'verify':askAction(action);break;
      case 'confirm-adopt':runAction('adopt');break;
      case 'confirm-verify':runAction('verify');break;
      case 'recycle':recycle();break;
      case 'confirm-recycle':recycle(true);break;
      case 'backup':askBackup();break;
      case 'confirm-backup':backup();break;
    }
  }
  document.addEventListener('click',e=>{
    const button=e.target.closest('button[data-action]');
    if (button && !button.disabled) { command(button.dataset.action,button.dataset);return; }
    const card=e.target.closest('.card');if (card) focusCard(card.dataset.id,false);
  });
  $('albums').addEventListener('change',e=>{
    const el=e.target;
    if (el.checked) st.albumsOn.add(el.value);else st.albumsOn.delete(el.value);
    const y=$('albums').parentElement.scrollTop;albums();$('albums').parentElement.scrollTop=y;render();
  });
  $('album-search').addEventListener('input',albums);
  $('recursive').addEventListener('change',()=>{albums();render();});
  $('camera').addEventListener('change',()=>render());
  $('topic').addEventListener('change',()=>render());
  $('eyes').addEventListener('change',()=>render());
  $('subject').addEventListener('change',()=>render());
  $('subject-type').addEventListener('change',()=>render());
  for (const key of reviewFilters) $(key).addEventListener('change',()=>render());
  $('strictness').addEventListener('change',setStrictness);
  $('order').addEventListener('change',()=>render());
  scroller.addEventListener('scroll',()=>{
    if (!layout.frame) layout.frame=requestAnimationFrame(()=>{layout.frame=0;paintWindow();});
  },{passive:true});
  grid.addEventListener('focusin',e=>{
    const el=e.target.closest('.card');
    if (el && st.focus!==el.dataset.id) focusCard(el.dataset.id,false);
  });
  const scrollObserver=new ResizeObserver(()=>{if (st.loaded) reflow(snapshot());});
  scrollObserver.observe(scroller);
  window.addEventListener('pagehide',saveSession);
  $('search').addEventListener('input',()=>{clearTimeout(filterTimer);filterTimer=setTimeout(()=>{filterTimer=null;render();},160);});
  $('grid').addEventListener('error',e=>{
    const b=e.target.closest('.photo-open');if (b) b.innerHTML=`<span class="missing">${icon('large')}暂无缩略图</span>`;
  },true);
  pop.addEventListener('cancel',e=>{ if (st.copying) e.preventDefault(); });
  box.addEventListener('cancel',e=>{ e.preventDefault();closeViewer(); });
  const resizeObserver=new ResizeObserver(()=>{if (viewerOpen()) vw.state.forEach(transform);});
  resizeObserver.observe($('panes'));
  document.addEventListener('keydown',e=>{
    if (!viewerOpen() && document.querySelector('dialog[data-duplicates][open]')) return;
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || pop.open) return;
    if (e.target.matches('input,select,textarea,[contenteditable]')) {
      if (e.key==='Escape' || e.key==='Enter') e.target.blur();
      return;
    }
    const k=e.key.toLowerCase();
    if (k==='escape') {
      if (!viewerOpen()) { if (document.body.classList.contains('show-side')) menu(false);else if (st.pin) pinPhoto(null); }
      return;
    }
    if (k==='?') {e.preventDefault();showHelp();return;}
    if (k==='/' && !viewerOpen()) {e.preventDefault();$('search').focus();return;}
    if (!viewerOpen() && document.body.classList.contains('show-side')) return;
    if (!viewerOpen() && ['arrowup','arrowdown','home','end'].includes(k)) {
      e.preventDefault();
      if (k==='home' || k==='end') focusCard(st.rows[k==='home'?0:st.rows.length-1]?.id);
      else moveCard(k==='arrowup'?-layout.cols:layout.cols);
      return;
    }
    if (k==='arrowleft' || k==='arrowright') {
      e.preventDefault();const dir=k==='arrowleft'?-1:1;
      if (viewerOpen()) navigate(dir);else moveCard(dir);return;
    }
    if (e.repeat) return;
    const a=current();
    if (!viewerOpen() && (!a || !inView(a.id))) {
      if (['p','x','u','c',' '].includes(k)) {
        e.preventDefault();moveCard(0);toast('先用方向键或点选照片，再按快捷键。');
      }
      return;
    }
    if (!a) return;
    if (k===' ' || (k==='enter' && !e.target.closest('button'))) {
      e.preventDefault(); if (viewerOpen()) closeViewer();else openViewer(a.id);return;
    }
    if (['p','x','u'].includes(k)) {e.preventDefault();mark([a.id],{p:1,x:-1,u:0}[k]);return;}
    if (k==='c') {e.preventDefault();compare();return;}
    if (viewerOpen() && ['+','=','-','0','1'].includes(k)) {
      e.preventDefault();zoom(k==='0'?'fit':k==='1'?'one':k==='-'?1/1.35:1.35);
    }
  });
  document.addEventListener('visibilitychange',()=>{if (!document.hidden && st.progress.running) schedule();});
  window.addEventListener('beforeunload',e=>{if (st.saving || st.copying) {e.preventDefault();e.returnValue='';}});
  load();
})();
