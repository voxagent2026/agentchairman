/* agent-token-fetch */
(()=>{const m=document.querySelector('meta[name="agent-token"]');const token=m?m.content:'';const nativeFetch=window.fetch.bind(window);window.fetch=(input,init={})=>{const url=typeof input==='string'?input:input.url;const u=new URL(url,location.href);if(u.origin===location.origin&&u.pathname.startsWith('/api/')){const h=new Headers(init.headers||(typeof input!=='string'?input.headers:undefined));h.set('X-Agent-Token',token);init={...init,headers:h};}return nativeFetch(input,init);};})();
const logo = '/static/assets/agent-chairman-logo.png';
const toast = document.getElementById('toast');
function notify(text){toast.textContent=text;toast.classList.add('show');clearTimeout(window.__tt);window.__tt=setTimeout(()=>toast.classList.remove('show'),3000);}
function esc(t){return String(t==null?'':t).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
function el(id){return document.getElementById(id);}
function fmtDate(v){if(!v)return '';const d=new Date(v);return isNaN(d)?String(v):d.toLocaleString('fr-FR',{dateStyle:'short',timeStyle:'short'});}

/* ---------- theme ---------- */
const savedTheme=localStorage.getItem('chairman-theme')||'light';
document.body.dataset.theme=savedTheme;
el('themeToggle').addEventListener('click',()=>{const n=document.body.dataset.theme==='dark'?'light':'dark';document.body.dataset.theme=n;localStorage.setItem('chairman-theme',n);});

/* ---------- views ---------- */
const LAZY={skills:()=>loadSkills(),learning:()=>loadLearned(),providers:()=>loadProviders(),scm:()=>loadScm(),system:()=>{loadSystem();loadMonitoring();},assistant:()=>loadCounters(),memory:()=>loadLearned(),teams:()=>loadTeams()};
let currentView='assistant';
function showView(name){
  currentView=name;
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+name));
  document.querySelectorAll('.rail-item[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===name));
  document.querySelectorAll('.tab[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===name));
  window.scrollTo({top:0,behavior:'smooth'});
  if(LAZY[name])LAZY[name]();
}
document.querySelectorAll('.rail-item[data-view],.tab[data-view]').forEach(b=>b.addEventListener('click',()=>showView(b.dataset.view)));
document.querySelectorAll('[data-goto]').forEach(b=>b.addEventListener('click',()=>showView(b.dataset.goto)));

/* ---------- chat ---------- */
const form=el('chatForm'), input=el('messageInput'), messages=el('messages');
let conversationId=localStorage.getItem('chairman-conversation-id')||((crypto.randomUUID?crypto.randomUUID():'local')); localStorage.setItem('chairman-conversation-id',conversationId);
function avatar(){return '<div class="message-avatar"><img src="'+logo+'" alt="Chairman"></div>';}
function addMessage(role,text){
  const node=document.createElement('div');node.className='message '+role;
  node.innerHTML = role==='user'
    ? '<div style="width:100%"><div class="message-meta" style="text-align:right">VOUS <span>maintenant</span></div><div class="bubble" style="text-align:right">'+esc(text)+'</div></div>'
    : avatar()+'<div><div class="message-meta">CHAIRMAN <span>maintenant</span></div><div class="bubble">'+esc(text)+'</div></div>';
  messages.appendChild(node);messages.scrollTop=messages.scrollHeight;
}
function renderActions(actions){
  if(!actions||!actions.length)return;
  const labels={list_installed_skills:'Consultation des skills installes',search_skills:'Recherche de skills',install_skill:'Demande d\'autorisation d\'installation',read_conversation_memory:'Lecture de la memoire',search_web:'Recherche web'};
  let installed=false;
  const rows=actions.map(a=>{const r=a.result||{};let detail='';
    if(a.tool==='install_skill'&&r.authorization_required){const q=r.authorization||{};detail=' - '+esc(q.source||'source inconnue')+' <button class=\"mini-button auth-skill\" data-auth-id=\"'+esc(q.id||'')+'\">Autoriser l\'installation</button>';}
    else if(a.tool==='install_skill'&&r.ok){installed=true;detail=' - '+esc(r.installed.name||r.installed.id)+' (desactive, ? activer dans Skills)';}
    else if(a.tool==='search_skills'&&r.ok){detail=' - '+(r.results||[]).length+' resultat(s)';}
    else if(a.tool==='search_web'&&r.ok){detail=' - '+(r.results||[]).length+' resultat(s)';}
    else if(!r.ok){detail=' \u2192 \u00e9chec : '+esc(r.error||'erreur');}
    return '<div>'+(r.ok?'\u2714':'\u2716')+' '+esc(labels[a.tool]||a.tool)+detail+'</div>';}).join('');
  const node=document.createElement('div');node.className='message assistant';
  node.innerHTML=avatar()+'<div><div class="message-meta">OUTILS <span>ex\u00e9cut\u00e9s par le mod\u00e8le</span></div><div class="bubble" style="font-size:.85em;color:var(--muted)">'+rows+'</div></div>';
  messages.appendChild(node);
  node.querySelectorAll('.auth-skill').forEach(button=>button.addEventListener('click',async()=>{
    button.disabled=true; button.textContent='Autorisation?';
    try{const r=await fetch('/api/skill-authorizations/'+encodeURIComponent(button.dataset.authId)+'/approve',{method:'POST'});const d=await r.json();button.textContent=r.ok?'Installation autorisee':'echec';notify(r.ok?'Telechargement et installation autorises.':(d.detail||'Installation refusee.'));if(r.ok){loadSkills();loadCounters();}}
    catch(e){button.disabled=false;button.textContent='Autoriser l\'installation';notify('Runtime indisponible.');}
  }));
  if(installed){notify('Skill install\u00e9 par le mod\u00e8le (d\u00e9sactiv\u00e9).');try{loadSkills();loadCounters();}catch(e){}}
}
async function send(text){
  if(!text||!text.trim())return;
  addMessage('user',text);input.value='';input.style.height='auto';
  const pending=document.createElement('div');pending.className='message assistant';
  pending.innerHTML=avatar()+'<div><div class="message-meta">CHAIRMAN <span>r\u00e9flexion\u2026</span></div><div class="bubble" style="color:var(--muted)">Analyse en cours\u2026</div></div>';
  messages.appendChild(pending);messages.scrollTop=messages.scrollHeight;
  try{
    const chosen=el('chatProvider').value||null;
    const body={message:text,conversation_id:conversationId,provider:chosen,model:el('chatModel')?.value||null};
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();pending.remove();
    if(!r.ok){addMessage('assistant',d.detail||'Le runtime a renvoy\u00e9 une erreur.');if(r.status===503)notify('Connecte un provider dans l\u2019onglet Providers.');return;}
    renderActions(d.actions);
    addMessage('assistant',d.message);
    el('chatModelTag').textContent=d.model||'local';
    const chip=el('chatMode');
    if(d.mode==='provider'){const lbl=chosen?(chatProviders.find(p=>p.id===chosen)||{}).label:'Auto';chip.innerHTML='<span></span> Provider : '+esc(lbl||'actif');}
    else chip.innerHTML='<span></span> Mode d\u00e9mo';
  }catch(e){pending.remove();addMessage('assistant','Le runtime ne r\u00e9pond pas. V\u00e9rifie que le serveur local est lanc\u00e9.');}
}
form.addEventListener('submit',e=>{e.preventDefault();send(input.value);});
input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit();}});
input.addEventListener('input',()=>{input.style.height='auto';input.style.height=Math.min(input.scrollHeight,150)+'px';});
document.querySelectorAll('[data-prompt]').forEach(b=>b.addEventListener('click',()=>send(b.dataset.prompt)));
el('newChat').addEventListener('click',()=>{conversationId=crypto.randomUUID?crypto.randomUUID():'local-'+Date.now();localStorage.setItem('chairman-conversation-id',conversationId);messages.innerHTML='<div class="welcome-card"><div class="spark"><img src="'+logo+'" alt=""></div><div><strong>Nouvelle conversation</strong><p>Le contexte est pr\u00eat. Comment puis-je t\u2019aider ?</p></div></div>';notify('Nouvelle conversation.');});
el('contextMenuBtn').addEventListener('click',()=>notify('Contexte actif : runtime local, base SQLite.'));
el('notifBtn').addEventListener('click',()=>notify('Aucune nouvelle notification.'));
el('profileBtn').addEventListener('click',()=>notify('Profil local Chairman \u2014 aucune donn\u00e9e distante.'));
const fileInput=el('fileInput');
el('attachBtn').addEventListener('click',()=>fileInput.click());
fileInput.addEventListener('change',()=>{const f=fileInput.files[0];if(f){el('attachInfo').textContent='Fichier pr\u00eat : '+f.name;notify('Fichier s\u00e9lectionn\u00e9 : '+f.name);}});

