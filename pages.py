"""两个独立页面：录入页 / 与看板页 /board。纯静态 HTML，不依赖前端框架。"""

from __future__ import annotations

COMMON_CSS = """
  :root {
    --bg:#f4f6fb; --card:#fff; --ink:#202635; --muted:#79849a; --line:#e6eaf2;
    --accent:#4f6ef7; --accent-soft:#edf1ff; --shadow:0 10px 32px rgba(32,46,84,.07);
  }
  * { box-sizing:border-box; }
  body { margin:0; padding:40px 22px; background:var(--bg); color:var(--ink);
         font-family:"Inter","SF Pro Text","PingFang SC","Hiragino Sans GB","Microsoft YaHei UI",sans-serif;
         font-size:15px; line-height:1.7; -webkit-font-smoothing:antialiased; }
  .wrap { max-width:1120px; margin:auto; }
  h1 { font-size:27px; font-weight:700; letter-spacing:-.02em; margin:0 0 6px; }
  .sub { color:var(--muted); margin:0 0 26px; font-size:14px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:16px;
          padding:24px; margin-bottom:18px; box-shadow:var(--shadow); }
  label { display:block; font-weight:600; font-size:13px; color:#4b5568;
          letter-spacing:.04em; margin-bottom:10px; }
  textarea { width:100%; min-height:190px; padding:14px 16px; border:1px solid var(--line);
             border-radius:10px; font:13.5px/1.85 "SF Mono","JetBrains Mono","PingFang SC","Microsoft YaHei UI",monospace;
             resize:vertical; color:var(--ink); background:#fbfcfe; }
  textarea:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }
  .row { display:flex; align-items:center; gap:12px; margin-top:16px; flex-wrap:wrap; }
  button, .btn { background:var(--accent); color:#fff; border:0; border-radius:10px;
           padding:11px 20px; font-size:14px; font-weight:600; cursor:pointer; text-decoration:none;
           display:inline-block; transition:transform .15s,box-shadow .15s; box-shadow:0 4px 12px rgba(79,110,247,.22); }
  button:hover, .btn:hover { transform:translateY(-1px); }
  button:disabled { opacity:.55; cursor:wait; transform:none; }
  .btn.ghost, button.ghost { background:#fff; color:var(--accent); border:1px solid #cdd7ff; box-shadow:none; }
  .btn.dark { background:#242a3a; box-shadow:none; }
  select { padding:10px 12px; border:1px solid var(--line); border-radius:10px;
           background:#fff; color:var(--ink); font-size:13.5px; font-family:inherit; }
  .status { color:var(--muted); font-size:13px; }
  pre { white-space:pre-wrap; word-break:break-word; margin:0;
        font:13.5px/1.85 "SF Mono","JetBrains Mono","PingFang SC","Microsoft YaHei UI",monospace; }
  .meta { color:var(--muted); font-size:12px; margin-top:12px; }
  code { background:#eef1f6; padding:2px 6px; border-radius:4px; }
  a { color:var(--accent); }
"""

