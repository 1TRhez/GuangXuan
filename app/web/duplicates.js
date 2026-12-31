'use strict';
(() => {
  const opener = document.getElementById('duplicates-open');
  if (!opener) return;
  const dialog = document.createElement('dialog');
  dialog.dataset.duplicates = '';
  dialog.setAttribute('aria-labelledby', 'du-title');
  dialog.innerHTML = `
    <div class="du-row"><h2 id="du-title">重复照片与连拍</h2><span class="fill"></span>
      <button type="button" class="icon-button" id="du-close" aria-label="关闭">×</button></div>
    <div class="du-row du-check">
      <div class="fill"><b role="status" id="du-stage"></b><p class="muted" id="du-note"></p></div>
      <button class="button primary" id="du-start">开始检查</button>
    </div>
    <progress id="du-progress" aria-label="检查进度" hidden></progress>
    <p id="du-alert" role="alert" hidden></p>
    <div class="du-row" id="du-options" hidden>
      <button class="button" data-kind="exact"></button><button class="button" data-kind="near"></button>
      <button class="button" data-kind="burst"></button><span class="fill"></span>
      <select id="du-filter" aria-label="筛选照片组"><option value="all">所有组</option>
        <option value="cross">跨相册</option><option value="different">关联文件有差异</option></select>
    </div>
    <p class="muted" id="du-explain"></p>
    <div id="du-list"></div><div id="du-pages" class="du-row"></div>
    <p class="muted du-foot">只读分组，不删除或合并照片。结果仅保留至本次退出，原片有变化请重新扫描并检查。</p>`;
  document.body.append(dialog);
  const $ = name => dialog.querySelector('#du-' + name);
  const node = (tag, cls, label) => {
    const el = document.createElement(tag);
    el.className = cls;
    if (label !== undefined) el.textContent = label;
    return el;
  };
  const button = (label, onClick, disabled=false) => {
    const el = node('button', 'button', label);
    el.disabled = disabled;
    el.onclick = onClick;
    return el;
  };
  const thumb = p => {
    if (!p.ok) return node('span', 'du-img', '无预览');
    const img = node('img', 'du-img');
    img.alt = ''; img.loading = 'lazy'; img.src = '/thumb/' + encodeURIComponent(p.id);
    return img;
  };
  const labels = {exact:'完全重复', near:'视觉近似', burst:'连拍'};
  const notes = {
    exact:'按主文件 SHA-256 一致分组，关联文件单独核验。即使主文件相同，修图记录或配套 JPEG 也可能不同。',
    near:'按画面指纹、色彩和 AI 特征查找近似候选，可能漏检或误判。每组完全重复照片只取一张参与。',
    burst:'沿用图库的同相册连拍分组，首张为技术评分推荐。无拍摄时间时按画面相似度推断，请留意不同表情。'
  };
  const side = {none:'无关联文件', same:'关联文件一致', different:'关联文件有差异', unknown:'关联文件未核实'};
  const size = bytes => `${bytes.toLocaleString('zh-CN')} B`;
  const call = body => window.gxPost('/api/duplicates', body);
  let generation, kind = 'exact', page = 0, running = false, version = 0, timer;

  function error(text='') {
    $('alert').textContent = text;
    $('alert').hidden = !text;
  }
  function pages(box, result, current, load) {
    box.replaceChildren();
    const n = Math.ceil(result.total / result.pageSize);
    if (n <= 1) return;
    box.append(button('上一页', () => load(current - 1), !current),
      node('span', 'muted', `${current + 1} / ${n}`), button('下一页', () => load(current + 1), current + 1 >= n));
  }
  function expand(item, group) {
    const grid = node('div', 'du-grid'), pager = node('div', 'du-row du-pager');
    const bar = node('div', 'du-row du-bar');
    const selection = node('span', 'fill'), compare = button('双图对比', async () => {
      compare.disabled = true;
      try {
        const state = await call({action:'status'});
        if (!dialog.open || !item.isConnected) return;
        if (!state.finished || state.generation !== generation) throw Error('图库已更新，请重新检查。');
        const flow = Array.from(new Set([a.id, b.id, ...members.filter(p => p.ok).map(p => p.id)]));
        dialog.close();
        window.gxCompare(a.id, b.id, flow);
      } catch (e) { error(e.message); }
      finally { compare.disabled = false; }
    });
    bar.append(selection, compare);
    item.append(bar, grid, pager);
    let a, b, members = [], serial = 0;
    function select() {
      compare.disabled = !(a && b);
      selection.textContent = a ? `A · ${a.path}　 B · ${b?.path || '请选择另一张'}` : '点击两张可预览的照片进行对比';
      Array.from(grid.children).forEach((card, i) => {
        const p = members[i], slot = a?.id === p.id ? 'A' : b?.id === p.id ? 'B' : '';
        card.setAttribute('aria-pressed', String(!!slot));
        card.querySelector('b').textContent = `${slot ? slot + ' · ' : ''}${p.path}`;
      });
    }
    function card(p) {
      const el = button('', () => {
        if (a?.id === p.id) { a = b; b = null; }
        else if (b?.id === p.id) b = null;
        else if (!a) a = p;
        else b = p;
        select();
      }, !p.ok);
      el.className = 'du-photo';
      let info = size(p.bytes);
      if (kind === 'burst') info += ` · 技术 ${p.tech}${p.rank === 1 ? ' · 推荐' : ''}`;
      el.append(thumb(p), node('b', ''), node('span', 'muted', info));
      if (!p.extras.length) el.append(node('span', 'muted', '无关联文件'));
      for (const [name, bytes, hash] of p.extras) {
        const line = node('span', 'du-extra', `${name.split('/').pop()} · ${size(bytes)} · ${hash ? hash.slice(0, 10) : '未核验'}`);
        line.title = hash ? `${name} · SHA-256: ${hash}` : name;
        el.append(line);
      }
      return el;
    }
    async function load(index) {
      const ticket = ++serial;
      try {
        const result = await call({action:'members', kind, generation, index:group.index, page:index});
        if (!item.isConnected || ticket !== serial || !dialog.open) return;
        members = result.members;
        if (!a && !b) [a, b] = members.filter(p => p.ok);
        grid.replaceChildren(...members.map(card));
        pages(pager, result, index, load);
        select();
        if (index) item.scrollIntoView({block:'start'});
      } catch (e) { if (item.isConnected) error(e.message); }
    }
    item.ontoggle = () => { if (item.open && !members.length) load(0); };
  }
  async function list(next) {
    const ticket = ++version;
    page = next;
    error();
    for (const tab of dialog.querySelectorAll('[data-kind]')) tab.setAttribute('aria-pressed', String(tab.dataset.kind === kind));
    $('explain').textContent = notes[kind];
    $('list').replaceChildren(); $('pages').replaceChildren();
    try {
      const result = await call({action:'list', kind, generation, page, filter:$('filter').value});
      if (ticket !== version || !dialog.open) return;
      if (!result.total) $('list').append(node('p', 'du-empty', '没有符合当前条件的照片组'));
      for (const group of result.groups) {
        const item = node('details', 'du-item'), head = node('summary', 'du-row');
        const badge = node('span', 'du-badge ' + group.side, side[group.side]);
        const name = node('span', 'fill', group.first.path);
        name.title = group.first.path;
        head.append(thumb(group.first), node('strong', '', `${group.count} 张`), name, badge);
        item.append(head);
        expand(item, group);
        $('list').append(item);
      }
      pages($('pages'), result, page, list);
      $('list').scrollTop = 0;
    } catch (e) { if (ticket === version) error(e.message); }
  }
  async function update(action='status') {
    clearTimeout(timer);
    const ticket = ++version;
    $('options').hidden = true;
    $('list').replaceChildren(); $('pages').replaceChildren();
    $('start').disabled = true;
    try {
      const s = await call({action});
      if (ticket !== version || !dialog.open) return;
      error(s.error);
      running = s.running;
      $('stage').textContent = s.stage + (running && s.total ? ` · ${s.done} / ${s.total}` : '');
      $('start').textContent = running ? '取消检查' : s.finished ? '重新检查' : '开始检查';
      $('progress').hidden = !running;
      if (s.total) { $('progress').max = s.total; $('progress').value = s.done; }
      else $('progress').removeAttribute('value');
      $('note').textContent = running ? '可关闭窗口，检查会在后台继续。' : s.finished ?
        `跳过 ${s.skipped} 张异常文件 · ${s.unavailable} 张缺少可用视觉特征` : '请在图库扫描完成后开始，核验过程会读取原片。';
      $('options').hidden = !s.finished;
      if (s.finished) {
        if (generation !== s.generation) {
          page = 0; $('filter').value = 'all';
          kind = Object.keys(labels).find(k => s.counts[k]) || 'exact';
        }
        generation = s.generation;
        for (const tab of dialog.querySelectorAll('[data-kind]')) {
          const k = tab.dataset.kind;
          tab.textContent = `${labels[k]} · ${s.counts[k]} 组`;
        }
        list(page);
      } else {
        $('list').replaceChildren(); $('pages').replaceChildren();
        $('explain').textContent = '完全重复 · 核验主片和关联文件　　视觉近似 · 比较画面特征　　连拍 · 比选最佳瞬间';
      }
      if (running) timer = setTimeout(update, 650);
      $('start').disabled = false;
    } catch (e) {
      if (ticket === version) {
        error(e.message); $('start').disabled = false;
        if (action!=='status') timer = setTimeout(update, 650);
      }
    }
  }
  dialog.querySelectorAll('[data-kind]').forEach(tab => {
    tab.onclick = () => { kind = tab.dataset.kind; list(0); };
  });
  $('filter').onchange = () => list(0);
  $('close').onclick = () => dialog.close();
  $('start').onclick = () => update(running ? 'cancel' : 'start');
  dialog.addEventListener('close', () => { clearTimeout(timer); ++version; });
  opener.addEventListener('click', () => { dialog.showModal(); update(); });
})();