/* ---------- chat provider selector ---------- */
let chatProviders=[];
async function loadChatProviders(){
  const sel=el('chatProvider');if(!sel)return;
  try{
    const d=await fetch('/api/providers').then(r=>r.json());
    chatProviders=d.providers.filter(p=>p.connected);
    const saved=localStorage.getItem('chairman-provider')||'';
    if(!chatProviders.length){sel.innerHTML='<option value="">Aucun provider connect\u00e9</option>';sel.disabled=true;const learn=el('learnProvider');if(learn){learn.innerHTML='<option value="">Aucun provider connect\u00e9</option>';learn.disabled=true;}return;}
    sel.disabled=false;
    const options='<option value="">Auto (premier connect\u00e9)</option>'+chatProviders.map(p=>'<option value="'+esc(p.id)+'"'+(saved===p.id&&sel.id==='chatProvider'?' selected':'')+'>'+esc(p.label)+'</option>').join('');
    sel.innerHTML=options;
    if(sel.id==='chatProvider'&&saved&&!chatProviders.some(p=>p.id===saved))sel.value='';
    if(sel.id==='chatProvider') loadChatModels(sel.value);
    if(window.__syncSelects)window.__syncSelects();
    const learn=el('learnProvider');if(learn){learn.disabled=false;learn.innerHTML=options;}
  }catch(e){sel.innerHTML='<option value="">Aucun provider connect\u00e9</option>';sel.disabled=true;}
}
el('chatProvider').addEventListener('change',()=>{
  localStorage.setItem('chairman-provider',el('chatProvider').value);
  loadChatModels(el('chatProvider').value);
  const v=el('chatProvider').value;
  notify(v?('Chat branch\u00e9 sur : '+((chatProviders.find(p=>p.id===v)||{}).label||v)):'Chat en auto : premier provider connect\u00e9, sinon d\u00e9mo.');
});

/* ---------- counters ---------- */
async function loadCounters(){
  loadChatProviders();
  try{
    const [p,s]=await Promise.all([fetch('/api/providers').then(r=>r.json()),fetch('/api/skills').then(r=>r.json())]);
    const pc=p.providers.filter(x=>x.connected).length;
    el('statProviders').textContent=pc;
    el('statSkills').textContent=s.skills.length;
    el('providerBadge').textContent=pc+' connect\u00e9'+(pc>1?'s':'');
    const act=s.skills.filter(x=>x.enabled).length;
    el('capacityTag').textContent=act+' actif'+(act>1?'s':'');
    el('capacityTitle').textContent=act?act+' skill'+(act>1?'s':'')+' activ\u00e9'+(act>1?'s':''):'Aucun skill activ\u00e9';
    el('installedCount').textContent=s.skills.length;
    el('learnedCount').textContent=s.learned.length;
  }catch(e){/* runtime offline */}
}