PROFILE_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>个人中心 · 活动推荐 Agent</title><style>__COMMON_CSS__
  .mod { display:flex; align-items:center; gap:14px; padding:14px 0; border-bottom:1px solid var(--line); }
  .mod .name { flex:0 0 110px; font-weight:600; }
  .mod .target { flex:0 0 130px; color:var(--muted); font-size:13px; }
  .mod input { width:130px; padding:10px 12px; border:1px solid var(--line); border-radius:9px;
               font:inherit; text-align:right; }
  .mod input:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }
  .hint { background:var(--accent-soft); color:#3b4e86; border-radius:10px; padding:14px 16px;
          font-size:13.5px; margin-bottom:18px; }
  .field { margin-bottom:12px; }
  .field input { width:100%; max-width:320px; padding:10px 12px; border:1px solid var(--line);
                 border-radius:9px; font:inherit; }
  .profile-row { display:flex; gap:16px; padding:10px 0; border-bottom:1px solid var(--line); }
  .profile-row .k { flex:0 0 90px; color:var(--muted); font-size:13px; }
  .mini-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:14px; }
  .mini-tile { position:relative; min-height:132px; border-radius:14px; padding:14px;
               background:#e8edf5; border:1px solid rgba(0,0,0,.04); cursor:pointer; }
  .mini-tile h4 { margin:6px 0 8px; font-size:14px; line-height:1.45; padding-right:18px; }
  .mini-tile .meta { font-size:12px; color:#4a556b; line-height:1.6; }
  .mini-tile .x { position:absolute; right:10px; top:10px; background:rgba(255,255,255,.8);
                  border:0; border-radius:8px; color:#c02d43; cursor:pointer; padding:2px 7px; font-size:13px; }
  .mini-tile.reg-closed { background:#f3f4f6 !important; border-top-color:#e5e7eb !important; }
  .mini-tile.past { background:#242a3a !important; color:#fff; border-top-color:#1f2430 !important; }
  .mini-tile.past .meta { color:rgba(255,255,255,.78); }
  .mini-tile.past .tag { background:rgba(255,255,255,.16) !important; color:#fff !important; }
</style></head><body><div class="wrap">
  <div class="row" style="justify-content:space-between;margin-bottom:24px">
    <div><h1 style="margin:0">个人中心</h1><p class="sub" style="margin:4px 0 0">个人信息、密码、收藏与积分档案</p></div>
    <div class="row" style="margin:0">
      <button class="ghost" id="logout">登出</button><a class="btn ghost" href="/board">看板</a>
    </div>
  </div>
  <div class="card">
    <label>个人信息</label>
    <div class="profile-row"><div class="k">用户名</div><div class="v" id="pUsername">加载中…</div></div>
    <div class="profile-row"><div class="k">角色</div><div class="v" id="pRole">加载中…</div></div>
  </div>
  <div class="card">
    <label>修改密码</label>
    <div class="field"><input id="oldPwd" type="password" placeholder="原密码" autocomplete="current-password"></div>
    <div class="field"><input id="newPwd" type="password" placeholder="新密码（至少 6 位）" autocomplete="new-password"></div>
    <div class="row"><button id="changePwd">改密</button><span class="status" id="pwdStatus"></span></div>
  </div>
  <div class="card">
    <label>收藏的活动</label>
    <div class="mini-grid" id="favList">加载中…</div>
  </div>
  <div class="card">
    <label>已报名的活动</label>
    <div class="mini-grid" id="signupList">加载中…</div>
  </div>
  <div class="card">
    <div class="hint">六个模块目标共 100 分，精确到小数点后 2 位。可先到
      <a href="__QUERY_URL__" target="_blank" rel="noopener">学校统一登录页</a>
      查询已获积分：登录后搜索「学生素质能力拓展平台」即可查询，再回来调整。</div>
    <div id="modules"></div>
    <div class="row"><button id="save">保存档案</button><span class="status" id="status"></span></div>
  </div>
</div>
<script>
const token=localStorage.getItem('activity_token');
if(!token) location.href='/login';
const headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'};
fetch('/api/auth/me',{headers:headers}).then(r=>r.json()).then(d=>{
  document.getElementById('pUsername').textContent=d.username||'未知';
  document.getElementById('pRole').textContent=d.role==='admin'?'管理员':'普通用户';
}).catch(()=>{});
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
const COLORS={'观众':'#dbeafe','志愿者':'#dcfce7','表演':'#fef3c7','讲座':'#ede9fe',
              '沙龙':'#ffe4e6','比赛':'#fee2e2','其他':'#e8edf5'};
const MODULE_COLORS={'思想成长':'#e1251b','社会实践':'#f08c2a','志愿服务':'#7ac943',
                     '创新实践':'#f2b90c','劳动实践':'#a1258a','文体活动':'#6f3f98'};
const REG_CLOSED_STATUSES=['starting_soon'], PAST_STATUSES=['past_activity','expired_old'];
function miniCard(id,a,kind){
  const bg=COLORS[a.category]||'#e8edf5';
  const modColor=MODULE_COLORS[a.module_label]||'#8b95a7';
  const stateClass=PAST_STATUSES.includes(a.status)?' past':(REG_CLOSED_STATUSES.includes(a.status)?' reg-closed':'');
  return '<div class="mini-tile'+stateClass+
    '" style="background:'+bg+';border-top:8px solid '+modColor+'" data-id="'+esc(id)+'">'+
    '<button class="x" data-kind="'+kind+'" data-id="'+esc(id)+'" title="取消">×</button>'+
    '<span class="tag" style="background:rgba(255,255,255,.72);border-radius:999px;padding:2px 9px;font-size:11px">'+
      esc(a.category||'其他')+'</span>'+
    '<h4>'+esc(a.title)+'</h4><div class="meta">'+esc(a.time)+'<br>'+esc(a.points)+
    '<br>'+esc(a.status_label||'')+'</div></div>';
}
function renderMini(ids,map,elId,kind,emptyMsg){
  const box=document.getElementById(elId);
  box.innerHTML=ids.length?ids.map(id=>miniCard(id,map[id]||{title:id},kind)).join(''):emptyMsg;
  box.querySelectorAll('.mini-tile').forEach(tile=>{
    tile.onclick=()=>location.href='/board?id='+tile.dataset.id;
  });
  box.querySelectorAll('.x').forEach(btn=>btn.onclick=async e=>{
    e.stopPropagation();
    const path=btn.dataset.kind==='fav'?'favorites':'signups';
    await fetch('/api/'+path+'/'+btn.dataset.id,{method:'DELETE',headers:headers});
    loadLists();
  });
}
function loadLists(){
  return Promise.all([
    fetch('/api/favorites',{headers:headers}).then(r=>r.json()),
    fetch('/api/signups',{headers:headers}).then(r=>r.json()),
    fetch('/api/activities').then(r=>r.json())
  ]).then(([fav,sign,acts])=>{
    const map={};(acts.items||[]).forEach(a=>{map[a.id]=a;});
    renderMini(fav.ids||[],map,'favList','fav','还没有收藏活动，去看板点开卡片收藏。');
    renderMini(sign.ids||[],map,'signupList','sign','还没有已报名的活动，去看板卡片标记。');
  }).catch(()=>{});
}
loadLists();
document.getElementById('logout').onclick=async()=>{
  await fetch('/api/auth/logout',{method:'POST',headers:headers});
  localStorage.removeItem('activity_token');location.href='/login';
};
document.getElementById('changePwd').onclick=async()=>{
  const status=document.getElementById('pwdStatus');status.textContent='修改中…';
  try{
    const res=await fetch('/api/auth/change-password',{method:'POST',headers:headers,
      body:JSON.stringify({old_password:document.getElementById('oldPwd').value,
                           new_password:document.getElementById('newPwd').value})});
    const data=await res.json();
    if(!res.ok)throw new Error(data.detail||'修改失败');
    status.textContent='密码已更新';
    document.getElementById('oldPwd').value='';document.getElementById('newPwd').value='';
  }catch(e){status.textContent=e.message;}
};
fetch('/api/profile',{headers:headers}).then(r=>{
  if(r.status===401){localStorage.removeItem('activity_token');location.href='/login';throw new Error('unauthorized');}
  return r.json();
}).then(d=>{
  document.getElementById('modules').innerHTML=d.modules.map(m=>
    '<div class="mod"><div class="name">'+m.label+'</div>'+
    '<div class="target">目标 '+m.target.toFixed(0)+' 分</div>'+
    '<input type="number" min="0" max="100" step="0.01" data-key="'+m.key+'" value="'+
    Number(d.profile[m.key]||0).toFixed(2)+'"></div>').join('');
}).catch(e=>{if(e.message!=='unauthorized')document.getElementById('status').textContent=e.message;});
document.getElementById('save').onclick=async()=>{
  const status=document.getElementById('status');status.textContent='保存中…';
  const values={};
  document.querySelectorAll('.mod input').forEach(el=>{values[el.dataset.key]=Number(el.value).toFixed(2);});
  try{
    const res=await fetch('/api/profile',{method:'PUT',headers:headers,body:JSON.stringify(values)});
    const data=await res.json();
    if(!res.ok)throw new Error(data.detail||'保存失败');
    status.textContent='已保存，刷新看板后生效';
  }catch(e){status.textContent=e.message;}
};
</script></body></html>
"""

LOGIN_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录 · 活动推荐 Agent</title><style>__COMMON_CSS__
  .login-card { max-width:430px; margin:60px auto; }
  .tabs { display:flex; gap:8px; margin-bottom:20px; }
  .tab { flex:1; padding:10px; text-align:center; border-radius:10px; cursor:pointer;
         background:#f2f5fa; color:#5a6579; font-weight:600; }
  .tab.active { background:var(--accent-soft); color:var(--accent); }
  .field { margin-bottom:15px; }
  .field input { width:100%; padding:11px 13px; border:1px solid var(--line);
                 border-radius:10px; font:inherit; }
  .field input:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }
  .err { color:#c02d43; font-size:13px; min-height:20px; }
</style></head><body>
<div class="card login-card">
  <h1 style="font-size:22px">活动推荐 Agent</h1>
  <p class="sub">登录后录入活动消息，看板对所有人只读展示</p>
  <div class="tabs"><div class="tab active" id="tabLogin">登录</div><div class="tab" id="tabReg">注册</div></div>
  <div class="field"><label>用户名</label><input id="username" autocomplete="username"></div>
  <div class="field"><label>密码</label><input id="password" type="password" autocomplete="current-password"></div>
  <div class="err" id="err"></div>
  <button id="submit" style="width:100%">登录</button>
  <div class="meta"><a href="/board">直接看看板 →</a></div>
</div>
<script>
let mode='login';
document.getElementById('tabLogin').onclick=()=>switchMode('login');
document.getElementById('tabReg').onclick=()=>switchMode('reg');
function switchMode(m){
  mode=m;
  document.getElementById('tabLogin').classList.toggle('active',m==='login');
  document.getElementById('tabReg').classList.toggle('active',m==='reg');
  document.getElementById('submit').textContent=m==='login'?'登录':'注册并登录';
  document.getElementById('err').textContent='';
}
document.getElementById('submit').onclick=async()=>{
  const username=document.getElementById('username').value.trim();
  const password=document.getElementById('password').value;
  const err=document.getElementById('err'); err.textContent='';
  if(!username||!password){err.textContent='请填写用户名和密码';return;}
  try{
    const path=mode==='login'?'/api/auth/login':'/api/auth/register';
    const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({username,password})});
    const data=await res.json();
    if(!res.ok)throw new Error(data.detail||'操作失败');
    localStorage.setItem('activity_token',data.token);
    const me=await fetch('/api/auth/me',{headers:{'Authorization':'Bearer '+data.token}}).then(r=>r.json());
    location.href=me.role==='admin'?'/':'/board';
  }catch(e){err.textContent=e.message;}
};
document.getElementById('password').onkeydown=e=>{if(e.key==='Enter')document.getElementById('submit').click();};
</script></body></html>
"""

UPLOAD_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>录入活动 · 活动推荐 Agent</title><style>__COMMON_CSS__
  .pending-list { display:flex; flex-direction:column; gap:10px; margin-top:14px; }
  .pending-item { display:flex; gap:12px; align-items:flex-start; padding:11px 13px;
                  border:1px solid var(--line); border-radius:10px; background:#fbfcfe; }
  .pending-no { flex:none; width:26px; height:26px; border-radius:8px; background:var(--accent-soft);
                color:var(--accent); font-size:12px; font-weight:700; text-align:center; line-height:26px; }
  .pending-text { flex:1; min-width:0; font:12.5px/1.7 "SF Mono","JetBrains Mono","PingFang SC","Microsoft YaHei UI",monospace;
                  white-space:pre-wrap; word-break:break-word; color:#4b5568; }
  .pending-remove { flex:none; background:#fff; color:#b91c1c; border:1px solid #fecaca;
                    box-shadow:none; padding:5px 10px; font-size:12px; }
  .pending-empty { color:var(--muted); font-size:13px; padding:12px 0; }
</style></head>
<body><div class="wrap">
  <div class="row" style="justify-content:space-between;margin-bottom:24px">
    <h1 style="margin:0">录入活动消息</h1>
    <div class="row" style="margin:0">
      <span class="status" id="username"></span>
      <a class="btn ghost" href="/profile">个人</a>
      <button class="ghost" id="logout">退出</button>
      <a class="btn ghost" href="/board">查看看板 →</a>
    </div>
  </div>
  <p class="sub">粘贴群里转发的活动消息，Agent 会读取推文并生成推荐卡片，自动进入看板。</p>

  <div class="card">
    <label for="msg">群消息原文</label>
    <textarea id="msg"></textarea>
    <div class="row">
      <button id="run">解析并加入看板</button>
      <select id="strategy">
        <option value="auto">auto（有 Key 走 LLM）</option>
        <option value="rule">rule（纯规则）</option>
        <option value="llm">llm（强制 LLM）</option>
      </select>
      <span class="status" id="status"></span>
    </div>
  </div>

  <div class="card">
    <label for="batchSingle">批量录入：逐条加入待录入区</label>
    <textarea id="batchSingle" style="min-height:110px" placeholder="在这里粘贴一条活动消息，然后点击「加入待录入列表」；可重复添加多条。"></textarea>
    <div class="row">
      <button id="batchAdd" class="ghost">加入待录入列表</button>
      <button id="batchClear" class="ghost">清空待录入区</button>
      <span class="status" id="batchAddStatus"></span>
    </div>
    <div style="margin-top:20px">
      <label style="margin-bottom:0">待录入区（<span id="pendingCount">0</span> / 50 条）</label>
      <div id="pendingList" class="pending-list"></div>
    </div>
    <div class="row">
      <button id="batchRun">录入全部待录入区</button>
      <span class="status" id="batchStatus"></span>
    </div>
    <pre id="batchOut" style="margin-top:12px;color:var(--muted);font-size:12.5px"></pre>
  </div>

  <div class="card">
    <label>生成结果</label>
    <pre id="out">等待录入…</pre>
    <div class="warn" id="warnings" style="color:#b45309;font-size:12px;margin-top:12px;white-space:pre-wrap"></div>
    <div class="meta" id="meta"></div>
  </div>
</div>
<script>
const sample = __SAMPLE__;
const apiToken = __API_TOKEN__;
const token = localStorage.getItem('activity_token');
if(!token) location.href='/login';
document.getElementById('msg').value = sample;
fetch('/api/auth/me',{headers:{'Authorization':'Bearer '+token}}).then(r=>{
  if(r.status===401){localStorage.removeItem('activity_token');location.href='/login';throw new Error('unauthorized');}
  return r.json();
}).then(d=>{
  if(d.role!=='admin'){location.href='/board';return;}
  document.getElementById('username').textContent=d.username+'（管理员）';
}).catch(e=>{if(e.message!=='unauthorized')console.error(e);});
document.getElementById('logout').onclick=async()=>{
  await fetch('/api/auth/logout',{method:'POST',headers:{'Authorization':'Bearer '+token}});
  localStorage.removeItem('activity_token'); location.href='/login';
};
document.getElementById('run').onclick = async () => {
  const btn = document.getElementById('run');
  const status = document.getElementById('status');
  btn.disabled = true; status.textContent = '读取推文中…';
  document.getElementById('warnings').textContent = '';
  try {
    const headers={'Content-Type':'application/json','Authorization':'Bearer '+token};
    if(apiToken) headers['X-API-Token']=apiToken;
    const res = await fetch('/api/activities', {
      method:'POST', headers:headers,
      body: JSON.stringify({message:document.getElementById('msg').value,
                            strategy:document.getElementById('strategy').value})
    });
    const data = await res.json();
    if(res.status===401){localStorage.removeItem('activity_token');location.href='/login';return;}
    if (!res.ok) throw new Error((data.detail && data.detail.message) || data.detail || '请求失败');
    document.getElementById('out').textContent = data.output;
    document.getElementById('meta').innerHTML =
      '已加入看板 · <a href="/board" target="_blank">打开看板查看</a> · 分类：' +
      (data.item.category || '其他') + ' · 分数：' + data.item.score;
    document.getElementById('warnings').textContent = (data.warnings || []).join('\\n');
    status.textContent = '完成';
  } catch(e) {
    document.getElementById('out').textContent = '失败：' + e.message;
    status.textContent = '';
  } finally { btn.disabled = false; }
};
const MAX_PENDING = 50;
let pendingMessages = [];
let batchRunning = false;
function renderPendingList(){
  const list=document.getElementById('pendingList');
  document.getElementById('pendingCount').textContent=pendingMessages.length;
  if(!pendingMessages.length){
    list.innerHTML='<div class="pending-empty">待录入区还是空的，先粘贴一条消息并加入列表。</div>';
    return;
  }
  list.innerHTML=pendingMessages.map((text,index)=>
    '<div class="pending-item"><span class="pending-no">'+(index+1)+'</span>'+
    '<span class="pending-text"></span>'+
    '<button class="ghost pending-remove" data-index="'+index+'"'+(batchRunning?' disabled':'')+'>移除</button></div>'
  ).join('');
  list.querySelectorAll('.pending-text').forEach((node,i)=>{node.textContent=pendingMessages[i];});
  list.querySelectorAll('.pending-remove').forEach(btn=>{
    btn.onclick=()=>{
      const i=Number(btn.dataset.index);
      pendingMessages.splice(i,1);
      document.getElementById('batchAddStatus').textContent='已移除，当前 '+pendingMessages.length+' 条';
      renderPendingList();
    };
  });
}
renderPendingList();
document.getElementById('batchAdd').onclick=()=>{
  const box=document.getElementById('batchSingle');
  const status=document.getElementById('batchAddStatus');
  const text=box.value.trim();
  if(!text){status.textContent='请先粘贴一条活动消息';return;}
  if(pendingMessages.length>=MAX_PENDING){status.textContent='待录入区最多 50 条，请先录入或移除';return;}
  pendingMessages.push(text);
  box.value='';
  status.textContent='已加入，当前 '+pendingMessages.length+' 条';
  renderPendingList();
};
document.getElementById('batchSingle').onkeydown=e=>{
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();document.getElementById('batchAdd').click();}
};
document.getElementById('batchClear').onclick=()=>{
  if(!pendingMessages.length)return;
  pendingMessages=[];
  document.getElementById('batchAddStatus').textContent='已清空待录入区';
  renderPendingList();
};
document.getElementById('batchRun').onclick = async () => {
  const btn=document.getElementById('batchRun');
  const addBtn=document.getElementById('batchAdd');
  const clearBtn=document.getElementById('batchClear');
  const status=document.getElementById('batchStatus');
  if(!pendingMessages.length){status.textContent='待录入区为空，请先加入至少一条消息';return;}
  batchRunning=true;
  btn.disabled=true; addBtn.disabled=true; clearBtn.disabled=true;
  renderPendingList();
  status.textContent='正在录入 '+pendingMessages.length+' 条（并行处理）…';
  document.getElementById('batchOut').textContent='';
  const messages=pendingMessages.slice();
  try {
    const headers={'Content-Type':'application/json','Authorization':'Bearer '+token};
    if(apiToken) headers['X-API-Token']=apiToken;
    const res=await fetch('/api/activities/batch',{method:'POST',headers:headers,
      body:JSON.stringify({messages:messages,strategy:document.getElementById('strategy').value})});
    const data=await res.json();
    if(res.status===401){localStorage.removeItem('activity_token');location.href='/login';return;}
    if(!res.ok)throw new Error((data.detail&&data.detail.message)||data.detail||'批量录入失败');
    const s=data.summary;
    status.textContent=`完成：新增 ${s.created}，跳过 ${s.skipped}，失败 ${s.failed}`;
    document.getElementById('batchOut').textContent=(data.results||[]).map(r=>
      `#${r.index+1} [${r.status}] ${r.title||r.reason||r.id||''}`).join('\\n');
    pendingMessages=[];
    document.getElementById('batchAddStatus').textContent='';
    renderPendingList();
  } catch(e){status.textContent='失败：'+e.message;}
  finally {
    batchRunning=false;
    btn.disabled=false; addBtn.disabled=false; clearBtn.disabled=false;
    renderPendingList();
  }
};
</script></body></html>
"""

BOARD_PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>活动推荐看板</title><style>__COMMON_CSS__
  .toolbar { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin-bottom:22px; }
  .filters { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:18px; }
  .status-row { margin-bottom:16px; }
  .status-row label { font-size:12px; color:var(--muted); margin:0 0 8px; }
  .progress-card { padding:20px 22px; }
  .progress-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:16px 22px; }
  .progress-item .top { display:flex; justify-content:space-between; font-size:13px; font-weight:600; }
  .progress-item .bar { position:relative; height:8px; background:#e9edf5; border-radius:99px;
                        margin:7px 0 5px; overflow:hidden; }
  .progress-item .bar i { display:block; height:100%; border-radius:99px;
                          background:linear-gradient(90deg,#4f6ef7,#85a4ff); }
  .progress-item .bar .pending { position:absolute; top:0; height:100%; border:1px dashed #f59e0b;
      border-left:0; border-radius:0 99px 99px 0; pointer-events:none;
      background:repeating-linear-gradient(90deg,rgba(245,158,11,.22) 0 5px,transparent 5px 10px); }
  .progress-item .sub { font-size:12px; color:var(--muted); }
  .chip { background:#fff; border:1px solid var(--line); color:#576176; border-radius:999px;
          padding:7px 15px; font-size:13px; cursor:pointer; box-shadow:none; }
  .chip.active { background:var(--accent); color:#fff; border-color:var(--accent); }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:15px; }
  .tile { min-height:178px; border-radius:14px; cursor:pointer; position:relative;
          border:1px solid rgba(0,0,0,.04); box-shadow:var(--shadow); transition:transform .16s,box-shadow .16s;
          background:#fff; overflow:hidden; }
  .tile:hover { transform:translateY(-3px); box-shadow:0 16px 38px rgba(32,46,84,.13); }
  .tile .ribbon { height:48px; padding:12px 16px; color:#fff; display:flex;
                  justify-content:space-between; align-items:center; font-weight:650; font-size:14px; }
  .tile .ribbon .pts { font-size:12.5px; font-weight:500; opacity:.92; }
  .tile .body { padding:14px 16px 16px; position:relative; min-height:130px; }
  .tile .tag { display:inline-block; background:rgba(0,0,0,.05); color:#4b5568;
               border-radius:999px; padding:3px 11px; font-size:12px; font-weight:600; }
  .tile h3 { font-size:15px; margin:10px 62px 8px 0; line-height:1.45; font-weight:650; }
  .tile .info { font-size:13px; color:#4c566b; line-height:1.65; }
  .tile .score { position:absolute; right:16px; top:20px; font-size:24px; font-weight:750; letter-spacing:-.03em; }
  .tile .score small { font-size:12px; font-weight:500; opacity:.65; }
  .tile .orig { position:absolute; right:16px; top:52px; font-size:11px; color:#6b7280;
                background:rgba(0,0,0,.05); padding:2px 8px; border-radius:999px; }
  .tile.add { background:#242a3a; color:#fff; align-items:center; justify-content:center; text-align:center; }
  .tile.reg-closed .ribbon { background:#e5e7eb !important; color:#4b5563; }
  .tile.reg-closed .body { background:#f3f4f6; }
  .tile.reg-closed .tag { background:rgba(0,0,0,.06); color:#4b5563; }
  .tile.past .ribbon { background:#1f2430 !important; color:#fff; }
  .tile.past .body { background:#242a3a; color:#fff; }
  .tile.past .info, .tile.past .score small, .tile.past .orig { color:rgba(255,255,255,.78); }
  .tile.past .tag { background:rgba(255,255,255,.16) !important; color:#fff; }
  .tile.past .tile-actions button, .tile.reg-closed .tile-actions button { background:rgba(255,255,255,.9); }
  .tile.add .plus { font-size:34px; line-height:1; opacity:.85; }
  .tile-actions { position:absolute; right:14px; bottom:12px; display:flex; gap:6px; }
  .tile-actions button { background:rgba(255,255,255,.85); border:0; border-radius:8px;
                         color:#39445a; padding:3px 8px; font-size:12px; cursor:pointer; box-shadow:none; }
  .stats { display:flex; gap:30px; flex-wrap:wrap; margin-bottom:22px; }
  .stat { background:#fff; border:1px solid var(--line); border-radius:14px; padding:14px 22px; box-shadow:var(--shadow); }
  .stat b { font-size:23px; display:block; line-height:1.2; }
  .stat span { color:var(--muted); font-size:12px; }
  .searchbar { display:flex; gap:9px; align-items:center; flex-wrap:wrap; margin-bottom:13px; }
  .searchbar input { flex:1; min-width:230px; padding:11px 14px; border:1px solid var(--line);
                     border-radius:10px; font:inherit; color:var(--ink); background:#fff; }
  .searchbar input:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }
  .panel { display:none; background:#fff; border:1px solid var(--line); border-radius:14px;
           padding:16px; margin-bottom:16px; box-shadow:var(--shadow); }
  .panel.show { display:flex; gap:16px; flex-wrap:wrap; align-items:flex-end; }
  .panel .field { display:flex; flex-direction:column; gap:6px; }
  .panel label { margin:0; font-size:12px; color:var(--muted); }
  .panel input[type=date] { padding:10px 12px; border:1px solid var(--line); border-radius:10px; font:inherit; }
  .overlay { position:fixed; inset:0; background:rgba(20,27,44,.45); display:none;
             align-items:center; justify-content:center; padding:22px; z-index:10; }
  .overlay.show { display:flex; }
  .modal { background:#fff; border-radius:18px; width:min(760px,100%); max-height:88vh; overflow:auto;
           padding:28px; box-shadow:0 24px 70px rgba(15,23,42,.28); }
  .modal h2 { margin:0 0 4px; font-size:22px; }
  .modal .badges { display:flex; gap:10px; margin:12px 0 20px; flex-wrap:wrap; }
  .badge { background:var(--accent-soft); color:var(--accent); border-radius:999px; padding:5px 13px; font-size:13px; font-weight:600; }
  .detail-row { display:flex; gap:16px; border-top:1px solid var(--line); padding:13px 0; }
  .detail-row .k { flex:0 0 96px; color:var(--muted); font-size:13px; }
  .detail-row .v { flex:1; }
  .detail-row a { word-break:break-all; border-bottom:1px dashed #b9c6ff; text-decoration:none; }
  .modal .actions { display:flex; gap:10px; margin-top:20px; flex-wrap:wrap; }
  .analysis { background:#f7f9fd; border:1px solid var(--line); border-radius:12px;
              padding:14px 16px; white-space:pre-wrap; font-size:13.5px; line-height:1.75;
              margin-top:14px; }
  .ask-box { margin-top:14px; padding-top:14px; border-top:1px solid var(--line); }
  .ask-box input { flex:1; min-width:160px; padding:10px 12px; border:1px solid var(--line);
                   border-radius:10px; font:inherit; font-size:13.5px; background:#fff; }
  .ask-box input:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }
  .ask-log { display:flex; flex-direction:column; gap:8px; margin-top:12px;
             max-height:220px; overflow-y:auto; }
  .ask-msg { max-width:85%; padding:8px 11px; border-radius:10px; font-size:13px;
             line-height:1.6; white-space:pre-wrap; word-break:break-word; }
  .ask-msg.q { align-self:flex-end; background:var(--accent-soft); color:#2f3e6e; }
  .ask-msg.a { align-self:flex-start; background:#f3f5f9; color:#4b5568; }
  .empty { color:var(--muted); text-align:center; padding:60px 20px; grid-column:1/-1; }
  .danger { background:#fff1f2; color:#c02d43; border:1px solid #ffd4da; box-shadow:none; }
</style></head><body><div class="wrap">
  <div class="toolbar" style="justify-content:space-between">
    <div><h1 style="margin:0">活动推荐看板</h1><p class="sub" style="margin:4px 0 0">一眼看清分数、时间、积分和参与身份</p></div>
    <div class="row" style="margin:0">
      <button class="ghost" id="signupBtnTop">我的报名</button>
      <button class="ghost" id="favBtn">我的收藏</button>
      <button class="ghost" id="personalBtn">个性化打分</button>
      <a class="btn ghost" href="/profile">个人</a>
      <a class="btn ghost" href="/" id="uploadLink" style="display:none">录入活动</a>
    </div>
  </div>
  <div class="stats" id="stats"></div>
  <div class="card progress-card">
    <label>我的积分进度（毕业要求 100 分） <span style="font-weight:400;color:var(--muted);font-size:12px">实线 = 已拥有 · 虚线 = 已报名预计</span></label>
    <div class="progress-grid" id="progressGrid">登录后查看你的积分进度</div>
  </div>
  <div class="searchbar">
    <input id="search" placeholder="搜索活动名称、内容、分类、链接…">
    <button id="searchBtn">搜索</button>
    <button class="ghost" id="filterBtn">筛选</button>
  </div>
  <div class="status-row">
    <label>活动状态（可与其它筛选叠加）</label>
    <div class="filters" id="statusChips"></div>
  </div>
  <div class="panel" id="filterPanel">
    <div class="field"><label>积分类型</label><select id="pointType"><option value="">全部积分类型</option></select></div>
    <div class="field"><label>发布时间</label><select id="dateRange">
      <option value="all">全部时间</option><option value="today">今天</option>
      <option value="7d">近 7 天</option><option value="custom">指定日期</option>
    </select></div>
    <div class="field" id="dateField" style="display:none"><label>日期</label><input type="date" id="dateValue"></div>
    <button class="ghost" id="resetFilter">重置</button>
  </div>
  <div class="filters" id="filters"></div>
  <div class="grid" id="grid"></div>
</div>

<div class="overlay" id="overlay"><div class="modal" id="modal"></div></div>
<script>
const COLORS = {'观众':'#dbeafe','志愿者':'#dcfce7','表演':'#fef3c7','讲座':'#ede9fe',
                '沙龙':'#ffe4e6','比赛':'#fee2e2','其他':'#e8edf5'};
const MODULE_COLORS = {'思想成长':'#e1251b','社会实践':'#f08c2a','志愿服务':'#7ac943',
                       '创新实践':'#f2b90c','劳动实践':'#a1258a','文体活动':'#6f3f98'};
const REG_CLOSED_STATUSES = ['starting_soon'];
const PAST_STATUSES = ['past_activity','expired_old'];
let items = [], filter = '全部', keyword = '', pointType = '', dateRange = 'all', dateValue = '', personalMode = false;
let favoriteIds = new Set(), favoriteOnly = false, activeDetailId = '', role = 'user';
let statusFilter = '全部', statusOptions = [];
let profileData = null, moduleDefs = [], signupIds = new Set(), signupOnly = false, signupPoints = {};
function authToken(){return localStorage.getItem('activity_token');}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function load(){
  const t=authToken();
  const favReq=t
    ? fetch('/api/favorites',{headers:{'Authorization':'Bearer '+t}}).then(r=>r.json()).catch(()=>({ids:[]}))
    : Promise.resolve({ids:[]});
  const meReq=t
    ? fetch('/api/auth/me',{headers:{'Authorization':'Bearer '+t}}).then(r=>r.json()).catch(()=>({role:'user'}))
    : Promise.resolve({role:'user'});
  const statusReq=fetch('/api/statuses').then(r=>r.json()).catch(()=>({items:[]}));
  const profileReq=t?fetch('/api/profile',{headers:{'Authorization':'Bearer '+t}}).then(r=>r.json()).catch(()=>null):Promise.resolve(null);
  const signupReq=t?fetch('/api/signups',{headers:{'Authorization':'Bearer '+t}}).then(r=>r.json()).catch(()=>({ids:[]})):Promise.resolve({ids:[]});
  Promise.all([fetch('/api/activities').then(r=>r.json()),favReq,meReq,statusReq,profileReq,signupReq]).then(([data,fav,me,statuses,prof,sign])=>{
    items=data.items||[]; favoriteIds=new Set(fav.ids||[]); role=me.role||'user';
    statusOptions=statuses.items||[];
    profileData=prof?prof.profile:null; moduleDefs=prof?prof.modules:[];
    signupPoints=prof?(prof.signup_points||{}):{};
    signupIds=new Set(sign.ids||[]);
    document.getElementById('uploadLink').style.display=role==='admin'?'':'none';
    renderProgress();
    render();
    const detailId=new URLSearchParams(location.search).get('id');
    if(detailId)detail(detailId);
  });
}
function pointParts(p){
  const m=String(p||'').match(/^(.*?)(\\d+(?:\\.\\d+)?)\\s*$/);
  if(!m) return null;
  return {type:m[1].trim()||'其他', count:parseFloat(m[2])};
}
function fmtNum(n){return Number.isInteger(n)?String(n):String(n);}
function pubDate(i){return String(i.publish_time||i.created_at||'').slice(0,10);}
function today(){return new Date().toISOString().slice(0,10);}
function renderStats(){
  const totals={};
  items.filter(i=>String(i.created_at||'').slice(0,10)===today()).forEach(i=>{
    const p=pointParts(i.points); if(!p)return;
    totals[p.type]=(totals[p.type]||0)+p.count;
  });
  const types=Object.keys(totals);
  let html='<div class="stat"><b>'+items.length+'</b><span>活动总数</span></div>'+
           '<div class="stat"><b>'+new Set(items.map(i=>i.category||'其他')).size+'</b><span>参与分类</span></div>';
  html += types.length
    ? types.map(t=>'<div class="stat"><b>'+fmtNum(totals[t])+'</b><span>'+esc(t)+' · 今日合计</span></div>').join('')
    : '<div class="stat"><b>0</b><span>今日积分</span></div>';
  document.getElementById('stats').innerHTML=html;
}
async function refreshUserData(){
  const t=authToken();
  if(!t)return;
  const h={'Authorization':'Bearer '+t};
  const [prof,sign]=await Promise.all([
    fetch('/api/profile',{headers:h}).then(r=>r.ok?r.json():null),
    fetch('/api/signups',{headers:h}).then(r=>r.ok?r.json():{ids:[]})
  ]);
  if(prof){
    profileData=prof.profile;
    moduleDefs=prof.modules||[];
    signupPoints=prof.signup_points||{};
  }
  signupIds=new Set(sign.ids||[]);
  renderProgress();
  render();
}
function renderProgress(){
  const box=document.getElementById('progressGrid');
  if(!profileData||!moduleDefs.length){
    box.innerHTML='<span class="status">登录后查看你的积分进度</span>';return;
  }
  box.innerHTML=moduleDefs.map(m=>{
    const current=Number(profileData[m.key]||0), target=Number(m.target||0);
    const pending=Number(signupPoints[m.key]||0);
    const solidPct=target?Math.min(100,current/target*100):0;
    const totalPct=target?Math.min(100,(current+pending)/target*100):0;
    const extraPct=Math.max(0,totalPct-solidPct);
    const gap=Math.max(0,target-current-pending).toFixed(2);
    const sub=pending>0
      ? '已报名 +'+pending.toFixed(2)+' · 预计 '+(current+pending).toFixed(2)+'，还差 '+gap+' 分'
      : '还差 '+gap+' 分';
    return '<div class="progress-item"><div class="top"><span>'+esc(m.label)+'</span><span>'+
      current.toFixed(2)+' / '+target.toFixed(0)+'</span></div>'+
      '<div class="bar"><i style="width:'+solidPct.toFixed(1)+'%"></i>'+
      (extraPct>0?'<b class="pending" style="left:'+solidPct.toFixed(1)+'%;width:'+extraPct.toFixed(1)+'%"></b>':'')+
      '</div><div class="sub">'+esc(sub)+'</div></div>';
  }).join('');
}
function matchDate(i){
  if(dateRange==='all')return true;
  const d=pubDate(i); if(!d)return false;
  if(dateRange==='today')return d===today();
  if(dateRange==='7d'){const diff=(new Date(today())-new Date(d))/86400000;return diff>=0&&diff<7;}
  if(dateRange==='custom')return !dateValue||d===dateValue;
  return true;
}
function render(){
  renderStats();
  const cats=['全部',...new Set(items.map(i=>i.category||'其他'))];
  document.getElementById('filters').innerHTML=cats.map(c=>
    '<button class="chip '+(c===filter?'active':'')+'" data-cat="'+esc(c)+'">'+esc(c)+'</button>').join('');
  document.querySelectorAll('.chip:not(.status-chip)').forEach(el=>el.onclick=()=>{filter=el.dataset.cat;render();});
  const statusList=['全部',...statusOptions.map(o=>o.label)];
  document.getElementById('statusChips').innerHTML=statusList.map(s=>
    '<button class="chip status-chip '+(s===statusFilter?'active':'')+'" data-status="'+esc(s)+'">'+esc(s)+'</button>').join('');
  document.querySelectorAll('.status-chip').forEach(el=>el.onclick=()=>{statusFilter=el.dataset.status;render();});

  const sel=document.getElementById('pointType');
  const types=[...new Set(items.map(i=>(pointParts(i.points)||{}).type).filter(Boolean))];
  sel.innerHTML='<option value="">全部积分类型</option>'+
    types.map(t=>'<option value="'+esc(t)+'"'+(t===pointType?' selected':'')+'>'+esc(t)+'</option>').join('');

  const shown=items.filter(i=>{
    if(personalMode && (i.boost||0)<=0)return false;
    if(favoriteOnly && !favoriteIds.has(i.id))return false;
    if(signupOnly && !signupIds.has(i.id))return false;
    if(statusFilter!=='全部' && i.status_label!==statusFilter)return false;
    if(filter!=='全部'&&(i.category||'其他')!==filter)return false;
    const p=pointParts(i.points);
    if(pointType&&(!p||p.type!==pointType))return false;
    if(!matchDate(i))return false;
    if(keyword){
      const hay=[i.title,i.category,i.points,i.content,i.points_rule,i.time,
                 (i.links||{})['原文链接'],(i.links||{})['报名问卷']].join(' ').toLowerCase();
      if(!hay.includes(keyword))return false;
    }
    return true;
  });
  const tiles=shown.map(i=>{
    const module=i.module_label||'其他';
    const color=MODULE_COLORS[module]||'#8b95a7';
    const stateClass=PAST_STATUSES.includes(i.status)?' past':(REG_CLOSED_STATUSES.includes(i.status)?' reg-closed':'');
    return '<div class="tile'+stateClass+'" data-id="'+esc(i.id)+'">'+
      '<div class="ribbon" style="background:'+color+'"><span>'+esc(module)+
        '</span><span>'+esc(i.points||'')+'</span></div>'+
      '<div class="body">'+
      '<span class="tag">'+esc(i.category||'其他')+'</span>'+
      (personalMode && i.personal_index!=null
        ? '<div class="score">'+esc(i.personal_index)+'<small>/10</small></div>'+
          '<div class="orig">原 '+esc(i.base_score)+'</div>'
        : '<div class="score">'+esc(i.score)+'<small>/10</small></div>')+
      '<h3>'+esc(i.title)+'</h3>'+
      '<div class="info">'+esc(i.time)+
      '<br><span class="tag" style="margin-top:6px">'+esc(i.status_label||'未知状态')+'</span>'+
      (signupIds.has(i.id)?'<span class="tag" style="margin-top:6px">已报名 ✓</span>':'')+
      '</div>'+
      ((favoriteIds.has(i.id)||signupIds.has(i.id))
        ? '<div class="tile-actions">'+
          (favoriteIds.has(i.id)?'<button data-fav="'+esc(i.id)+'" title="取消收藏">★ 取消</button>':'')+
          (signupIds.has(i.id)?'<button data-signup="'+esc(i.id)+'" title="取消报名">✓ 取消</button>':'')+
          '</div>' : '')+
      '</div></div>';
  }).join('');
  document.getElementById('grid').innerHTML=tiles+
    '<div class="tile add" id="addTile"><div><div class="plus">+</div><div>录入新活动</div></div></div>'+
    (shown.length?'':'<div class="empty">'+
      (signupOnly?'还没有标记已报名的活动，点开卡片标记':
       favoriteOnly?'还没有收藏活动，点开任意活动卡片收藏':
       personalMode?'当前没有缺口模块的活动，可到「我的积分」调整档案':
       '还没有活动，点右上角「录入活动」开始')+
      '</div>');
  document.querySelectorAll('.tile[data-id]').forEach(el=>el.onclick=()=>detail(el.dataset.id));
  document.querySelectorAll('[data-fav]').forEach(btn=>btn.onclick=async e=>{
    e.stopPropagation();
    const res=await fetch('/api/favorites/'+btn.dataset.fav,{method:'DELETE',
      headers:{'Authorization':'Bearer '+authToken()}});
    if(res.ok){favoriteIds.delete(btn.dataset.fav);render();}
  });
  document.querySelectorAll('[data-signup]').forEach(btn=>btn.onclick=async e=>{
    e.stopPropagation();
    const res=await fetch('/api/signups/'+btn.dataset.signup,{method:'DELETE',
      headers:{'Authorization':'Bearer '+authToken()}});
    if(res.ok)await refreshUserData();
  });
  document.getElementById('addTile').onclick=()=>location.href='/';
}
function detail(id){
  const i=items.find(x=>x.id===id); if(!i)return;
  activeDetailId=id;
  let askHistory=[];
  const l=i.links||{};
  const rows=[['推荐分数',i.score+' / 10'],['活动时间',i.activity_time],['报名时间',i.registration_time],
    ['活动状态',i.status_label||'未知状态'],
    ['积分类型及数量',i.points],['活动分类',i.category],['怎么拿分',i.points_rule],['活动内容',i.content]];
  if(profileData && moduleDefs.length && i.module){
    const def=moduleDefs.find(m=>m.key===i.module);
    if(def){
      const cur=Number(profileData[i.module]||0), tgt=Number(def.target||0);
      const pending=Number(signupPoints[i.module]||0);
      const text=cur.toFixed(2)+' / '+tgt.toFixed(0)+
        (pending>0?'（已报名 +'+pending.toFixed(2)+'）':'')+
        '，还差 '+Math.max(0,tgt-cur-pending).toFixed(2)+' 分';
      rows.splice(2,0,['该活动积分种类',def.label],['已拥有 / 毕业需要',text]);
    }
  }
  if(personalMode && i.personal_index!=null){
    rows.splice(1,0,['个人推荐指数',i.personal_index+' / 10（原 '+i.base_score+'）'],
                     ['匹配模块',i.module_label],['加权理由',i.reason]);
  }
  document.getElementById('modal').innerHTML=
    '<h2>'+esc(i.title)+'</h2><div class="badges"><span class="badge">'+esc(i.category||'其他')+
    '</span><span class="badge">推荐 '+esc(i.score)+'/10</span><span class="badge">'+esc(i.time)+'</span></div>'+
    rows.map(r=>'<div class="detail-row"><div class="k">'+esc(r[0])+'</div><div class="v">'+esc(r[1])+'</div></div>').join('')+
    ((Array.isArray(l['报名问卷列表'])?l['报名问卷列表']:String(l['报名问卷']||'').split(/\\n+/))
      .map(s=>String(s).trim()).filter(Boolean)
      .map(u=>'<div class="detail-row"><div class="k">报名问卷</div><div class="v"><a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(u)+'</a></div></div>').join(''))+
    (l['原文链接']?'<div class="detail-row"><div class="k">原文链接</div><div class="v"><a href="'+esc(l['原文链接'])+'" target="_blank" rel="noopener">'+esc(l['原文链接'])+'</a></div></div>':'')+
    '<div class="actions"><button class="ghost" id="close">关闭</button>'+
    '<button id="analyzeBtn">AI分析详细信息</button>'+
    '<button class="ghost" id="favDetailBtn">'+(favoriteIds.has(id)?'已收藏 ★':'收藏 ☆')+'</button>'+
    '<button class="ghost" id="signupDetailBtn">'+(signupIds.has(id)?'已报名 ✓':'标记已报名')+'</button>'+
    (role==='admin'?'<button class="danger" id="delBtn">删除这条</button>':'')+'</div>'+
    '<div class="analysis" id="analysisBox" style="display:none"></div>'+
    '<div class="ask-box" id="askBox" style="display:none">'+
      '<label for="askInput">对这个活动有疑问？问 AI（简短回答）</label>'+
      '<div class="row" style="margin-top:0"><input id="askInput" maxlength="300" placeholder="例如：需要上传什么格式？" '+
      'autocomplete="off"><button id="askSend">发送</button></div>'+
      '<div class="ask-log" id="askLog"></div>'+
    '</div>';
  document.getElementById('overlay').classList.add('show');
  document.getElementById('close').onclick=close;
  document.getElementById('analyzeBtn').onclick=async()=>{
    const box=document.getElementById('analysisBox');
    const btn=document.getElementById('analyzeBtn');
    const t=authToken();
    if(!t){location.href='/login';return;}
    const originalText=btn.textContent;
    btn.disabled=true; btn.textContent='分析中…';
    box.style.display='block'; box.textContent='正在分析中…';
    document.getElementById('askBox').style.display='block';
    try {
      const res=await fetch('/api/activities/'+id+'/analyze',{
        method:'POST',headers:{'Authorization':'Bearer '+t}});
      if(res.status===401){localStorage.removeItem('activity_token');location.href='/login';return;}
      if(!res.ok){box.textContent='分析失败（'+res.status+'）';return;}
      const reader=res.body.getReader(), decoder=new TextDecoder('utf-8');
      let started=false;
      while(true){
        const {done,value}=await reader.read();
        if(done)break;
        const piece=decoder.decode(value,{stream:true});
        if(!piece)continue;
        if(!started){box.textContent='';started=true;}
        box.textContent+=piece;
      }
      const tail=decoder.decode();
      if(tail){
        if(!started){box.textContent='';started=true;}
        box.textContent+=tail;
      }
      if(!started && !box.textContent)box.textContent='分析完成，但没有生成内容';
    } catch(e) {
      box.textContent='分析失败：'+e.message;
    } finally {
      btn.disabled=false; btn.textContent=originalText;
    }
  };
  const askInput=document.getElementById('askInput');
  const askSend=document.getElementById('askSend');
  const askLog=document.getElementById('askLog');
  const addBubble=(type,text)=>{
    const el=document.createElement('div');
    el.className='ask-msg '+type; el.textContent=text;
    askLog.appendChild(el); askLog.scrollTop=askLog.scrollHeight;
    return el;
  };
  const sendAsk=async()=>{
    const q=askInput.value.trim(); if(!q)return;
    const t=authToken(); if(!t){location.href='/login';return;}
    askInput.value=''; askSend.disabled=true; askSend.textContent='发送中…';
    addBubble('q',q);
    const aBubble=addBubble('a','正在回答…');
    try {
      const res=await fetch('/api/activities/'+id+'/ask',{method:'POST',
        headers:{'Content-Type':'application/json','Authorization':'Bearer '+t},
        body:JSON.stringify({question:q,history:askHistory})});
      if(res.status===401){localStorage.removeItem('activity_token');location.href='/login';return;}
      const data=await res.json();
      if(!res.ok)throw new Error(data.detail||'回答失败');
      const ans=data.answer||'原文没写这个';
      aBubble.textContent=ans;
      askHistory.push({q:q,a:ans});
      if(askHistory.length>5)askHistory.shift();
    } catch(e) {
      aBubble.textContent='回答失败：'+e.message;
    } finally {
      askSend.disabled=false; askSend.textContent='发送';
    }
  };
  askSend.onclick=sendAsk;
  askInput.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();sendAsk();}};
  document.getElementById('favDetailBtn').onclick=async()=>{
    const t=authToken();
    if(!t){location.href='/login';return;}
    const already=favoriteIds.has(id);
    const res=await fetch('/api/favorites/'+id,{method:already?'DELETE':'POST',
      headers:{'Authorization':'Bearer '+t}});
    if(!res.ok){alert('操作失败');return;}
    if(already)favoriteIds.delete(id);else favoriteIds.add(id);
    document.getElementById('favDetailBtn').textContent=already?'收藏 ☆':'已收藏 ★';
    if(favoriteOnly)render();
  };
  document.getElementById('signupDetailBtn').onclick=async()=>{
    const t=authToken();
    if(!t){location.href='/login';return;}
    const already=signupIds.has(id);
    const res=await fetch('/api/signups/'+id,{method:already?'DELETE':'POST',
      headers:{'Authorization':'Bearer '+t}});
    if(!res.ok){alert('操作失败');return;}
    document.getElementById('signupDetailBtn').textContent=already?'标记已报名':'已报名 ✓';
    await refreshUserData();
  };
  if(role==='admin')document.getElementById('delBtn').onclick=async()=>{
    if(!confirm('确定删除这条活动？'))return;
    const t=authToken();
    const res=await fetch('/api/activities/'+id,{method:'DELETE',headers:{'Authorization':'Bearer '+t}});
    if(!res.ok){alert('删除失败');return;}
    close();load();
  };
}
function close(){document.getElementById('overlay').classList.remove('show');}
document.getElementById('overlay').onclick=e=>{if(e.target.id==='overlay')close();};
document.getElementById('signupBtnTop').onclick=()=>{
  if(!authToken()){location.href='/login';return;}
  signupOnly=!signupOnly;
  document.getElementById('signupBtnTop').textContent=signupOnly?'显示全部活动':'我的报名';
  render();
};
document.getElementById('favBtn').onclick=()=>{
  if(!authToken()){location.href='/login';return;}
  favoriteOnly=!favoriteOnly;
  document.getElementById('favBtn').textContent=favoriteOnly?'显示全部活动':'我的收藏';
  render();
};
document.getElementById('personalBtn').onclick=async()=>{
  const btn=document.getElementById('personalBtn');
  if(personalMode){personalMode=false;btn.textContent='个性化打分';load();return;}
  const token=localStorage.getItem('activity_token');
  if(!token){location.href='/login';return;}
  const res=await fetch('/api/recommendations',{headers:{'Authorization':'Bearer '+token}});
  if(res.status===401){localStorage.removeItem('activity_token');location.href='/login';return;}
  const data=await res.json();
  items=data.items; personalMode=true; filter='全部'; keyword=''; pointType=''; dateRange='all'; dateValue='';
  document.getElementById('search').value='';
  btn.textContent='按个人指数排序中';
  render();
};
function doSearch(){keyword=document.getElementById('search').value.trim().toLowerCase();render();}
document.getElementById('searchBtn').onclick=doSearch;
document.getElementById('search').onkeydown=e=>{if(e.key==='Enter')doSearch();};
document.getElementById('filterBtn').onclick=()=>document.getElementById('filterPanel').classList.toggle('show');
document.getElementById('pointType').onchange=e=>{pointType=e.target.value;render();};
document.getElementById('dateRange').onchange=e=>{
  dateRange=e.target.value;
  document.getElementById('dateField').style.display=dateRange==='custom'?'flex':'none';
  render();
};
document.getElementById('dateValue').onchange=e=>{dateValue=e.target.value;render();};
document.getElementById('resetFilter').onclick=()=>{
  keyword='';pointType='';dateRange='all';dateValue='';filter='全部';statusFilter='全部';
  document.getElementById('search').value='';
  document.getElementById('pointType').value='';
  document.getElementById('dateRange').value='all';
  document.getElementById('dateValue').value='';
  document.getElementById('dateField').style.display='none';
  render();
};
load();
</script></body></html>
"""

PROFILE_PAGE = PROFILE_PAGE.replace("__COMMON_CSS__", COMMON_CSS)
LOGIN_PAGE = LOGIN_PAGE.replace("__COMMON_CSS__", COMMON_CSS)
UPLOAD_PAGE = UPLOAD_PAGE.replace("__COMMON_CSS__", COMMON_CSS)
BOARD_PAGE = BOARD_PAGE.replace("__COMMON_CSS__", COMMON_CSS)
