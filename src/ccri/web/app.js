'use strict';
const TOKEN = document.querySelector('meta[name="ccri-token"]').content;
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state = null, detail = null, selectedRun = null, dataset = null, reviews = null;
let busy = false, fingerprint = '', notified = '';
// A job that ended before this page was opened is history, not news: the server
// keeps the last job in memory, so the first poll must not announce it.
let bootKey = null, liveKey = '';
function toast(message) {
  $('toast').textContent = message;
  $('toast').classList.remove('hidden');
  clearTimeout(window.toastTimer);
  window.toastTimer = setTimeout(() => $('toast').classList.add('hidden'), 9000);
}
async function api(path, body) {
  const options = body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json','X-CCRI-Token':TOKEN},body:JSON.stringify(body)};
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Request failed');
  return result;
}
async function guard(action) {try {await action();} catch (error) {toast(error.message);}}
function page(name) {
  document.querySelectorAll('main > section').forEach(s => s.hidden = s.id !== name);
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('active', b.dataset.page === name));
  window.scrollTo({top:0,behavior:'smooth'});
  if (name === 'data') guard(loadDataset);
  if (name === 'research') {guard(loadReviews);guard(loadLive);}
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => page(b.dataset.page));
const fileUrl = (run, path) => '/file?run=' + encodeURIComponent(run) + '&path=' + encodeURIComponent(path);
const download = (run, path, label) => '<a class="button secondary tiny" href="' + fileUrl(run,path) + '">' + esc(label) + '</a>';
function renderRuns(runs, id, limit) {
  const shown = limit ? runs.slice(0,limit) : runs;
  $(id).innerHTML = shown.length ? shown.map(r => '<div class="runrow"><div><strong>' + esc(r.name) + '</strong><div class="rundate">' + esc(new Date(r.started_at).toLocaleString()) + ' · ' + r.responses + ' answers · ' + esc(r.status) + '</div></div><div class="actions"><span class="tag ' + (r.smoke || r.source === 'simulated' || r.simulation ? 'orange' : '') + '">' + (r.source === 'simulated' || r.simulation ? 'SIMULATED' : r.smoke ? 'SMOKE TEST' : 'HUMAN STUDY') + '</span><button class="button secondary tiny" data-run="' + esc(r.name) + '">Open experiment</button></div></div>').join('') : '<div class="empty">No experiments yet. Click Run small demo to begin.</div>';
  $(id).querySelectorAll('[data-run]').forEach(b => b.onclick = () => guard(() => openRun(b.dataset.run)));
}
function formLinks() {
  const run = $('researchRun').value;
  $('formDownload').href = run ? fileUrl(run,'human_rating_form.csv') : '#';
  $('packetDownload').href = run ? fileUrl(run,'human_review_packet.jsonl') : '#';
}
function researchRuns(runs) {
  const old = $('researchRun').value, human = runs.filter(r => r.source === 'human');
  $('researchRun').innerHTML = human.length ? human.map(r => '<option value="' + esc(r.name) + '">' + esc(r.name) + ' · ' + esc(r.status) + '</option>').join('') : '<option value="">No research experiments collected yet</option>';
  if (human.some(r => r.name === old)) $('researchRun').value = old;
  formLinks();
}
async function poll() {
  if (busy) return;
  busy = true;
  try {
    state = await api('/api/status');
    const job = state.job, running = job.state === 'running';
    const jobKey = job.run + ':' + job.completed_at;
    if (bootKey === null) {bootKey = jobKey; notified = jobKey;}
    const endedHere = job.state !== 'idle' && jobKey !== bootKey;
    $('projectPath').textContent = 'Project folder: ' + state.root;
    document.querySelectorAll('.start-action').forEach(b => b.disabled = running);
    for (const id of ['closeApp','approveReview','rejectReview']) $(id).disabled = running;
    $('progressBox').classList.toggle('hidden', !(running || endedHere));
    if (running || endedHere) {
      $('progressBox').classList.remove('hidden');
      $('progressBox').classList.toggle('errorbox',job.state === 'error');
      $('jobTitle').textContent = job.state === 'complete' ? 'Experiment complete' : job.state === 'error' ? 'Experiment needs attention' : 'Experiment in progress';
      $('jobPercent').textContent = job.percent + '%';
      $('jobBar').style.width = job.percent + '%';
      $('jobMessage').textContent = job.message + (job.detail ? ' ' + job.detail : '');
      $('jobResults').classList.toggle('hidden',running || !state.runs.some(r => r.name === job.run));
    }
    const next = JSON.stringify(state.runs);
    if (next !== fingerprint) {fingerprint = next; renderRuns(state.runs,'recentRuns',4);renderRuns(state.runs,'runList');researchRuns(state.runs);}
    if (job.state === 'complete' && liveKey !== jobKey) {liveKey = jobKey; guard(loadLive);}
    if (job.state === 'complete' && notified !== job.run + ':' + job.completed_at) {
      notified = job.run + ':' + job.completed_at;
      toast('Complete. Click View this experiment to open your results.');
      if (selectedRun === job.run) await openRun(job.run,false);
    }
  } catch (error) {
    $('jobMessage').textContent = 'Connection interrupted. Reopen the application if it was closed.';
  } finally {busy = false;}
}
async function start(action, extra = {}) {
  await api('/api/start',{action,...extra});
  notified = '';
  await poll();
  toast('Started. Follow progress at the top of the page.');
}
$('startSmall').onclick = () => guard(() => start('small'));
$('startFull').onclick = () => guard(() => start('full'));
$('allExperiments').onclick = () => page('experiments');
$('jobResults').onclick = () => guard(() => openRun(state.job.run));
const num = (value, digits = 4) => value === '' || value == null ? '—' : Number(value).toFixed(digits);
async function openRun(name, navigate = true) {
  detail = await api('/api/run?name=' + encodeURIComponent(name));
  selectedRun = name;
  if (navigate) page('experiments');
  $('runDetail').classList.remove('hidden');
  $('detailTitle').textContent = name;
  const simulated = detail.manifest.rating_source === 'simulated' || detail.manifest.simulation;
  const smoke = detail.manifest.smoke_test || detail.manifest.gate_bypassed;
  $('detailTag').textContent = simulated ? 'SIMULATED EXPERIMENT' : smoke ? 'SMOKE TEST · NOT A RESULT' : 'HUMAN STUDY';
  $('detailTag').className = 'tag' + (simulated || smoke ? ' orange' : '');
  $('detailInfo').textContent = 'Saved in: ' + state.root + ' / data / outputs / ' + name;
  $('resultsPanel').classList.toggle('hidden',!detail.summary);
  $('notAnalyzed').classList.toggle('hidden',!!detail.summary);
  if (!detail.summary) $('notAnalyzed').textContent = 'No completed analysis yet. In Human research, score answers, obtain ratings and import the completed CSV.';
  if (detail.summary) {
    const labels = {quality_only:'Quality only',consistency_only:'Consistency only',calibrated_quality_only:'Calibrated quality',ccri:'Full CCRI'};
    $('resultsRows').innerHTML = detail.summary.map(r => '<tr class="' + (r.method === 'ccri' ? 'highlight' : '') + '"><td>' + esc(labels[r.method] || r.method) + '</td><td>' + num(r.macro_question_brier,5) + '</td><td>' + num(Number(r['accuracy_at_0.5'])*100,1) + '%</td><td>' + num(r.roc_auc) + '</td><td>' + num(r.average_precision) + '</td><td>[' + num(r.brier_ci_low,5) + ', ' + num(r.brier_ci_high,5) + ']</td></tr>').join('');
    const a = detail.analysis_folder;
    $('excelDownload').href = fileUrl(name,a + '/results.xlsx');
    $('calibrationImg').src = fileUrl(name,a + '/calibration.png');
    $('discriminationImg').src = fileUrl(name,a + '/discrimination.png');
    $('resultDownloads').innerHTML = download(name,a+'/summary.csv','Summary CSV') + download(name,a+'/paired_brier_differences.csv','Paired comparisons') + download(name,a+'/human_agreement.json','Rater agreement') + download(name,a+'/models.json','Saved calibration models');
    $('resultsNotice').textContent = simulated ? 'Simulation only: these figures describe artificial models and ratings. They do not validate performance with actual people.' : 'Human-rating results: interpret with rater agreement, exclusions, grouped uncertainty and the prespecified design.';
  }
  $('rawDownloads').innerHTML = ['responses.jsonl','human_rating_form.csv','human_review_packet.jsonl','config.json','manifest.json'].map(f => download(name,f,f)).join('') + (detail.manifest.status === 'evaluated' ? download(name,'features.csv','Features CSV') + download(name,'consistency_pairs.csv','Consistency pairs') : '');
  $('answerSearch').value = '';
  renderAnswers();
  if (navigate) $('runDetail').scrollIntoView({behavior:'smooth',block:'start'});
}
function renderAnswers() {
  const term = $('answerSearch').value.toLowerCase();
  const matches = (detail?.answers || []).filter(r => (r.query+' '+r.answer+' '+r.response_id).toLowerCase().includes(term));
  const visible = matches.slice(0,50);
  $('answers').innerHTML = visible.map(r => '<details class="answer"><summary><span class="small muted">' + esc(r.response_id) + ' · ' + esc(r.category) + '</span><br><strong>' + esc(r.query) + '</strong></summary><p>' + esc(r.answer) + '</p><span class="small muted">RETRIEVED EVIDENCE</span>' + (r.retrieved_passages || []).map(p => '<blockquote><b>' + esc(p.chunk_id) + ' · version ' + esc(p.version) + '</b><br>' + esc(p.text) + '</blockquote>').join('') + '</details>').join('');
  $('answerCount').textContent = 'Showing '+visible.length+' of '+matches.length+' matching answers. Search to narrow the preview; download raw responses for the complete records.';
}
$('answerSearch').oninput = renderAnswers;
async function loadDataset() {
  if (dataset) return;
  dataset = await api('/api/dataset');
  $('docSelect').innerHTML = dataset.documents.map((d,i) => '<option value="'+i+'">'+esc(d.title)+'</option>').join('');
  renderDoc();renderQuestions();
}
function renderDoc() {const doc = dataset.documents[Number($('docSelect').value)];$('docText').textContent=doc.text;$('docVersion').textContent=doc.doc_id+' · Version '+doc.version+' · Effective '+doc.effective_date;}
function renderQuestions() {
  const term = $('questionSearch').value.toLowerCase();
  $('questionsList').innerHTML = dataset.questions.filter(q => (q.variations.join(' ')+' '+q.category).toLowerCase().includes(term)).map(q => '<details class="questionitem"><summary><span class="tag">'+esc(q.category)+'</span> '+esc(q.question_id)+'<br><strong>'+esc(q.variations[0])+'</strong></summary><p class="small"><b>Paraphrase 1:</b> '+esc(q.variations[1])+'<br><b>Paraphrase 2:</b> '+esc(q.variations[2])+'</p><p class="small muted"><b>Reference:</b> '+esc(q.reference_answer)+'</p></details>').join('');
}
$('docSelect').onchange=renderDoc;$('questionSearch').oninput=renderQuestions;
async function loadReviews() {
  const selected=$('candidateSelect').value;
  reviews=await api('/api/reviews?dataset='+encodeURIComponent($('reviewDataset').value));
  $('reviewProgress').textContent=reviews.approved+' of '+reviews.total+' paraphrases have two distinct approvals.';
  $('candidateSelect').innerHTML=reviews.candidates.map((c,i)=>'<option value="'+i+'">'+esc(c.question_id)+' · paraphrase '+c.variation+'</option>').join('');
  if(selected)$('candidateSelect').value=selected;
  renderCandidate();
}
function renderCandidate(){const c=reviews?.candidates[Number($('candidateSelect').value)];if(!c)return;$('baseQuestion').textContent=c.base;$('paraQuestion').textContent=c.paraphrase;$('reviewNotes').value='';}
$('candidateSelect').onchange=renderCandidate;
$('reviewDataset').onchange=()=>guard(loadReviews);
document.addEventListener('keydown',event=>{if(document.getElementById('research').hidden)return;if(event.target.closest('input,textarea,select'))return;if(!reviews||!$('reviewerId').value.trim())return;if(event.key==='a'||event.key==='A'){event.preventDefault();guard(()=>saveReview('1'));}if(event.key==='r'||event.key==='R'){event.preventDefault();guard(()=>saveReview('0'));}});
$('nextReview').onclick=()=>{if(!reviews)return;$('candidateSelect').value=(Number($('candidateSelect').value)+1)%reviews.candidates.length;renderCandidate();};
function nextPending(from){const list=reviews?.candidates||[];for(let step=1;step<=list.length;step++){const i=(from+step)%list.length;if(!list[i].approved)return i;}return from;}
async function saveReview(decision){const index=Number($('candidateSelect').value);const c=reviews.candidates[index];await api('/api/review',{dataset:$('reviewDataset').value,question_id:c.question_id,variation:c.variation,reviewer_id:$('reviewerId').value,decision,notes:$('reviewNotes').value});await loadReviews();$('candidateSelect').value=String(nextPending(index));renderCandidate();toast('Saved. '+reviews.approved+' of '+reviews.total+' paraphrases now have two approvals.');}
$('approveReview').onclick=()=>guard(()=>saveReview('1'));$('rejectReview').onclick=()=>guard(()=>saveReview('0'));
$('collectReal').onclick=()=>guard(()=>start('collect',{generator:$('generatorModel').value,judge:$('judgeModel').value,embedding:$('embeddingModel').value,ollama_url:$('ollamaUrl').value}));
function researchRun(){const name=$('researchRun').value;if(!name)throw new Error('Collect a research experiment first, or use Start here for a demo.');return name;}
$('researchRun').onchange=formLinks;
for(const id of ['formDownload','packetDownload'])$(id).onclick=e=>{if(!$('researchRun').value){e.preventDefault();toast('Collect a research experiment first.');}};
$('evaluateReal').onclick=()=>guard(()=>start('evaluate',{run:researchRun()}));
$('analyzeReal').onclick=()=>guard(async()=>{const run=researchRun(),file=$('ratingsFile').files[0];if(!file)throw new Error('Choose the completed ratings CSV first.');if(file.size>10*1024*1024)throw new Error('Ratings CSV must be below 10 MB.');await start('analyze',{run,csv:await file.text()});});
let live = null;
async function loadLive() {
  live = await api('/api/live');
  const parts = [];
  parts.push(live.documents ? live.documents + ' documents' : 'corpus not fetched yet');
  parts.push(live.questions ? live.questions + ' questions' : 'question set not built yet');
  if (live.review_total) parts.push(live.approved + ' of ' + live.review_total + ' paraphrases approved');
  parts.push('API key: ' + live.key);
  $('liveStatus').textContent = parts.join('  ·  ');
}
$('liveCorpus').onclick = () => guard(async () => {await start('live-corpus',{refetch:$('liveRefetch').checked}); await loadLive();});
$('liveQuestions').onclick = () => guard(async () => {await start('live-questions'); await loadLive();});
$('liveRun').onclick = () => guard(async () => {
  const payload = {model:$('liveModel').value.trim(), limit:$('liveLimit').value, runs:$('liveRuns').value,
                   concurrency:$('liveConcurrency').value, api_key:$('liveKey').value,
                   bypass:$('liveBypass').checked};
  await start('live-run', payload);
  $('liveKey').value = '';
  await loadLive();
});
$('closeApp').onclick=()=>guard(async()=>{await api('/api/shutdown',{});clearInterval(window.pollTimer);document.querySelector('main').innerHTML='<div class="card" style="margin-top:60px"><h1>Workspace closed.</h1><p>Your experiments are saved. Close this tab and reopen the launcher whenever you need it.</p></div>';});
poll();window.pollTimer=setInterval(poll,1200);