/* ---------- skills ---------- */
function skillRow(s){
  return '<div class="list-row"><div class="lr-main"><strong>'+esc(s.name)+'</strong><small>'+esc(s.description||'')+' &middot; '+esc(s.id)+'</small></div>'
    +'<div class="lr-side"><button class="switch '+(s.enabled?'on':'')+'" data-skill="'+esc(s.id)+'" data-on="'+(s.enabled?1:0)+'" title="Activer / d\u00e9sactiver" aria-label="Activer '+esc(s.name)+'"></button></div></div>';
}
async function loadSkills(){
  const box=el('installedSkills');
  try{
    const d=await fetch('/api/skills').then(r=>r.json());
    box.innerHTML=d.skills.length?d.skills.map(skillRow).join(''):'<div class="muted">Aucun skill install\u00e9 pour le moment.</div>';
    box.querySelectorAll('.switch').forEach(sw=>sw.addEventListener('click',async()=>{
      const on=sw.dataset.on==='1';
      const r=await fetch('/api/skills/'+encodeURIComponent(sw.dataset.skill),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:!on})});
      notify(r.ok?(on?'Skill d\u00e9sactiv\u00e9.':'Skill activ\u00e9.'):'Modification impossible.');
      loadSkills();loadCounters();
    }));
    el('installedCount').textContent=d.skills.length;
  }catch(e){box.innerHTML='<div class="muted">Runtime indisponible.</div>';}
}
el('searchSkillsBtn').addEventListener('click',async()=>{
  const q=el('skillQuery').value.trim();
  if(!q)return;
  const box=el('skillResults');box.innerHTML='<div class="muted">Recherche GitHub\u2026</div>';
  try{
    const d=await fetch('/api/skills/search?q='+encodeURIComponent(q)).then(r=>r.json());
    if(d.results.length&&d.results[0].error){box.innerHTML='<div class="muted">'+esc(d.results[0].error)+'</div>';return;}
    box.innerHTML=d.results.length?d.results.map(x=>'<div class="list-row"><div class="lr-main"><strong>'+esc(x.repository||x.name||'Skill')+'</strong><small>'+esc(x.name||'SKILL.md')+'</small></div><div class="lr-side"><button class="mini-button" data-url="'+esc(x.url||'')+'">Pr\u00e9parer</button></div></div>').join(''):'<div class="muted">Aucun r\u00e9sultat.</div>';
    box.querySelectorAll('[data-url]').forEach(b=>b.addEventListener('click',()=>{el('skillUrl').value=b.dataset.url;el('skillKind').value='auto';if(window.__syncSelects)window.__syncSelects();notify('Source copi\u00e9e dans le formulaire d\u2019installation.');}));
  }catch(e){box.innerHTML='<div class="muted">Recherche indisponible.</div>';}
});
el('researchSkillsBtn').addEventListener('click',async()=>{
  const q=el('researchQuery').value.trim(), box=el('researchResults');
  if(q.length<3){el('researchStatus').textContent='Decris la competence recherchee (3 caracteres minimum).';return;}
  box.innerHTML='<div class="muted">Recherche web et GitHub, puis analyse par le modele connecte?</div>';
  el('researchStatus').textContent='Aucune installation ni activation automatique.';
  try{
    const d=await fetch('/api/skills/research?q='+encodeURIComponent(q)).then(r=>r.json());
    if(d.detail){box.innerHTML='<div class="muted">'+esc(d.detail)+'</div>';return;}
    const analysis=d.analysis?'<div class="research-analysis"><strong>Analyse de '+esc(d.model||"l'IA")+'</strong><p>'+esc(d.analysis).replace(/\n/g,'<br>')+'</p></div>':'';
    const rows=(d.results||[]).map(x=>'<div class="list-row"><div class="lr-main"><strong>'+esc(x.name||'Candidat')+'</strong><small>'+esc(x.source||'Source')+'</small></div><div class="lr-side"><a class="mini-button" href="'+esc(x.url||'#')+'" target="_blank" rel="noreferrer">Ouvrir</a><button class="mini-button" data-research-url="'+esc(x.url||'')+'">Preparer</button></div></div>').join('');
    box.innerHTML=analysis+(rows||'<div class="muted">Aucun candidat trouv?.</div>');
    box.querySelectorAll('[data-research-url]').forEach(b=>b.addEventListener('click',()=>{el('skillUrl').value=b.dataset.researchUrl;el('skillKind').value='auto';if(window.__syncSelects)window.__syncSelects();notify('Candidat prepare. Verifie la source avant installation.');}));
    if(d.errors&&d.errors.length)el('researchStatus').textContent='Recherche partielle : '+d.errors.join(' | ');
  }catch(e){box.innerHTML='<div class="muted">Recherche indisponible.</div>';el('researchStatus').textContent='Verifie que le runtime est demarre.';}
});
el('importSkillBtn').addEventListener('click',async()=>{
  const url=el('skillUrl').value.trim();const kind=el('skillKind').value;
  if(!url){el('skillStatus').textContent='Saisis une URL ou un nom de package.';return;}
  el('skillStatus').textContent='Installation et validation du SKILL.md\u2026';
  try{
    const r=await fetch('/api/skills/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url,kind})});
    const d=await r.json();
    el('skillStatus').textContent=r.ok?'Skill install\u00e9 et laiss\u00e9 d\u00e9sactiv\u00e9 par s\u00e9curit\u00e9.':(d.detail||'Installation impossible.');
    if(r.ok){el('skillUrl').value='';loadSkills();loadCounters();}
  }catch(e){el('skillStatus').textContent='Installation impossible.';}
});

/* ---------- learning ---------- */
const SOURCE_LABEL={website:'Site web',documentation:'Documentation',pdf:'PDF',image:'Image',video:'Vid\u00e9o',file:'Fichier',text:'Texte'};
async function loadLearned(){
  const list=el('learnedList'),mem=el('memorySources');
  try{
    const d=await fetch('/api/learning/skills').then(r=>r.json());
    el('learnedCount').textContent=d.skills.length;
    const render=row=>'<div class="list-row"><div class="lr-main"><strong>'+esc(row.name)+'</strong><small>'+esc(SOURCE_LABEL[row.source_type]||row.source_type)+' &middot; '+esc(row.slug)+' &middot; '+fmtDate(row.created_at)+'</small></div><div class="lr-side"><span class="badge warn">brouillon</span></div></div>';
    list.innerHTML=d.skills.length?d.skills.map(render).join(''):'<div class="muted">Aucun skill appris pour l\u2019instant.</div>';
    if(mem)mem.innerHTML=d.skills.length?d.skills.map(render).join(''):'<div class="muted">Aucune source enregistr\u00e9e pour l\u2019instant.</div>';
  }catch(e){list.innerHTML='<div class="muted">Runtime indisponible.</div>';}
}
el('learnSubmit').addEventListener('click',async()=>{
  const body={source_type:el('learnType').value,title:el('learnTitle').value.trim(),content:el('learnContent').value.trim(),source_uri:el('learnUri').value.trim()||null};
  if(body.title.length<2||body.content.length<10){el('learnStatus').textContent='Titre (2+) et contenu (10+ caract\u00e8res) obligatoires.';return;}
  el('learnStatus').textContent='Extraction et cr\u00e9ation du brouillon\u2026';
  try{
    const r=await fetch('/api/learning/skill',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    if(r.ok){el('learnStatus').textContent='Skill brouillon \u00ab '+d.skill.name+' \u00bb cr\u00e9\u00e9 et d\u00e9sactiv\u00e9.';el('learnTitle').value='';el('learnUri').value='';el('learnContent').value='';loadLearned();loadCounters();notify('Skill brouillon cr\u00e9\u00e9. Il doit \u00eatre test\u00e9 avant activation.');}
    else el('learnStatus').textContent=d.detail||'Apprentissage impossible.';
  }catch(e){el('learnStatus').textContent='Apprentissage impossible.';}
});

/* ---------- monitoring ---------- */
function monitorRender(summary,logs){const m=summary||{};if(el('monitorTotal'))el('monitorTotal').textContent=m.total||0;if(el('monitorErrors'))el('monitorErrors').textContent=m.errors||0;if(el('monitorWarnings'))el('monitorWarnings').textContent=m.warnings||0;const state=el('monitorState');if(state){state.textContent=(m.errors||0)?'erreurs detectees':'operationnel';state.className='badge '+((m.errors||0)?'warn':'ok');}const box=el('monitorLogs');if(!box)return;box.innerHTML=(logs||[]).map(x=>'<div class="monitor-row '+esc((x.level||'').toLowerCase())+'"><div><strong>'+esc(x.level)+' - '+esc(x.event)+'</strong><small>'+esc(x.created_at||'')+(x.session_id?' - session '+esc(x.session_id):'')+'</small></div><p>'+esc(x.message||'')+'</p>'+(x.details?'<details><summary>details</summary><pre>'+esc(x.details)+'</pre></details>':'')+'</div>').join('')||'<div class="muted">Aucun evenement.</div>';}
async function loadMonitoring(){try{const level=el('monitorLevel')?.value||'';const [a,b]=await Promise.all([fetch('/api/monitoring/summary').then(r=>r.json()),fetch('/api/monitoring/logs?limit=80'+(level?'&level='+level:'')).then(r=>r.json())]);monitorRender(a.monitoring,b.logs);}catch(e){if(el('monitorState')){el('monitorState').textContent='hors ligne';el('monitorState').className='badge warn';}}}
if(el('refreshMonitoring'))el('refreshMonitoring').onclick=loadMonitoring;if(el('monitorLevel'))el('monitorLevel').onchange=loadMonitoring;

/* ---------- equipe IA : chat, plan et repartition ---------- */
let activeTeam=null, teamTimer=null;
const TEAM_COLORS=['#4f7cff','#12b886','#e8590c','#9c36b5','#0c8599','#c2255c'];
function teamColor(name){const ms=(activeTeam&&activeTeam.models)||[];const i=ms.findIndex(m=>m.name===name);return TEAM_COLORS[(i<0?0:i)%TEAM_COLORS.length];}
function teamRender(d){
  activeTeam=d; const state=el('teamState'); if(!state)return;
  state.textContent=d.status+' - '+d.phase+(d.failover_count?' - fallback '+d.failover_count:''); state.className='badge '+(d.status==='error'?'warn':d.status==='awaiting_user'?'ok':'');
  const diag=el('teamDiagnostic'); if(diag)diag.innerHTML=d.error?'<div class="error-panel"><strong>Erreur detaillee</strong><span>'+esc(d.error)+'</span><small>Consulte le Monitoring pour le traceback technique.</small></div>':(d.status==='error'?'<div class="error-panel"><strong>La session a echoue</strong><span>Cause non fournie par le provider.</span></div>':'');
  const done=['stopped','error'].includes(d.status);
  ['teamPause','teamResume','teamStop','teamSendInstruction'].forEach(id=>{const node=el(id);if(node)node.disabled=!d.id||done;});
  const roster=el('teamRoster');
  if(roster)roster.innerHTML=(d.models||[]).map(m=>'<span class="roster-item"><i style="background:'+teamColor(m.name)+'"></i>'+esc(m.name)+' <small>'+esc(m.provider_label||m.provider||'')+(m.model?' / '+esc(m.model):'')+'</small></span>').join('');
  const visualNodes=el('teamVisualNodes');
  if(visualNodes){
    visualNodes.innerHTML=(d.models||[]).map((m,i)=>'<div class="visual-node node-'+i+'" style="--node-color:'+teamColor(m.name)+'"><i></i><strong>'+esc(m.name)+'</strong><small>'+esc(m.model||m.provider||'')+'</small></div>').join('');
    const visual=el('teamVisual'); if(visual)visual.className='team-visual live '+(d.status==='error'?'has-error':'');
    const badge=el('teamVisualBadge'); if(badge){badge.textContent=d.status==='running'?'en action':d.status==='error'?'erreur':d.status==='completed'?'termine':d.status;badge.className='badge '+(d.status==='error'?'warn':d.status==='running'?'ok':'');}
    if(el('teamVisualPhase'))el('teamVisualPhase').textContent=(d.phase||'Pret').replace('termine avec erreur','Erreur');
    if(el('teamVisualMeta'))el('teamVisualMeta').textContent=(d.models||[]).length+' modeles connectes';
    if(el('teamVisualMessages'))el('teamVisualMessages').textContent=(d.transcript||[]).length;
    if(el('teamVisualTasks'))el('teamVisualTasks').textContent=(d.tasks||[]).length;
    if(el('teamVisualFallbacks'))el('teamVisualFallbacks').textContent=d.failover_count||0;
    if(el('teamVisualCaption'))el('teamVisualCaption').textContent=d.status==='error'?'Un modele a rencontre un probleme. Consulte le diagnostic et le Monitoring.':d.status==='running'?'Les modeles confrontent leurs analyses et alimentent le plan commun.':'La visualisation suivra chaque echange, decision et repartition de tache.';
  }
  const chat=el('teamTranscript');
  if(chat){
    const actionKinds=['failover','repartition','plan','error','system'];
    const actionLabels={failover:'BASCULEMENT',repartition:'ACTION DE REPARTITION',plan:'PLAN COMMUN',error:'ERREUR',system:'ACTION SYSTEME'};
    chat.innerHTML=(d.transcript||[]).map(x=>{
      const kind=x.kind||'message'; const action=actionKinds.includes(kind);
      const rawName=x.model||x.agent||'Modele'; const label=esc(rawName);
      const stamp=x.at?new Date(x.at*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}):'';
      if(kind==='instruction')return '<div class="tm-msg right"><div class="tm-body"><div class="tm-head"><strong>Vous</strong><small>'+stamp+'</small></div><div class="tm-bubble user">'+esc(x.content)+'</div></div></div>';
      if(action)return '<div class="tm-action '+esc(kind)+'"><span class="tm-action-mark">'+(kind==='error'?'!':kind==='failover'?'↻':'◆')+'</span><div><strong>'+esc(actionLabels[kind]||'ACTION')+'</strong><small>'+label+(x.provider?' · '+esc(x.provider):'')+' '+stamp+'</small><p>'+esc(x.content)+'</p></div></div>';
      return '<div class="tm-msg"><div class="tm-avatar" style="background:'+teamColor(rawName)+'">'+esc(rawName.trim().slice(0,1).toUpperCase())+'</div><div class="tm-body"><div class="tm-head"><strong>'+label+'</strong><small>'+esc(x.provider||'')+(x.model_id?' / '+esc(x.model_id):'')+' '+stamp+'</small></div><div class="tm-bubble '+esc(kind)+'">'+esc(x.content)+'</div></div></div>';
    }).join('')||'<div class="muted">En attente des modeles...</div>';
    chat.scrollTop=chat.scrollHeight;
  }
  const artifactBtn=el('teamArtifactBtn'); if(artifactBtn)artifactBtn.disabled=!d.id||!['completed','stopped','error'].includes(d.status);
  const plan=el('teamPlan');
  if(plan)plan.innerHTML=d.plan?'<pre class="plan-text">'+esc(d.plan)+'</pre>':'<div class="muted">Aucun plan pour le moment.</div>';
  const tasks=el('teamTasks');
  if(tasks)tasks.innerHTML=(d.tasks&&d.tasks.length)?d.tasks.map(t=>'<div class="task-item"><div class="task-owner"><i style="background:'+teamColor(t.responsable)+'"></i>'+esc(t.responsable||'a definir')+'</div><div class="task-main"><strong>'+esc(t.titre||'')+'</strong>'+(t.description?'<p>'+esc(t.description)+'</p>':'')+'<div class="task-meta">'+(t.dependances?'<span>Depend de : '+esc(t.dependances)+'</span>':'')+(t.validation?'<span>Validation : '+esc(t.validation)+'</span>':'')+'</div></div></div>').join(''):'<div class="muted">Aucune tache pour le moment.</div>';
}
async function loadFailover(){try{const d=await fetch('/api/settings/failover').then(r=>r.json());if(el('teamFailover'))el('teamFailover').checked=!!d.enabled;}catch(e){}}
if(el('teamFailover'))el('teamFailover').onchange=async()=>{try{await fetch('/api/settings/failover',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:el('teamFailover').checked})});notify(el('teamFailover').checked?'Basculement automatique active.':'Basculement automatique desactive.');}catch(e){el('teamFailover').checked=!el('teamFailover').checked;}};
function teamHistoryRender(sessions){const box=el('teamHistory');if(!box)return;const rows=sessions||[];if(el('teamHistoryCount'))el('teamHistoryCount').textContent=rows.length+' travaux';box.innerHTML=rows.map(x=>'<button class="history-item" data-team-history="'+esc(x.id)+'"><span class="history-main"><strong>'+esc((x.brief||'Travail sans titre').slice(0,90))+'</strong><small>'+esc(fmtDate(x.created_at))+' - '+esc(x.status)+' - '+esc(x.phase)+'</small></span><span class="history-meta">'+(x.models||[]).length+' modeles<br>'+((x.transcript||[]).length)+' echanges</span></button>').join('')||'<div class="muted">Aucun ancien travail.</div>';box.querySelectorAll('[data-team-history]').forEach(node=>node.onclick=async()=>{try{const d=await fetch('/api/agent-teams/'+encodeURIComponent(node.dataset.teamHistory)).then(r=>r.json());if(d.session){teamRender(d.session);document.querySelector('[data-view="teams"]')?.click();}}catch(e){}});}async function loadTeams(){loadFailover();try{const d=await fetch('/api/agent-teams').then(r=>r.json());teamHistoryRender(d.sessions||[]);const last=(d.sessions||[])[0];if(last){teamRender(last);activeTeam=last;}}catch(e){}}
async function refreshTeam(){if(!activeTeam)return;try{const d=await fetch('/api/agent-teams/'+activeTeam.id).then(r=>r.json());if(d.session)teamRender(d.session);if(!['running','paused','queued','stopping'].includes(d.session&&d.session.status))clearInterval(teamTimer);}catch(e){}}
async function teamControl(action){if(!activeTeam)return;const instruction=el('teamInstruction').value.trim();const r=await fetch('/api/agent-teams/'+activeTeam.id+'/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,instruction})});const d=await r.json();if(r.ok){if(action==='instruct')el('teamInstruction').value='';teamRender(d.session);}else notify(d.detail||'Action impossible.');}
if(el('teamStart'))el('teamStart').onclick=async()=>{const brief=el('teamBrief').value.trim();if(brief.length<10){el('teamStatus').textContent='Decris un besoin plus precis.';return;}el('teamStatus').textContent='Lancement de l equipe...';try{const r=await fetch('/api/agent-teams',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({brief})});const d=await r.json();if(!r.ok){el('teamStatus').textContent=d.detail||'Lancement impossible.';return;}teamRender(d.session);el('teamStatus').textContent='Session lancee. Les modeles travaillent.';clearInterval(teamTimer);teamTimer=setInterval(refreshTeam,1000);}catch(e){el('teamStatus').textContent='Runtime indisponible.';}};
if(el('teamPause'))el('teamPause').onclick=()=>teamControl('pause');if(el('teamResume'))el('teamResume').onclick=()=>teamControl('resume');if(el('teamStop'))el('teamStop').onclick=()=>teamControl('stop');if(el('teamSendInstruction'))el('teamSendInstruction').onclick=()=>teamControl('instruct');
if(el('teamArtifactBtn'))el('teamArtifactBtn').onclick=async()=>{const title=el('teamArtifactTitle').value.trim(),kind=el('teamArtifactKind').value;if(title.length<2){el('teamArtifactStatus').textContent='Donne un nom a produire.';return;}el('teamArtifactStatus').textContent='L equipe transforme son travail en brouillon...';try{const r=await fetch('/api/agent-teams/'+encodeURIComponent(activeTeam.id)+'/artifacts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,title})});const d=await r.json();el('teamArtifactStatus').textContent=r.ok?d.message:(d.detail||'Production impossible.');if(r.ok){const a=d.artifact;el('teamArtifacts').insertAdjacentHTML('afterbegin','<div class="artifact-row"><strong>'+esc(a.name||title)+'</strong><span>'+esc(kind)+' - brouillon desactive</span></div>');el('teamArtifactTitle').value='';}}catch(e){el('teamArtifactStatus').textContent='Runtime indisponible.';}};

/* ---------- models ---------- */
let allModels=[];
async function loadChatModels(provider){
  const sel=el('chatModel'); if(!sel)return;
  if(!provider){sel.innerHTML='<option value="">Modele auto</option>';sel.disabled=true;if(window.__syncSelects)window.__syncSelects();return;}
  try{const d=await fetch('/api/models?provider='+encodeURIComponent(provider)).then(r=>r.json());const items=d.models.filter(x=>x.enabled);sel.disabled=!items.length;sel.innerHTML='<option value="">Modele auto</option>'+items.map(x=>'<option value="'+esc(x.model_id)+'">'+esc(x.label)+' - '+esc(x.model_id)+'</option>').join('');if(window.__syncSelects)window.__syncSelects();}catch(e){sel.disabled=true;}
}
function modelRow(m){return '<div class="list-row model-row"><div class="lr-main"><strong>'+esc(m.label)+'</strong><small>'+esc(m.provider_label)+' - '+esc(m.model_id)+' - '+(m.enabled?'actif':'desactive')+'</small></div><div class="lr-side"><button class="switch '+(m.enabled?'on':'')+'" data-model-toggle="'+esc(m.ref)+'" title="'+(m.enabled?'Desactiver':'Activer')+'" aria-label="'+(m.enabled?'Desactiver':'Activer')+' '+esc(m.label)+'"></button><button class="mini-button" data-model-edit="'+esc(m.ref)+'">Modifier</button>'+(m.builtin?'':'<button class="mini-button danger" data-model-delete="'+esc(m.ref)+'">Supprimer</button>')+'</div></div>';}
async function loadModels(){try{const d=await fetch('/api/models').then(r=>r.json());allModels=d.models;el('modelCount').textContent=allModels.length;if(el('modelReadiness'))el('modelReadiness').textContent=d.team_ready?'Equipe prete : '+d.active_count+' modeles actifs.':'Attention : '+d.active_count+' modele(s) actif(s). Il en faut au moins 2 pour lancer une equipe.';el('modelList').innerHTML=allModels.length?allModels.map(modelRow).join(''):'<div class="muted">Aucun modele enregistre.</div>';const ps=await fetch('/api/providers').then(r=>r.json());el('modelProvider').innerHTML=ps.providers.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.label)+'</option>').join('');el('modelList').querySelectorAll('[data-model-toggle]').forEach(b=>b.addEventListener('click',()=>saveModel(b.dataset.modelToggle,{enabled:!allModels.find(x=>x.ref===b.dataset.modelToggle).enabled})));el('modelList').querySelectorAll('[data-model-edit]').forEach(b=>b.addEventListener('click',()=>{const m=allModels.find(x=>x.ref===b.dataset.modelEdit);const label=prompt('Nom affiche du modele',m.label);if(label!==null)saveModel(m.ref,{label});}));el('modelList').querySelectorAll('[data-model-delete]').forEach(b=>b.addEventListener('click',()=>{if(confirm('Supprimer ce modele ?'))deleteModel(b.dataset.modelDelete);}));}catch(e){el('modelList').innerHTML='<div class="muted">Runtime indisponible.</div>';}}
async function saveModel(ref,body){const r=await fetch('/api/models/'+encodeURIComponent(ref),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});el('modelStatus').textContent=r.ok?'Modele mis a jour.':((await r.json()).detail||'Modification impossible.');loadModels();loadChatProviders();}
async function deleteModel(ref){const r=await fetch('/api/models/'+encodeURIComponent(ref),{method:'DELETE'});el('modelStatus').textContent=r.ok?'Modele supprime.':((await r.json()).detail||'Suppression impossible.');loadModels();}
el('addModelBtn').addEventListener('click',async()=>{const body={provider_id:el('modelProvider').value,model_id:el('modelId').value.trim(),label:el('modelLabel').value.trim(),enabled:true};if(!body.model_id){el('modelStatus').textContent='Identifiant du modele obligatoire.';return;}const r=await fetch('/api/models',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});el('modelStatus').textContent=r.ok?'Modele ajoute.':((await r.json()).detail||'Ajout impossible.');if(r.ok){el('modelId').value='';el('modelLabel').value='';loadModels();loadChatProviders();}});

