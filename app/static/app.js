const api = async (path, options={}) => {
  const r = await fetch(path, {headers:{'Content-Type':'application/json'}, ...options});
  if(!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
};
const state={page:'overview',batches:[],workers:[],licenses:{},metrics:{},decisions:[],events:[],artifacts:{items:[]}};
const $=s=>document.querySelector(s);
const badge=v=>`<span class="badge ${String(v).toLowerCase()}">${v||'-'}</span>`;
const fmt=n=>Number(n||0).toLocaleString(undefined,{maximumFractionDigits:2});

async function refresh(){
  try{
    const [batches,workers,licenses,metrics,decisions,events,artifacts]=await Promise.all([
      api('/api/v1/batches?limit=100'),api('/api/v1/workers'),api('/api/v1/licenses'),
      api('/api/v1/metrics'),api('/api/v1/scheduler/decisions?limit=100'),
      api('/api/v1/events?limit=100'),api('/api/v1/artifacts?limit=100')
    ]);
    Object.assign(state,{batches:batches.items||[],workers:workers.items||[],licenses,metrics,decisions:decisions.items||[],events:events.items||[],artifacts});
    $('#health-label').textContent='Backend healthy';
    render();
  }catch(e){$('#health-label').textContent='Backend unavailable';}
}
function overview(){
  const m=state.metrics;
  return `<div class="grid grid-4">
  ${metric('Submitted batches',m.submitted_batches)}${metric('Active tasks',m.running_tasks)}
  ${metric('Succeeded',m.successful_tasks,'success')}${metric('Failed',m.failed_tasks,'danger')}</div>
  <div class="grid grid-2" style="margin-top:16px"><div class="card"><h2>Task lifecycle</h2>${lifecycle(m.tasks_by_state||{})}</div>
  <div class="card"><h2>Worker capacity</h2><div class="split-list">${workerSummary()}</div></div></div>
  <div class="card" style="margin-top:16px"><h2>Recent batches</h2>${batchTable(state.batches.slice(0,8))}</div>`;
}
function metric(label,value,tone=''){return `<div class="card metric">${label}<strong>${fmt(value)}</strong><small>${tone==='success'?'Operational':tone==='danger'?(value?'Needs review':'Clear'):'Live state'}</small></div>`}
function lifecycle(counts){return Object.entries(counts).map(([k,v])=>`<div class="split-row"><span>${badge(k)}</span><strong>${v}</strong></div>`).join('')||'<div class="empty">No task state data</div>'}
function workerSummary(){return state.workers.map(w=>`<div class="split-row"><span>${w.id}<br><small>${w.tools.join(', ')}</small></span><strong>${badge(w.healthy?'healthy':'unhealthy')}</strong></div>`).join('')||'<div class="empty">No workers registered</div>'}
function batchTable(rows){
  if(!rows.length)return '<div class="empty">No batches submitted</div>';
  return `<div class="table-wrap"><table class="table"><thead><tr><th>Batch</th><th>Scheduler</th><th>Status</th><th>Created</th><th></th></tr></thead><tbody>${rows.map(b=>`<tr><td><strong>${esc(b.name)}</strong><br><small>${b.id}</small></td><td>${b.scheduler.toUpperCase()}</td><td>${Object.entries(b.status_counts||{}).map(([k,v])=>`${badge(k)} ${v}`).join(' ')}</td><td>${time(b.created_at)}</td><td><button class="btn secondary" onclick="openBatch('${b.id}')">Monitor</button></td></tr>`).join('')}</tbody></table></div>`;
}
function submitPage(){return `<div class="grid grid-2"><div class="card"><h2>Submit simulation workload</h2><form id="submit-form" class="form">
<div class="field"><label>Batch name</label><input id="batch-name" value="local-semiconductor-run" required></div>
<div class="grid grid-2"><div class="field"><label>Scheduler</label><select id="scheduler"><option value="cars">CARS</option><option value="fifo">FIFO</option><option value="round_robin">Round Robin</option></select></div><div class="field"><label>Duration (seconds)</label><input id="duration" type="number" min="0" max="3600" step="0.01" value="0.05"></div></div>
<div class="grid grid-2"><div class="field"><label>Candidate count</label><input id="candidate-count" type="number" min="1" max="100" value="3"></div><div class="field"><label>Failure attempts</label><input id="failures" type="number" min="0" max="20" value="0"></div></div>
<label><input id="pruning" type="checkbox"> Enable screening pruning</label><div class="field" id="threshold-field" hidden><label>Pruning threshold</label><input id="threshold" type="number" min="0" max="1" step="0.01" value="0.25"></div>
<div class="actions"><button class="btn" type="submit">Submit workload</button><button class="btn secondary" type="button" onclick="location.hash='batches'">View batches</button></div></form></div>
<div class="card"><h2>Workflow DAG</h2><div class="split-list"><div class="split-row"><span>1. Screening</span><span class="badge">synthetic</span></div><div class="split-row"><span>2. Circuit simulation</span><span class="badge">ngspice/synthetic</span></div><div class="split-row"><span>3. EM simulation</span><span class="badge">openEMS/synthetic</span></div><div class="split-row"><span>4. Parameter extraction</span><span class="badge">synthetic</span></div><div class="split-row"><span>5. Evaluation</span><span class="badge">synthetic</span></div></div></div></div>`}
async function submitForm(e){
 e.preventDefault();const count=+$('#candidate-count').value;
 const candidates=Array.from({length:count},(_,i)=>({name:`candidate-${i+1}`,parameters:{seed:i+1,adapters:{circuit:'synthetic',em:'synthetic'},resistance_ohm:1000+i*250}}));
 try{const b=await api('/api/v1/batches',{method:'POST',body:JSON.stringify({name:$('#batch-name').value,scheduler:$('#scheduler').value,synthetic_duration_seconds:+$('#duration').value,fail_first_attempts:+$('#failures').value,pruning_enabled:$('#pruning').checked,pruning_threshold:+$('#threshold').value,candidates})});toast(`Submitted batch ${b.id}`);state.page='batches';setPage('batches');}catch(e){toast(e.message)}
}
function batches(){return `<div class="card"><h2>Simulation batches</h2>${batchTable(state.batches)}</div>`}
function openBatch(id){state.selectedBatch=id;state.page='tasks';setPage('tasks')}
function tasks(){
 const b=state.batches.find(x=>x.id===state.selectedBatch)||state.batches[0];
 if(!b)return '<div class="card"><div class="empty">Submit a workload to begin task monitoring</div></div>';
 const tasks=b.candidates.flatMap(c=>c.tasks.map(t=>({...t,candidate:c.name})));
 return `<div class="card"><h2>Task monitor — ${esc(b.name)}</h2>${taskTable(tasks)}</div>`;
}
function taskTable(rows){if(!rows.length)return '<div class="empty">No tasks</div>';return `<div class="table-wrap"><table class="table"><thead><tr><th>Candidate</th><th>Stage</th><th>State</th><th>Worker</th><th>Attempt</th><th>Artifact</th></tr></thead><tbody>${rows.map(t=>`<tr><td>${esc(t.candidate)}</td><td>${t.kind}</td><td>${badge(t.state)}</td><td>${t.worker_id||'-'}</td><td>${t.attempt||0}</td><td><small>${t.artifact_hash?t.artifact_hash.slice(0,12)+'…':'-'}</small></td></tr>`).join('')}</tbody></table></div>`}
function scheduler(){return `<div class="grid grid-2"><div class="card"><h2>Scheduling decisions</h2><div class="table-wrap">${decisionTable()}</div></div><div class="card"><h2>CARS heuristic</h2><div class="split-list"><div class="split-row"><span>Resource fit</span><strong>CPU + memory</strong></div><div class="split-row"><span>Tool affinity</span><strong>Required adapter</strong></div><div class="split-row"><span>Reliability</span><strong>Historical failures</strong></div><div class="split-row"><span>Capacity</span><strong>Available concurrency</strong></div></div></div></div>`}
function decisionTable(){if(!state.decisions.length)return '<div class="empty">No decisions yet</div>';return `<table class="table"><thead><tr><th>Task</th><th>Worker</th><th>Strategy</th><th>Score</th></tr></thead><tbody>${state.decisions.slice(0,30).map(d=>`<tr><td><small>${d.task_id.slice(0,8)}</small></td><td>${d.worker_id||'-'}</td><td>${d.strategy.toUpperCase()}</td><td>${d.score===null?'—':fmt(d.score)}</td></tr>`).join('')}</tbody></table>`}
function workers(){return `<div class="grid grid-2">${state.workers.map(w=>`<div class="card"><h2>${esc(w.id)} ${badge(w.healthy?'healthy':'unhealthy')}</h2><div class="split-list"><div class="split-row"><span>CPU capacity</span><strong>${w.cpu_capacity}</strong></div><div class="split-row"><span>Memory</span><strong>${w.memory_mb} MB</strong></div><div class="split-row"><span>Concurrency</span><strong>${w.max_concurrency}</strong></div><div class="split-row"><span>Tools</span><strong>${w.tools.join(', ')}</strong></div></div></div>`).join('')||'<div class="card empty">No local workers registered</div>'}</div>`}
function licenses(){return `<div class="grid grid-4">${Object.entries(state.licenses).map(([name,v])=>`<div class="card metric">${esc(name)}<strong>${v.available}/${v.capacity}</strong><small>${v.leased} leased</small></div>`).join('')||'<div class="card">No license pools</div>'}</div>`}
function artifacts(){return `<div class="card"><h2>Artifact repository</h2><div class="table-wrap">${state.artifacts.items.length?`<table class="table"><thead><tr><th>SHA-256</th><th>Size</th><th>Storage</th><th>Created</th></tr></thead><tbody>${state.artifacts.items.map(a=>`<tr><td><small>${a.hash}</small></td><td>${a.size_bytes} bytes</td><td>${esc(a.path)}</td><td>${time(a.created_at)}</td></tr>`).join('')}</tbody></table>`:'<div class="empty">Artifacts appear after task completion</div>'}</div></div>`}
function logs(){return `<div class="card"><h2>Execution logs</h2><div class="log">${state.events.length?state.events.map(e=>`<div class="log-row">${time(e.created_at)}  [${esc(e.event_type)}]  ${e.task_id?`task=${e.task_id.slice(0,8)} `:''}${e.worker_id?`worker=${esc(e.worker_id)} `:''}${esc(JSON.stringify(e.details))}</div>`).join(''):'<div class="empty" style="color:#9aabc0">No execution events</div>'}</div></div>`}
function benchmarks(){return `<div class="card"><h2>Benchmark results</h2><div class="actions" style="margin-bottom:16px"><button class="btn" onclick="runBench()">Run 50-candidate benchmark</button></div><div id="benchmark-output"><div class="empty">Run the benchmark for measured local simulation results</div></div></div>`}
async function runBench(){const r=await api('/api/v1/benchmarks/run?candidates=50&seed=2026',{method:'POST'});const max=Math.max(...r.results.map(x=>x.makespan_seconds));$('#benchmark-output').innerHTML=`<div class="chart">${r.results.map(x=>`<div class="bar" style="height:${Math.max(8,x.makespan_seconds/max*180)}px"><b>${x.makespan_seconds}s</b><span>${x.strategy}</span></div>`).join('')}</div><div class="table-wrap" style="margin-top:36px"><table class="table"><thead><tr><th>Strategy</th><th>Makespan</th><th>Queue wait</th><th>CPU utilization</th></tr></thead><tbody>${r.results.map(x=>`<tr><td>${x.strategy}</td><td>${x.makespan_seconds}s</td><td>${x.mean_queue_wait_seconds}s</td><td>${fmt(x.worker_cpu_utilization*100)}%</td></tr>`).join('')}</tbody></table></div>`}
function settings(){return `<div class="grid grid-2"><div class="card"><h2>Local runtime</h2><div class="split-list"><div class="split-row"><span>Database</span><strong>SQLite</strong></div><div class="split-row"><span>Execution</span><strong>Local worker processes</strong></div><div class="split-row"><span>Artifact storage</span><strong>Local SHA-256 files</strong></div><div class="split-row"><span>API documentation</span><strong><a href="/docs" target="_blank">Open Swagger</a></strong></div></div></div><div class="card"><h2>Control plane health</h2><div class="split-list"><div class="split-row"><span>Workers</span><strong>${state.metrics.worker_count||0}</strong></div><div class="split-row"><span>Scheduled decisions</span><strong>${state.metrics.scheduling_decisions||0}</strong></div><div class="split-row"><span>Mean execution</span><strong>${fmt(state.metrics.mean_execution_seconds)} s</strong></div><div class="split-row"><span>Cache hit rate</span><strong>${fmt((state.metrics.artifact_cache_hit_rate||0)*100)}%</strong></div></div></div></div>`}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function time(v){return v?new Date(v).toLocaleTimeString():'-'}
function toast(v){const t=$('#toast');t.textContent=v;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600)}
function setPage(page){
 state.page=page;document.querySelectorAll('.nav-item').forEach(n=>n.classList.toggle('active',n.dataset.page===page));
 $('#page-title').textContent=page==='submit'?'Submit workload':page[0].toUpperCase()+page.slice(1).replace('batches','Simulation batches');
 const renderers={overview,submit:submitPage,batches,tasks,scheduler,workers,licenses,artifacts,logs,benchmarks,settings};
 $('#content').innerHTML=renderers[page]?renderers[page]():'<div class="card empty">Page unavailable</div>';
 if(page==='submit'){ $('#pruning').onchange=e=>$('#threshold-field').hidden=!e.target.checked; $('#submit-form').onsubmit=submitForm;}
}
document.querySelectorAll('.nav-item').forEach(n=>n.onclick=()=>setPage(n.dataset.page));
setInterval(()=>{$('#clock').textContent=new Date().toLocaleTimeString()},1000);
setInterval(refresh,2000);refresh();setPage('overview');