/* ---------- providers ---------- */
function providerCard(p){
  return '<button class="provider-card '+(p.connected?'is-connected':'')+'" data-provider="'+esc(p.id)+'"><div class="pc-head"><strong>'+esc(p.label)+'</strong><span class="badge '+(p.connected?'ok':'')+'">'+(p.connected?'connect\u00e9':'disponible')+'</span></div><small>'+esc(p.base_url||p.kind||'')+'</small></button>';
}
async function loadProviders(){
  try{
    const d=await fetch('/api/providers').then(r=>r.json());
    el('providerGrid').innerHTML=d.providers.map(providerCard).join('');
    el('providerSelect').innerHTML=d.providers.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.label)+'</option>').join('');
    const connected=d.providers.filter(x=>x.connected);
    const pc=connected.length;
    el('providerBadge').textContent=pc+' connect\u00e9'+(pc>1?'s':'');
    el('connectedCount').textContent=pc;
    el('connectedList').innerHTML=connected.length?connected.map(p=>'<div class="list-row"><div class="lr-main"><strong>'+esc(p.label)+'</strong><small>'+esc(p.model||p.base_url||p.kind||'')+'</small></div><div class="lr-side"><span class="badge ok">actif</span><button class="mini-button" data-disconnect="'+esc(p.id)+'">D\u00e9connecter</button></div></div>').join(''):'<div class="muted">Aucun provider connect\u00e9. Ajoute une cl\u00e9 pour activer le mode r\u00e9el.</div>';
    el('connectedList').querySelectorAll('[data-disconnect]').forEach(b=>b.addEventListener('click',async()=>{
      const r=await fetch('/api/providers/'+encodeURIComponent(b.dataset.disconnect),{method:'DELETE'});
      notify(r.ok?'Provider d\u00e9connect\u00e9.':'D\u00e9connexion impossible.');
      loadProviders();loadChatProviders();loadCounters();
    }));
    el('providerGrid').querySelectorAll('[data-provider]').forEach(b=>b.addEventListener('click',()=>{
      el('providerSelect').value=b.dataset.provider;if(window.__syncSelects)window.__syncSelects();el('providerModel').focus();
      notify('Provider s\u00e9lectionn\u00e9 : '+b.querySelector('strong').textContent);
    }));
  }catch(e){el('providerGrid').innerHTML='<div class="muted">Runtime indisponible.</div>';}
}
el('connectProviderBtn').addEventListener('click',async()=>{
  const body={provider_id:el('providerSelect').value,model:el('providerModel').value.trim(),api_key:el('providerKey').value.trim(),base_url:el('providerBase').value.trim()||null};
  el('providerStatus').textContent='Connexion\u2026';
  try{
    const r=await fetch('/api/providers/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    el('providerStatus').textContent=r.ok?('Provider connect\u00e9 : '+d.provider.label+' ('+d.provider.model+').'):(d.detail||'Connexion impossible.');
    if(r.ok){el('providerKey').value='';loadProviders();loadCounters();loadChatProviders();notify('Provider connect\u00e9 : s\u00e9lectionne-le dans le chat.');}
  }catch(e){el('providerStatus').textContent='Connexion impossible.';}
});

/* ---------- custom dropdown component ---------- */
const DD_CHECK='<svg class="dd-check" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';
const DD_CARET='<svg class="dd-caret" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
const dropdowns=[];
function closeAllDropdowns(except){dropdowns.forEach(d=>{if(d.wrap!==except)d.close();});}
function enhanceSelect(sel){
  if(!sel||sel.dataset.enhanced)return null;
  sel.dataset.enhanced='1';
  const wrap=document.createElement('div');
  wrap.className='dd'+(sel.classList.contains('mini-select')?' dd-mini':'');
  const btn=document.createElement('button');btn.type='button';btn.className='dd-trigger';btn.setAttribute('aria-haspopup','listbox');btn.setAttribute('aria-expanded','false');
  const val=document.createElement('span');val.className='dd-value';
  btn.appendChild(val);btn.insertAdjacentHTML('beforeend',DD_CARET);
  const panel=document.createElement('div');panel.className='dd-panel';panel.setAttribute('role','listbox');
  sel.parentNode.insertBefore(wrap,sel);
  wrap.appendChild(btn);wrap.appendChild(panel);wrap.appendChild(sel);
  sel.classList.add('dd-native');
  function render(){
    const opts=[...sel.options];
    const current=opts[sel.selectedIndex]||opts[0];
    val.textContent=current?current.textContent:'\u2014';
    btn.disabled=sel.disabled||!opts.length;
    panel.innerHTML=opts.map((o,i)=>'<button type="button" class="dd-option'+(i===sel.selectedIndex?' is-selected':'')+'" role="option" data-idx="'+i+'" aria-selected="'+(i===sel.selectedIndex)+'">'+esc(o.textContent)+DD_CHECK+'</button>').join('');
    panel.querySelectorAll('.dd-option').forEach(b=>b.addEventListener('click',()=>{
      sel.selectedIndex=Number(b.dataset.idx);
      close();
      render();
      sel.dispatchEvent(new Event('change',{bubbles:true}));
    }));
  }
  const close=()=>{wrap.classList.remove('open');btn.setAttribute('aria-expanded','false');};
  const open=()=>{closeAllDropdowns(wrap);wrap.classList.add('open');btn.setAttribute('aria-expanded','true');};
  btn.addEventListener('click',()=>wrap.classList.contains('open')?close():open());
  btn.addEventListener('keydown',e=>{if(e.key==='Escape'){close();btn.blur();}});
  panel.addEventListener('keydown',e=>{if(e.key==='Escape'){close();btn.focus();}});
  new MutationObserver(render).observe(sel,{childList:true,subtree:true});
  const api={render,close,wrap,sel};dropdowns.push(api);render();return api;
}
document.addEventListener('click',e=>{if(!e.target.closest('.dd'))closeAllDropdowns(null);});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeAllDropdowns(null);});
window.__syncSelects=()=>dropdowns.forEach(d=>d.render());
function enhanceAllSelects(){document.querySelectorAll('select:not([data-enhanced])').forEach(enhanceSelect);}

/* ---------- scm ---------- */
async function loadScm(){
  try{
    const d=await fetch('/api/scm').then(r=>r.json());
    d.connections.forEach(c=>{
      const target=c.provider==='github'?el('ghState'):el('glState');
      if(target){target.textContent=c.connected?'connect\u00e9':'non configur\u00e9';target.className='badge'+(c.connected?' ok':'');}
    });
  }catch(e){/* offline */}
}
async function connectScm(provider,tokenField,label){
  const t=el(tokenField).value.trim();
  if(!t){el('scmStatus').textContent='Saisis un token '+label+'.';return;}
  el('scmStatus').textContent='Connexion '+label+'\u2026';
  try{
    const r=await fetch('/api/scm/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider,token:t})});
    const d=await r.json();
    el('scmStatus').textContent=r.ok?(label+' connect\u00e9.'):(d.detail||'Connexion impossible.');
    if(r.ok){el(tokenField).value='';loadScm();}
  }catch(e){el('scmStatus').textContent='Connexion impossible.';}
}
el('connectGithub').addEventListener('click',()=>connectScm('github','githubToken','GitHub'));
el('connectGitlab').addEventListener('click',()=>connectScm('gitlab','gitlabToken','GitLab'));

/* ---------- system ---------- */
async function loadSystem(){
  try{
    const [h,r]=await Promise.all([fetch('/health').then(x=>x.json()),fetch('/ready').then(x=>x.json())]);
    el('healthBadge').textContent=h.status==='ok'?'op\u00e9rationnel':'inconnu';el('healthBadge').className='badge'+(h.status==='ok'?' ok':' warn');
    el('sysVersion').textContent=h.version||'\u2014';
    el('sysDb').textContent=h.database||'\u2014';
    el('sysReady').textContent=r.status==='ready'?'oui':'non';
    el('sysProvider').textContent=r.provider||'aucun';
    el('modeBadge').textContent=r.mode==='provider'?'provider':'d\u00e9mo';el('modeBadge').className='badge'+(r.mode==='provider'?' ok':'');
  }catch(e){el('healthBadge').textContent='hors ligne';el('healthBadge').className='badge warn';}
}
el('refreshSystem').addEventListener('click',()=>{loadSystem();notify('\u00c9tat du runtime actualis\u00e9.');});

/* ---------- motion ---------- */
function initScene(){
  const canvas=el('sceneCanvas');
  if(!canvas||!window.THREE||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(35,innerWidth/innerHeight,.1,100);camera.position.z=8;
  const renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setSize(innerWidth,innerHeight);
  const mesh=new THREE.Mesh(new THREE.IcosahedronGeometry(2.9,2),new THREE.MeshBasicMaterial({color:0x22d3ee,wireframe:true,transparent:true,opacity:.1}));
  mesh.position.set(3.1,-1.4,-1);scene.add(mesh);
  addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);},{passive:true});
  (function tick(){mesh.rotation.x+=.0008;mesh.rotation.y+=.0013;renderer.render(scene,camera);requestAnimationFrame(tick);})();
}
function initMotion(){
  if(window.gsap){
    gsap.from('.brand,.top-actions',{opacity:0,y:-8,duration:.5,stagger:.05,ease:'power2.out'});
    gsap.from('.tabs .tab',{opacity:0,y:-6,duration:.45,stagger:.03,ease:'power2.out'});
  }
  initScene();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',initMotion);else initMotion();
enhanceAllSelects();loadCounters();loadProviders();loadModels();loadScm();

/* ---------- AI-generated skills ---------- */
el('learnAiBtn').addEventListener('click',async()=>{
  const body={source_type:el('learnType').value,title:el('learnTitle').value.trim(),source_uri:el('learnUri').value.trim()||null,content:el('learnContent').value.trim(),provider:el('learnProvider').value||null};
  if(body.title.length<2){el('learnStatus').textContent='Ajoute un titre de skill.';return;}
  if(body.content.length<20&&!body.source_uri){el('learnStatus').textContent='Colle du contenu (20+ caract\u00e8res) ou fournis une URL.';return;}
  el('learnStatus').textContent='G\u00e9n\u00e9ration IA en cours : le mod\u00e8le r\u00e9dige le skill\u2026';
  try{
    const r=await fetch('/api/learning/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    if(r.ok){el('learnStatus').textContent=d.message;el('learnTitle').value='';el('learnUri').value='';el('learnContent').value='';loadLearned();loadCounters();notify('Skill brouillon g\u00e9n\u00e9r\u00e9 par '+(d.skill.generated_by||'le mod\u00e8le')+'.');}
    else el('learnStatus').textContent=d.detail||'G\u00e9n\u00e9ration impossible.';
  }catch(e){el('learnStatus').textContent='G\u00e9n\u00e9ration impossible.';}
});

/* ---------- define custom provider ---------- */
el('defineProviderBtn').addEventListener('click',async()=>{
  const body={provider_id:el('defineId').value.trim(),label:el('defineLabel').value.trim(),base_url:el('defineBase').value.trim(),model:el('defineModel').value.trim(),kind:'openai',api_key:el('defineKey').value.trim()};
  if(body.provider_id.length<2||body.base_url.length<4){el('defineStatus').textContent='Identifiant (2+) et URL de base obligatoires.';return;}
  el('defineStatus').textContent='Enregistrement du provider\u2026';
  try{
    const r=await fetch('/api/providers/define',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    if(r.ok){el('defineStatus').textContent='Provider ajout\u00e9 : '+d.provider.label+' ('+d.provider.base_url+')'+(d.provider.connected?' et connect\u00e9.':'. S\u00e9lectionne-le pour le connecter.');el('defineId').value='';el('defineLabel').value='';el('defineBase').value='';el('defineModel').value='';el('defineKey').value='';loadProviders();loadChatProviders();notify('Provider '+d.provider.label+' ajout\u00e9.');}
    else el('defineStatus').textContent=d.detail||'Ajout impossible.';
  }catch(e){el('defineStatus').textContent='Ajout impossible.';}
});

/* ---------- MCP ---------- */
async function loadMcp(){
  const list=el('mcpList'); if(!list)return;
  try{
    const d=await fetch('/api/mcp').then(r=>r.json());
    el('mcpCount').textContent=d.servers.length;
    list.innerHTML=d.servers.length?d.servers.map(x=>'<div class="model-row"><div><strong>'+esc(x.name)+'</strong><small>'+esc(x.transport)+' - '+(x.connected?'connecte':'deconnecte')+' - '+(x.tools||[]).length+' outil(s)</small></div><div class="row-actions"><button class="mini-action" data-mcp-connect="'+esc(x.id)+'">'+(x.connected?'Deconnecter':'Connecter')+'</button><button class="mini-action" data-mcp-enable="'+esc(x.id)+'" data-enabled="'+(!x.enabled)+'">'+(x.enabled?'Desactiver':'Activer')+'</button><button class="mini-action danger" data-mcp-delete="'+esc(x.id)+'">Supprimer</button></div></div>').join(''):'<div class="empty-state"><strong>Aucun serveur MCP</strong><p>Enregistre un serveur local pour decouvrir ses outils.</p></div>';
    list.querySelectorAll('[data-mcp-connect]').forEach(b=>b.onclick=async()=>{const id=b.dataset.mcpConnect;const connected=b.textContent.trim()==='Deconnecter';const r=await fetch('/api/mcp/'+id+'/'+(connected?'disconnect':'connect'),{method:'POST'});const z=await r.json();el('mcpStatus').textContent=r.ok?(connected?'Serveur deconnecte.':'Serveur connecte : outils decouverts.'):(z.detail||'Connexion MCP impossible.');loadMcp();});
    list.querySelectorAll('[data-mcp-enable]').forEach(b=>b.onclick=async()=>{const r=await fetch('/api/mcp/'+b.dataset.mcpEnable,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:b.dataset.enabled==='true'})});if(!r.ok){const z=await r.json();el('mcpStatus').textContent=z.detail||'Activation impossible.';}loadMcp();});
    list.querySelectorAll('[data-mcp-delete]').forEach(b=>b.onclick=async()=>{await fetch('/api/mcp/'+b.dataset.mcpDelete,{method:'DELETE'});loadMcp();});
  }catch(e){el('mcpStatus').textContent='Le registre MCP est indisponible.';}
}
if(el('addMcpBtn'))el('addMcpBtn').onclick=async()=>{const name=el('mcpName').value.trim(),command=el('mcpCommand').value.trim(),args=el('mcpArgs').value.trim().split(/\s+/).filter(Boolean);const r=await fetch('/api/mcp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,transport:'stdio',command,args})});const d=await r.json();el('mcpStatus').textContent=r.ok?'Serveur MCP enregistr?.':(d.detail||'Enregistrement impossible.');if(r.ok){el('mcpName').value='';el('mcpCommand').value='';el('mcpArgs').value='';loadMcp();}};
LAZY.mcp=loadMcp;
