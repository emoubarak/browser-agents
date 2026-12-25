/* The page's shared module (page.html): the API, the labels, and the views (profile card, task list with its filters
   and timeline, health, paused sites, notifications, theme); the page only lays them out. */
export const $=s=>document.querySelector(s);
/* addresses: English names (#tasks, #tasks/12, #profiles, #settings); the old French ones (#taches, #profils, #reglages) are
   kept in bookmarks, installed-app shortcuts and old notifications: normHash(location.hash) gives the English form of either */
export const normHash=h=>String(h||"").replace(/^#taches(?=$|\/)/,"#tasks").replace(/^#profils$/,"#profiles").replace(/^#reglages$/,"#settings");
/* une tâche sans profil (service.EPHEMERAL) : affichée « Éphémère » */
export const pname=n=>n==="ephemere"?"Ephemeral":n;
export const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
/* ago(t): the BARE value ("5 min", "2 h", "3 d", "just now", "never"); callers write `${ago(t)} ago` for the first three.
   agoText(t): the whole phrase ("5 min ago", "just now", "never"), for a caller that has no wording of its own */
export const ago=t=>{if(!t)return"never";const s=Math.max(0,Date.now()/1000-t);return s<60?"just now":s<3600?Math.floor(s/60)+" min":s<86400?Math.floor(s/3600)+" h":Math.floor(s/86400)+" d"};
export const agoText=t=>{const a=ago(t);return a==="never"||a==="just now"?a:a+" ago"};
/* "1 task" / "3 tasks" (the number comes with the word); an irregular plural as 3rd argument: plural(2,"copy","copies") */
export const plural=(n,one,many)=>`${n} ${n===1?one:many||one+"s"}`;
export const left=s=>{const m=Math.max(1,Math.ceil(s/60));return m<60?m+" min":Math.floor(m/60)+" h "+String(m%60).padStart(2,"0")};
export const secs=ms=>ms?` · ${(ms/1000).toLocaleString("en-GB",{maximumFractionDigits:1})} s`:"";
/* une durée en secondes, lisible : « 48 s », « 12 min », « 2 h 05 », « 3 d 4 h » */
export const dur=s=>{s=Math.max(0,Math.round(s||0));return s<60?`${s} s`:s<3600?`${Math.floor(s/60)} min`:s<86400?`${Math.floor(s/3600)} h ${String(Math.round(s%3600/60)).padStart(2,"0")}`:`${Math.floor(s/86400)} d ${Math.round(s%86400/3600)} h`};
/* un coût en dollars (les modèles facturent en $) : « $0.07 », « $1.25 » */
export const usd=v=>v>0?`$${v.toLocaleString("en-GB",{minimumFractionDigits:2,maximumFractionDigits:v<0.1?3:2})}`:"";
/* « à valider » et « à vérifier » se confondaient (un novice a cliqué l'un pour l'autre) : chaque libellé dit l'objet */
export const TASK={en_attente:"waiting",en_cours:"running",login:"login needed",captcha:"captcha","2fa":"2FA code",a_valider:"to review",a_verifier:"result to check",bloque:"site blocked",termine:"done",echec:"failed",annulee:"cancelled"};
export const PROF={pending:"waiting",starting:"starting…",running:"running",stopped:"stopped",sleeping:"asleep",error:"error"};
const ACC_TAG={ok:"",lost:" · logged out?",unchecked:"",extra:" · detected"};
const ACC_TIP={ok:"Account on the list, and this site's session is present in the profile",
  lost:"Account on the list, but this site's session cookie is missing: the account is probably logged out (“Log back in” opens a task you can take over from your phone)",
  unchecked:"Account on the list. This site is not one that can be checked automatically: its session is not verified",
  extra:"Session seen in this profile's browser, but the account is not on the list: “Add” puts it there (the bell becomes available)"};
/* mêmes listes que db.py : ACTIVE = la tâche tient encore son navigateur, NEEDS_HUMAN = un humain doit agir */
export const ACTIVE=["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"];
export const NEEDS_HUMAN=["login","captcha","2fa","a_valider","bloque"];
export const store={get:(k,d)=>{try{return localStorage.getItem(k)??d}catch(e){return d}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}}};
/* une action faite (mutSeq + 1) : les pages rechargent tout de suite (kick), et une lecture partie avant elle est refaite
   (get) : sinon elle arrivait après l'affichage optimiste et le remplaçait par l'état d'avant le clic */
let mutSeq=0;const RUNS=new Set();
const kick=()=>RUNS.forEach(r=>r());
export const api=async(method,url,body)=>{
  const r=await fetch(url,{method,headers:{"X-Requested-With":"browser_agents",...(body?{"Content-Type":"application/json"}:{})},body:body?JSON.stringify(body):undefined});
  if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch(e){}throw new Error(m)}
  const out=await r.json();if(method!=="GET"){mutSeq++;setTimeout(kick)}return out};
export const get=async url=>{for(let i=0;;i++){const seq=mutSeq,r=await fetch(url);if(!r.ok)throw new Error(r.statusText);
  const out=await r.json();if(seq===mutSeq||i>=2)return out}};
/* le toast : l'erreur d'une action s'affiche en bas de l'écran, là où on regarde, quel que soit le défilement (jamais
   seulement en haut de page) ; un clic le ferme, il part seul après quelques secondes */
let toastEl=null,toastTimer=null;
export function toast(m,kind="bad"){if(!m){if(toastEl)toastEl.hidden=true;return}
  if(!toastEl){toastEl=document.createElement("div");toastEl.setAttribute("role","status");toastEl.onclick=()=>{toastEl.hidden=true};document.body.append(toastEl)}
  toastEl.className=`toast ${kind}`;toastEl.textContent=m;toastEl.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{toastEl.hidden=true},kind==="bad"?9000:5000)}
export const say=m=>{if(m)toast(m)};
/* une question avec des boutons qui disent ce qu'ils font (jamais confirm()) : ask(titre, texte, [{v, l, cls}]) rend la
   valeur du bouton choisi, null pour Annuler, Échap ou un clic à côté */
export function ask(title,text,buttons){return new Promise(res=>{const d=document.createElement("dialog");d.className="askmodal";
  d.innerHTML=`<form method="dialog"><h3>${esc(title)}</h3>${text?`<p>${esc(text)}</p>`:""}<div class="foot">${buttons.map(b=>`<button class="btn ${b.cls||""}" value="${esc(b.v)}" ${b.v==="cancel"?"formnovalidate":""}>${esc(b.l)}</button>`).join("")}</div></form>`;
  document.body.append(d);d.addEventListener("close",()=>{const v=d.returnValue;d.remove();res(v&&v!=="cancel"?v:null)});
  d.addEventListener("click",e=>{if(e.target===d)d.close("cancel")});d.showModal();const c=d.querySelector('button[value="cancel"]');if(c)c.focus()})}
export const confirmAsk=(title,text,ok="Confirm",cls="pri")=>ask(title,text,[{v:"cancel",l:"Cancel"},{v:"ok",l:ok,cls}]).then(v=>v==="ok");
/* l'état du PC vu par health() : l'âge du dernier battement du réconciliateur ; au-delà de PC_SILENT_S, un vœu (Claude
   demandé, arrêt, clôture) ne partira pas et la liste le dit */
export const PC_SILENT_S=15;
export const pulse={age:null,seen:false};
export const pcDown=()=>pulse.seen&&(pulse.age===null||pulse.age>PC_SILENT_S);
/* « Masquer les essais » : les tâches créées sans notification (quiet) sont des tests ; cachées par défaut, retenu */
export const hideQuiet=()=>store.get("f-quiet","1")==="1";
/* « À traiter » : une étape humaine (needs_human, db.NEEDS_HUMAN) ou un résultat à vérifier, que seul un humain
   valide (un novice ne le trouvait pas sous « Les autres ») */
export const toTreat=t=>!!t.needs_human||t.status==="a_verifier";
/* « Masquer les essais » ne cache que les essais FINIS : une tâche sans notification qui tourne ou qui attend un humain
   (les relevés des sessions Claude sont créés ainsi) reste listée et comptée, sinon « Needs you » mentait */
export const hiddenTest=t=>!!t.quiet&&["termine","echec","annulee"].includes(t.status);
/* un objectif qui commence par une adresse : les mots d'abord, l'adresse après (la ligne coupée montrait l'adresse seule) */
const URLRX=/^(https?:\/\/\S+)\s+([\s\S]+)$/;
export const goalParts=g=>{const m=URLRX.exec(g||"");return m?{text:m[2].trim(),url:m[1]}:{text:g||"",url:""}};
const goalHtml=g=>{const x=goalParts(g);return x.url?`${esc(x.text)} <span class="gurl">${esc(x.url.replace(/^https?:\/\/(www\.)?/,""))}</span>`:esc(g)};

/* ---- mise à jour en direct : le serveur prévient (/api/stream), la page ne redessine que ce qui a changé ---- */
/* live(load) : load() tout de suite, puis à chaque changement annoncé par le serveur, et toutes les 15 s pour ce que la
   base ne dit pas (âge du réconciliateur, « il y a 3 min »). Sans flux (coupé, onglet caché : un navigateur ne garde
   que ~6 connexions par site, pages ouvertes comprises), toutes les 4 s comme avant. Renvoie refresh() : un seul
   chargement à la fois, plus un dernier si on en redemande pendant (il voit alors l'état d'après le clic). */
export function live(load,{slow=15000,fast=4000}={}){
  let es=null,timer=null,busy=null,queued=null;
  function run(){
    if(!busy){busy=Promise.resolve().then(load).catch(e=>console.warn(e)).finally(()=>{busy=null});return busy}
    if(!queued)queued=busy.then(()=>{queued=null;return run()});return queued}
  const every=ms=>{clearInterval(timer);timer=setInterval(run,ms)};
  function open(){if(es||!("EventSource"in window))return;es=new EventSource("/api/stream");
    es.onopen=()=>{every(slow);run()};   /* une reconnexion a pu manquer des changements */
    es.addEventListener("profiles",run);es.addEventListener("tasks",run);es.addEventListener("schedules",run);
    es.onerror=()=>{every(fast);   /* EventSource se reconnecte seul ; en attendant, l'ancien rythme */
      if(es&&es.readyState===EventSource.CLOSED){es=null;setTimeout(()=>{if(!document.hidden)open()},5000)}}}   /* une réponse en erreur (502 pendant un redémarrage) le ferme pour de bon */
  function close(){if(es){es.close();es=null}every(fast)}
  document.addEventListener("visibilitychange",()=>{if(document.hidden)close();else{open();run()}});
  /* un élément laissé tel quel pendant une saisie (patch) se met à jour dès qu'on quitte le champ ; pas quand le
     focus passe à un autre élément de la même ligne (du texte au bouton « Envoyer », au clavier) */
  document.addEventListener("focusout",e=>{if(!(e.target.matches&&e.target.matches("input,select,textarea")))return;
    const k=e.target.closest("[data-key]");if(k&&e.relatedTarget&&k.contains(e.relatedTarget))return;setTimeout(run)});
  RUNS.add(run);every(fast);if(!document.hidden)open();run();
  return run}
/* le bouton sous le doigt ou la souris : patch ne remplace pas son élément avant le relâchement (remplacé entre l'appui
   et le relâchement, le navigateur ne déclenche aucun clic : « Envoyer » demandait deux clics), puis on redessine */
let pressed=null,deferred=false;
document.addEventListener("pointerdown",e=>{pressed=e.target},true);
const release=()=>setTimeout(()=>{pressed=null;if(deferred){deferred=false;kick()}});   /* après le clic */
document.addEventListener("pointerup",release,true);document.addEventListener("pointercancel",release,true);
/* patch(box, items, bind) : les enfants de box deviennent items ([{key, html}]) sans tout redessiner. Un élément au
   même HTML est gardé tel quel (image, dépliage, saisie) ; un autre est remplacé puis bind(nouveau) ; l'ordre suit
   items. Un élément où le curseur est dans un champ attend la fin de la saisie. Les [data-keep] (un formulaire
   entamé, une chronologie déjà chargée) passent de l'ancien au nouveau tels quels ; bind() voit l'élément en place. */
export function patch(box,items,bind){
  const old=new Map([...box.children].map(n=>[n.dataset.key,n]));let prev=null;const fresh=[];
  for(const it of items){let n=old.get(it.key);old.delete(it.key);
    const a=document.activeElement,typing=n&&a&&n.contains(a)&&a.matches("input,select,textarea");
    const held=n&&pressed&&n.contains(pressed);if(held&&n._html!==it.html)deferred=true;
    if(!n||(n._html!==it.html&&!typing&&!held)){
      const t=document.createElement("template");t.innerHTML=it.html.trim();const m=t.content.firstElementChild;
      m.dataset.key=it.key;m._html=it.html;
      if(n){for(const k of m.querySelectorAll("[data-keep]")){const o=n.querySelector(`[data-keep="${CSS.escape(k.dataset.keep)}"]`);if(o)k.replaceWith(o)}
        /* [data-keepval] : la valeur choisie à la main (modèle, case) passe à l'élément neuf, ses écouteurs restent ceux du
           neuf ; pas touchée, l'élément neuf suit le serveur (un lancement avec un autre modèle, depuis Telegram) */
        for(const k of m.querySelectorAll("[data-keepval]")){const o=n.querySelector(`[data-keepval="${CSS.escape(k.dataset.keepval)}"]`);if(!o||!o.dataset.touched)continue;
          k.dataset.touched=1;if(k.type==="checkbox")k.checked=o.checked;else if([...(k.options||[])].some(x=>x.value===o.value))k.value=o.value}
        n.replaceWith(m)}
      n=m;fresh.push(m)}
    const at=prev?prev.nextElementSibling:box.firstElementChild;if(at!==n)box.insertBefore(n,at);prev=n}
  for(const n of old.values())n.remove();
  if(bind)fresh.forEach(bind)}

/* ---- profils ---- */
export const ui={typing:false,accOpen:new Set()};   /* un formulaire est en cours de saisie : ne pas le redessiner */
const exporting={};
async function exportProfile(n,refresh){
  if(!confirm(`The exported file contains the active logins of the profile “${n}”: anyone who has it can sign in to your accounts. Keep it private. Continue?`))return;
  exporting[n]="Preparing…";refresh();
  try{const {token}=await api("POST",`/api/profiles/${encodeURIComponent(n)}/export`);
    for(let i=0;i<240;i++){await new Promise(r=>setTimeout(r,1500));const s=await api("GET",`/api/exports/${token}`);
      if(s.status==="ready"){location.href=`/api/exports/${token}/file`;break}
      if(s.status==="error")throw new Error(s.message||"export failed");
      if(i===239)throw new Error("export took too long")}}
  catch(x){say(x.message)}finally{setTimeout(()=>{delete exporting[n];refresh()},2500)}}
export const newProfileForm=()=>`<form class="new" id="newform"><input type="text" name="name" placeholder="Profile name (e.g. work)" maxlength="32" required autocapitalize="off" autocorrect="off" spellcheck="false" autocomplete="off" enterkeyhint="go">
    <input type="text" name="notes" placeholder="Note (optional)" maxlength="200"><button class="btn pri">Create profile</button></form>`;
/* La dernière capture d'écran des tâches de ce profil (ses copies comprises) : ce que son navigateur montrait en dernier */
export function lastShot(name,tasks){
  for(const t of tasks||[])if(t.identity===name&&t.last_shot)return t;   /* /api/tasks est trié du plus récent au plus ancien */
  return null}
const IC={copy:'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>',open:'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  play:'<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15a1 1 0 0 0 1.5.9l12-7.5a1 1 0 0 0 0-1.8l-12-7.5A1 1 0 0 0 7 4.5z"/></svg>',
  stop:'<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>',
  edit:'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/></svg>',
  dl:'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>',
  trash:'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>',
  bell:'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4"/></svg>',
  redo:'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0 2.5 6"/><path d="M20 4v7h-7"/></svg>',
  plus:'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  img:'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/></svg>'};
/* Une commande à taper dans un terminal du PC (reprendre une session Claude, ouvrir l'espace Claude d'un profil) :
   la commande entière, « Copier » à côté. Sans presse-papiers (page en http) : un clic sélectionne le texte */
const cmdLine=(label,cmd,tip)=>`<div class="cmd" onclick="event.stopPropagation()"><span class="lbl">${label}</span><code title="${esc(tip)}"><span>${esc(cmd)}</span></code><button class="btn mini ghost" type="button" data-copy="${esc(cmd)}">Copy</button></div>`;
/* en capture : la ligne .cmd arrête la propagation (un clic dessus ne replie pas la tâche), le document ne l'aurait jamais vu */
document.addEventListener("click",async e=>{const b=e.target.closest&&e.target.closest("button[data-copy]");if(!b)return;
  const code=b.parentElement.querySelector("code"),sel=()=>{if(!code)return;const r=document.createRange();r.selectNodeContents(code);const s=getSelection();s.removeAllRanges();s.addRange(r)};
  let ok=false;
  try{await navigator.clipboard.writeText(b.dataset.copy);ok=true}
  catch(_){   /* page en http : l'ancienne copie, sur un champ temporaire (dans la modale ouverte : le reste de la page y est inerte) */
    const ta=document.createElement("textarea");ta.value=b.dataset.copy;ta.setAttribute("readonly","");ta.style.cssText="position:fixed;top:0;left:0;opacity:0";
    (b.closest("dialog")||document.body).append(ta);ta.select();try{ok=document.execCommand("copy")}catch(_){}ta.remove();b.focus()}
  if(!ok)sel();const was=b.innerHTML;b.textContent=ok?"Copied":"Ctrl+C";
  setTimeout(()=>{b.innerHTML=was},1600)},true);
/* tasks (facultatif) : la dernière liste de /api/tasks, pour la fenêtre du navigateur */
/* La photo d'un profil : la sienne (/api/profiles/N/avatar?v=, une nouvelle photo est une nouvelle adresse) ou ses
   initiales sur une teinte tirée de son nom (deux profils se distinguent d'un coup d'œil). edit : un bouton qui
   change la photo (clic, ou une image glissée dessus) */
const hue=n=>{let h=0;for(const c of n)h=(h*31+c.charCodeAt(0))%360;return h};
export const avatarUrl=p=>p.avatar_at?`/api/profiles/${encodeURIComponent(p.name)}/avatar?v=${p.avatar_at}`:"";
export const avatar=(p,edit=false,cls="")=>{const n=esc(p.name),u=avatarUrl(p),
    ini=esc(p.name.replace(/[^a-z0-9]/gi,"").slice(0,2)||"?"),
    /* une photo qui ne charge pas (supprimée entre deux rendus) laisse place aux initiales, jamais une image cassée */
    inner=u?`<img alt="" src="${esc(u)}" loading="lazy" decoding="async" data-ini="${ini}" onerror="const b=document.createElement('b');b.textContent=this.dataset.ini;this.parentElement.classList.add('ini');this.replaceWith(b)">`:`<b aria-hidden="true">${ini}</b>`;
  return edit?`<button type="button" class="pav ${u?"":"ini"} ${cls}" style="--h:${hue(p.name)}" data-a="avatar" data-n="${n}" aria-label="${u?"Change the photo of":"Add a photo to"} ${n}" title="${u?"Change photo":"Add a photo"} (click, or drag an image here)">${inner}</button>`
    :`<span class="pav ${u?"":"ini"} ${cls}" style="--h:${hue(p.name)}" aria-hidden="true">${inner}</span>`};
const AV=256;   /* px : le carré envoyé (WebP, 10 à 40 Ko) ; net sur un écran x3 à la plus grande taille affichée */
/* le fichier choisi devient un carré : une photo presque carrée est recadrée au centre, un logo allongé tient entier
   sur fond transparent (recadré, « the logo » perdrait ses lettres). SVG et GIF passent aussi : redessinés ici */
async function avatarData(file){
  if(!file||!/^image\//.test(file.type))throw new Error("This file is not an image: choose a PNG, JPEG, WebP, GIF or SVG");
  const url=URL.createObjectURL(file);
  try{const img=new Image();img.src=url;
    try{await img.decode()}catch(_){throw new Error("This image can't be opened: try another file (PNG or JPEG)")}
    const w=img.naturalWidth||AV,h=img.naturalHeight||AV,c=document.createElement("canvas");c.width=c.height=AV;const g=c.getContext("2d");
    g.imageSmoothingQuality="high";
    if(Math.max(w,h)/Math.min(w,h)<=1.25){const s=Math.min(w,h);g.drawImage(img,(w-s)/2,(h-s)/2,s,s,0,0,AV,AV)}
    else{const k=AV*.84/Math.max(w,h),dw=w*k,dh=h*k;g.drawImage(img,(AV-dw)/2,(AV-dh)/2,dw,dh)}
    let b=await new Promise(r=>c.toBlob(r,"image/webp",.9));
    if(!b||b.type!=="image/webp")b=await new Promise(r=>c.toBlob(r,"image/png"));   /* Safari n'écrit pas le WebP */
    return await new Promise((ok,ko)=>{const fr=new FileReader();fr.onload=()=>ok(fr.result);fr.onerror=()=>ko(new Error("Unreadable image"));fr.readAsDataURL(b)})}
  finally{URL.revokeObjectURL(url)}}
async function putAvatar(name,file,refresh,btn){
  if(btn)btn.classList.add("busy");
  try{const data=file?await avatarData(file):null;
    await api("PUT",`/api/profiles/${encodeURIComponent(name)}/avatar`,{data});
    toast(file?`Photo of “${name}” saved`:`Photo of “${name}” removed: its initials replace it`,"ok");refresh()}
  catch(x){toast(x.message)}finally{if(btn)btn.classList.remove("busy")}}
function pickAvatar(name,refresh,btn){
  const i=document.createElement("input");i.type="file";i.accept="image/*";i.hidden=true;
  i.onchange=()=>{const f=i.files&&i.files[0];i.remove();if(f)putAvatar(name,f,refresh,btn)};
  (btn&&btn.closest("dialog")||document.body).append(i);i.click()}
/* une image lâchée à côté de la photo : rien (le navigateur ouvrirait le fichier à la place du back-office) */
addEventListener("dragover",e=>{if(e.dataTransfer&&[...e.dataTransfer.types].includes("Files"))e.preventDefault()});
addEventListener("drop",e=>{if(e.dataTransfer&&[...e.dataTransfer.types].includes("Files"))e.preventDefault()});
/* Les morceaux d'un profil, partagés par la carte et la ligne (vue liste) */
const MAXACC=3;   /* au-delà, « +N » : un clic déplie la liste entière (rien n'est caché pour de bon) */
const PROFS=new Map();   /* nom -> {p,tasks} : la modale « Modifier » relit le dernier état vu par la liste */
const profBits=(p,tasks)=>{PROFS.set(p.name,{p,tasks});const shot=lastShot(p.name,tasks),live=p.observed==="running",n=esc(p.name),
  asleep=p.desired==="sleeping",   /* en veille (personne ne s'en sert) : « Ouvrir » le rallume via /wake and attend qu'il réponde */
  wakeBtn=label=>`<a class="btn pri" href="/wake/${encodeURIComponent(p.name)}" target="_blank" rel="noopener" title="Asleep to free up memory: it wakes up when you open it, in a few seconds">${IC.open}${label}</a>`;
  const waiting=(tasks||[]).filter(t=>t.identity===p.name&&t.needs_human).length;   /* une tâche de ce profil attend un humain */
  const accs=p.account_status||[],open=ui.accOpen.has(p.name),shown=open?accs:accs.slice(0,MAXACC);
  return{shot,live,n,waiting,av:avatar(p,true),tags:tagChips(p.tags,"",ui.tagFilter),   /* la page Profiles filtre au clic (ui.tagFilter) */
    tagEdit:`<button class="btn mini ghost tagbtn" type="button" data-a="edit" data-n="${n}" title="${(p.tags||[]).length?"Change its tags":"File this profile under a category (Content, Agency…)"}">${(p.tags||[]).length?"+":"+ Tag"}</button>`,
    win:`<div class="win ${live?"live":""}">
    ${shot?`<img loading="lazy" alt="Last screen of the browser of ${n}" src="/api/shots/${shot.id}/${encodeURIComponent(shot.last_shot)}" data-mono="${esc(p.name.slice(0,2))}" onerror="const d=document.createElement('div'),b=document.createElement('b');d.className='mono';b.textContent=this.dataset.mono;d.append(b);this.replaceWith(d)">`
      :`<div class="mono"><b>${esc(p.name.slice(0,2))}</b><small>${live?"browser open":asleep?"asleep":"browser closed"}</small></div>`}</div>`,
    pill:`<span class="pill ${esc(p.observed)}">${esc(PROF[p.observed]||p.observed)}${p.desired!=="running"&&p.observed==="running"?(asleep?" → asleep":" → stopped"):""}</span>`,
    wait:waiting?`<span class="pill a_valider">${plural(waiting,"task")} waiting for you</span>`:"",
    lost:(p.account_status||[]).filter(a=>a.state==="lost").length,
    main:`${live&&!asleep?`<a class="btn pri" href="${esc(p.vnc_url)}" target="_blank" rel="noopener">${IC.open}Open</a>`
        :asleep?wakeBtn("Open"):p.desired==="running"?`<button class="btn pri" disabled>Starting…</button>`:`<button class="btn pri" data-a="start" data-n="${n}">${IC.play}Start</button>`}
      <button class="btn" data-a="edit" data-n="${n}" title="Edit the profile: accounts, name, skills, stop, export, delete">${IC.edit}Edit</button>`,
    meta:`<span><b>${p.tasks}</b> task${p.tasks===1?"":"s"}${p.active_tasks?` · <b>${p.active_tasks}</b> running`:""}</span><span>last active ${agoText(p.last_activity)}</span>`,
    acts:`${live&&!asleep?`<a class="btn pri" href="${esc(p.vnc_url)}" target="_blank" rel="noopener">${IC.open}Open browser</a>`
        :asleep?wakeBtn("Open browser"):p.desired==="running"?`<button class="btn pri" disabled>Starting…</button>`:`<button class="btn pri" data-a="start" data-n="${n}">${IC.play}Start</button>`}
      <button class="btn" data-a="newtask" data-n="${n}" title="Ask it to do something online">${IC.plus}New task</button>`,
    ico:`<span class="ico">
      ${p.desired==="running"||asleep?`<button class="btn ghost icon" data-a="stop" data-n="${n}" aria-label="Stop" title="Stop the browser (its logins are kept). Renaming and exporting are done on a stopped profile">${IC.stop}</button>`:""}
      ${p.observed==="stopped"&&p.desired==="stopped"||p.rename_to||exporting[p.name]?`<button class="btn ghost icon" data-a="rename" data-n="${n}" ${p.rename_to?"disabled":""}
        aria-label="Rename" title="${p.rename_to?"Renaming in progress…":"Rename the profile"}">${IC.edit}</button>
      <button class="btn ghost icon" data-a="export" data-n="${n}" ${exporting[p.name]?"disabled":""}
        aria-label="Export" title="Export: download the profile (logins included)">${exporting[p.name]?`<span>${exporting[p.name]}</span>`:IC.dl}</button>`:""}
      <button class="btn ghost icon del" data-a="delete" data-n="${n}" aria-label="Delete" title="Delete the profile">${IC.trash}</button></span>`,
    sites:`<span class="hint">Accounts</span>${shown.map(a=>`<span class="site ${a.state}" title="${esc(ACC_TIP[a.state])}">${a.state==="ok"?"✓ ":""}${esc(a.site)}${ACC_TAG[a.state]}${a.state==="unchecked"?""
        :a.state==="extra"?`<button class="btn mini pri" data-a="declare" data-n="${n}" data-s="${esc(a.site)}" data-v="${esc((p.accounts||[]).join(","))}" title="Add this account to the list: it is tracked, and the bell can warn you if it logs out">Add</button>`
        :`<button class="bell ${a.watch?"on":""}" data-a="watch" data-n="${n}" data-s="${esc(a.site)}" aria-pressed="${!!a.watch}" aria-label="${a.watch?"Alert on":"No alert"}"
          title="${a.watch?`Alert on: if ${esc(a.site)} logs out, a Telegram message lets you log back in from your phone. Click to turn it off`:`No alert. Click to get a Telegram message if ${esc(a.site)} logs out`}">${IC.bell}</button>`}${a.state==="lost"||a.state==="ok"||a.state==="unchecked"?`<button class="btn mini ${a.state==="lost"?"":"ghost"} rec" data-a="reconnect" data-n="${n}" data-s="${esc(a.site)}" ${live||asleep?"":"disabled"}
          title="${live||asleep?`Open a “Log back in to ${esc(a.site)}” task: you sign in from your phone (Take over) or the PC, and the task closes by itself once the session is back`:"Start the profile's browser first"}">${a.state==="lost"?"Log back in":IC.redo}</button>`:""}</span>`).join("")||'<span class="hint">no known account</span>'}
      ${accs.length>MAXACC?`<button class="btn mini ghost" data-a="moreacc" data-n="${n}" title="${open?"Collapse":"Show all accounts: "+esc(accs.slice(MAXACC).map(a=>a.site).join(", "))}">${open?"less":"+"+(accs.length-MAXACC)}</button>`:""}
      <button class="btn mini ghost" data-a="accounts" data-n="${n}" data-v="${esc((p.accounts||[]).join(", "))}" title="The list of sites where this profile has an account">Edit</button>`,
    form:"",
    /* le bruit de développeur (l'espace Claude, les skills) reste, replié : « Avancé » (son état survit au redessin) */
    adv:`<details class="adv" data-adv="${n}" ${advOpen.has(p.name)?"open":""}><summary>Advanced</summary>${p.workspace?cmdLine("Claude workspace",`cd ${p.workspace} && claude`,"To type in a terminal on the PC: Claude opens in this profile's workspace, to install skills (.claude/skills) or MCP servers (.mcp.json). Tasks started with “My Claude” load them"):""}<div class="cmd"><span class="lbl">Skills</span><span class="skn">${(p.skills||[]).length?`${p.skills.length} shared from your Claude`:"none shared"}</span>
      <button class="btn mini ghost" type="button" data-a="skills" data-n="${n}" data-v="${esc(JSON.stringify(p.skills||[]))}" title="Choose which skills of your main Claude this profile's Claude can use (My Claude)">Choose</button></div></details>`}};
/* Les catégories d'un profil (identities.tags) : une pastille par tag, sa teinte tirée de son nom (la même partout).
   rm : le nom du profil, chaque pastille porte un × qui retire le tag ; filter : un clic montre ce tag seul (page Profiles) */
/* teinte d'un tag : une de 8 bien séparées, dans l'ordre alphabétique des tags connus (deux catégories ne se ressemblent jamais) */
const TAGH=[212,145,28,280,350,48,185,320];
const tagHue=t=>{const all=[...(ui.tags||[])].sort((a,b)=>a.localeCompare(b)),i=all.indexOf(t);return i<0?hue(t):TAGH[i%TAGH.length]};
const tagChips=(tags,rm,filter)=>(tags||[]).map(t=>filter?`<button type="button" class="ptag" style="--h:${tagHue(t)}" data-ptag="${esc(t)}" title="Show only the profiles tagged ${esc(t)}">${esc(t)}</button>`
  :`<span class="ptag" style="--h:${tagHue(t)}">${esc(t)}${rm?`<button type="button" data-a="untag" data-n="${esc(rm)}" data-t="${esc(t)}" aria-label="Remove the tag ${esc(t)}" title="Remove this tag">×</button>`:""}</span>`).join("");
const advOpen=new Set();   /* les « Avancé » dépliés (profils par nom, tâches par « t<id> ») */
/* tasks (facultatif) : la dernière liste de /api/tasks, pour la fenêtre du navigateur */
export const profileCard=(p,tasks)=>{const x=profBits(p,tasks);
  return`<div class="card pcard ${p.observed==="error"||x.waiting?"needs":""}" data-profile="${x.n}">
  <div class="pbody"><div class="head">${x.av}<span class="grow" title="${x.n}">${x.n}</span>${x.pill}</div>
    <div class="meta">${x.wait}${x.lost?`<span class="pill a_valider">${plural(x.lost,"account")} logged out</span>`:""}${x.meta}</div>
    <div class="ptags">${x.tags}${x.tagEdit}</div>
    ${p.notes?`<div class="note one" title="${esc(p.notes)}">${esc(p.notes)}</div>`:""}${p.message?`<div class="msg">${esc(p.message)}</div>`:""}
    <div class="acts">${x.main}</div></div></div>`};
/* La même chose en une ligne (vue liste) : nom, état, chiffres, deux boutons */
export const profileRow=(p,tasks)=>{const x=profBits(p,tasks);
  return`<div class="prow ${p.observed==="error"||x.waiting?"needs":""}" data-profile="${x.n}">
  <div class="pline">${x.av}<div class="pid"><div class="head"><span class="grow" title="${x.n}">${x.n}</span>${x.tags}${x.pill}${x.wait}${x.lost?`<span class="pill a_valider">${plural(x.lost,"account")} logged out</span>`:""}</div>
      <div class="meta">${x.meta}${p.notes?`<span class="one" title="${esc(p.notes)}">${esc(p.notes)}</span>`:""}${p.message?`<span class="msg">${esc(p.message)}</span>`:""}</div></div>
    <div class="acts">${x.main}</div></div></div>`};
/* La modale « Modifier » d'un profil : tout ce que la carte ne montre plus (comptes, nouvelle tâche, arrêt, renommer,
   exporter, skills, suppression). Elle suit le dernier état de la liste (syncProfileModal) */
let profModal=null;
const profModalBody=(p,tasks)=>{const x=profBits(p,tasks),n=x.n,stopped=p.observed==="stopped"&&p.desired==="stopped";
  return`${p.notes?`<p class="note">${esc(p.notes)}</p>`:""}${p.message?`<p class="msg">${esc(p.message)}</p>`:""}
  <section><h4>Tags</h4><div class="ptags m">${tagChips(p.tags,p.name)||'<span class="hint">No tag yet: pick a category below, or type a new one.</span>'}</div>
    <div class="macts tagadd">${(ui.tags||[]).filter(t=>!(p.tags||[]).some(h=>h.toLowerCase()===t.toLowerCase())).map(t=>`<button class="btn mini ghost" type="button" data-a="tag" data-n="${n}" data-t="${esc(t)}" title="File this profile under ${esc(t)} too">+ ${esc(t)}</button>`).join("")}
      <span class="newtag"><input type="text" maxlength="24" placeholder="New tag (e.g. Content)" aria-label="New tag" autocomplete="off" enterkeyhint="done"><button class="btn mini" type="button" data-a="tagnew" data-n="${n}">Add</button></span></div></section>
  <section><h4>Photo</h4><div class="pphoto">${avatar(p,true,"big")}<div><div class="macts">
    <button class="btn" type="button" data-a="avatar" data-n="${n}">${IC.img}${p.avatar_at?"Change photo":"Add a photo"}</button>
    ${p.avatar_at?`<button class="btn ghost bad" type="button" data-a="avatar-rm" data-n="${n}" title="The profile goes back to its initials">Remove</button>`:""}</div>
    <p class="hint m"><span>Choose an image<span class="kbd">, drag it onto the photo or paste it here (Ctrl+V)</span>. It is cropped to a square.</span></p></div></div></section>
  <section><h4>Browser</h4><div class="macts">${x.main.replace(/<button class="btn" data-a="edit"[^]*?<\/button>/,"")}
    <button class="btn" data-a="newtask" data-n="${n}" title="Ask it to do something online">${IC.plus}New task</button>
    ${p.desired==="running"||p.desired==="sleeping"?`<button class="btn" data-a="stop" data-n="${n}" title="${p.desired==="sleeping"?"Stop it for good: it no longer wakes up by itself (its logins are kept)":"Stop the browser (its logins are kept)"}">${IC.stop}Stop</button>`:""}</div>
    <p class="hint m">${x.meta.replace(/<\/?b>/g,"")}</p></section>
  <section><h4>Accounts</h4><div class="sites">${x.sites}</div></section>
  <section><h4>Profile</h4><div class="macts">
    <button class="btn" data-a="rename" data-n="${n}" ${stopped&&!p.rename_to?"":"disabled"} title="${stopped?"Rename the profile":"Stop the browser first: renaming and exporting are done on a stopped profile"}">${IC.edit}Rename</button>
    <button class="btn" data-a="export" data-n="${n}" ${stopped&&!exporting[p.name]?"":"disabled"} title="Export: download the profile (logins included)">${IC.dl}${exporting[p.name]||"Export"}</button>
    <button class="btn bad" data-a="delete" data-n="${n}" title="Delete the profile">${IC.trash}Delete</button></div>
    ${stopped?"":`<p class="hint m">Renaming and exporting are done on a stopped profile: stop the browser first.</p>`}</section>
  <section>${x.adv}</section>`};
function profileModal(name,refresh,onTask){
  if(profModal)return;
  const d=document.createElement("dialog");d.className="pmodal";
  d.innerHTML=`<div class="head"><h3>Edit <span class="n">${esc(name)}</span></h3><button class="btn ghost" type="button" data-close aria-label="Close">Close</button></div><div class="pmbody"></div>`;
  document.body.append(d);profModal={name,d,refresh,onTask};
  d.addEventListener("close",()=>{profModal=null;d.remove()});
  d.addEventListener("click",e=>{if(e.target===d||e.target.closest("[data-close]"))d.close()});
  d.addEventListener("paste",e=>{const f=[...(e.clipboardData&&e.clipboardData.files)||[]].find(f=>/^image\//.test(f.type));   /* une image copiée devient la photo */
    if(!f||e.target.matches&&e.target.matches("input,textarea"))return;e.preventDefault();putAvatar(name,f,refresh,d.querySelector(".pav.big"))});
  syncProfileModal();d.showModal()}
/* appelée après chaque rendu de la liste : la modale ouverte se redessine (sauf pendant une saisie) ou se ferme si le profil a disparu */
export function syncProfileModal(){
  if(!profModal)return;const {name,d,refresh,onTask}=profModal,e=PROFS.get(name);
  if(!e){d.close();return}
  const body=d.querySelector(".pmbody"),a=document.activeElement;
  const html=profModalBody(e.p,e.tasks);if(body._html===html||(a&&body.contains(a)&&a.matches("input,select,textarea")))return;
  body.innerHTML=html;body._html=html;
  bindProfiles(body,()=>refresh(),null,onTask)}
/* La modale « Skills » d'un profil : ceux du Claude principal (vus par le PC hôte), cochés = prêtés à l'espace Claude du profil.
   Le PC les relie dans les secondes qui suivent ; ses tâches « Mon Claude » les chargent */
async function skillsModal(name,have,refresh){
  const all=await api("GET","/api/skills"),sel=new Set(have);
  const known=new Set(all.map(k=>k.name)),list=[...all,...have.filter(h=>!known.has(h)).map(h=>({name:h,description:"",gone:true}))];
  /* runtime.main_skills() names the source: « à toi » (his own skills, shown without a tag), « compte claude.ai », « plugin X ».
     Accepts the old French words and English ones, so the server can change its wording without breaking this */
  const ownSrc=s=>/^(à toi|yours?|your own|own)$/i.test(s||""),srcName=s=>/^compte claude\.ai$/i.test(s)?"claude.ai account":s;
  const d=document.createElement("dialog");d.className="skmodal";
  d.innerHTML=`<form method="dialog"><h3>Skills of “${esc(name)}”</h3>
    <p class="hint">${list.length?"Tick the skills of your main Claude that this profile's Claude can use. They follow the original: a change shows up here.":"No skills seen yet: the PC checks every few seconds (your skills, those of your claude.ai account and of your plugins)."}</p>
    <input type="search" placeholder="Search a skill…" aria-label="Search a skill">
    <div class="sklist">${list.map(k=>`<label class="skrow" data-q="${esc((k.name+" "+k.description+" "+srcName(k.source||"")).toLowerCase())}"><input type="checkbox" value="${esc(k.name)}" ${sel.has(k.name)?"checked":""}>
      <span><b>${esc(k.name)}</b>${k.source&&!ownSrc(k.source)?` <i class="sksrc">${esc(srcName(k.source))}</i>`:""}${k.gone?` <em>not found in your main Claude</em>`:""}<small>${esc(k.description)}</small></span></label>`).join("")}</div>
    <div class="foot"><span class="cnt"></span><span class="sp"></span><button class="btn" value="cancel" formnovalidate>Cancel</button><button class="btn pri" value="ok">Save</button></div></form>`;
  document.body.append(d);
  const cnt=d.querySelector(".cnt"),boxes=[...d.querySelectorAll(".sklist input")],upd=()=>{cnt.textContent=`${boxes.filter(b=>b.checked).length} selected`};
  upd();d.addEventListener("change",upd);
  d.querySelector("input[type=search]").oninput=e=>{const q=e.target.value.trim().toLowerCase();
    d.querySelectorAll(".skrow").forEach(r=>r.hidden=!!q&&!r.dataset.q.includes(q))};
  d.addEventListener("close",async()=>{
    try{if(d.returnValue==="ok"){await api("PUT",`/api/profiles/${encodeURIComponent(name)}/skills`,{skills:boxes.filter(b=>b.checked).map(b=>b.value)});refresh()}}
    catch(x){say(x.message)}finally{d.remove()}});
  d.addEventListener("click",e=>{if(e.target===d)d.close("cancel")});   /* un clic sur le fond ferme sans enregistrer */
  d.showModal()}
/* branche le formulaire de création et les boutons des cartes ; refresh() redessine, created(nom) suit une création
   de profil, onTask(id) suit une tâche ajoutée depuis la carte */
export function bindProfiles(el,refresh,created,onTask){
  const f=el.querySelector("#newform");
  if(f){f.onsubmit=async e=>{e.preventDefault();
      try{say("");const name=f.name.value;await api("POST","/api/profiles",{name,notes:f.notes.value});f.reset();ui.typing=false;created&&created(name);refresh()}catch(x){say(x.message)}};
    f.addEventListener("input",()=>ui.typing=true);f.addEventListener("focusout",()=>ui.typing=false)}
  el.querySelectorAll("button[data-a]").forEach(b=>b.onclick=async()=>{
    const n=b.dataset.n,a=b.dataset.a;
    ui.typing=false;   /* un clic sur une carte (arrêter, renommer...) doit se voir tout de suite */
    try{say("");
      if(a==="edit"){profileModal(n,refresh,onTask);return}
      if(a==="avatar"){pickAvatar(n,refresh,b);return}
      if(a==="avatar-rm"){if(await confirmAsk(`Remove the photo of “${n}”?`,"The profile goes back to its initials. You can add a photo again whenever you like.","Remove","bad"))putAvatar(n,null,refresh);return}
      if(a==="newtask"){if(profModal)profModal.d.close();newTaskModal({profile:n,refresh,created:onTask});return}   /* la modale, profil imposé */
      if(a==="skills"){skillsModal(n,JSON.parse(b.dataset.v||"[]"),refresh);return}
      if(a==="export"){exportProfile(n,refresh);return}
      if(a==="rename"){const v=prompt(`New name for the profile “${n}” (lowercase letters, digits and hyphens):`,n);
        if(v===null||!v.trim()||v.trim()===n)return;await api("POST",`/api/profiles/${encodeURIComponent(n)}/rename`,{to:v.trim()});refresh();return}
      if(a==="watch"){await api("PUT",`/api/profiles/${encodeURIComponent(n)}/watch`,{site:b.dataset.s,on:b.getAttribute("aria-pressed")!=="true"});refresh();return}
      if(a==="tag"||a==="untag"||a==="tagnew"){const have=(PROFS.get(n)||{p:{}}).p.tags||[];let next;
        if(a==="untag")next=have.filter(t=>t!==b.dataset.t);
        else{const i=a==="tagnew"&&b.parentElement.querySelector("input"),t=(a==="tag"?b.dataset.t:i.value).trim();if(!t){i&&i.focus();return}
          next=[...have,t];if(i)i.value=""}
        await api("PUT",`/api/profiles/${encodeURIComponent(n)}/tags`,{tags:next});if(document.activeElement)document.activeElement.blur();refresh();return}
      if(a==="moreacc"){ui.accOpen.has(n)?ui.accOpen.delete(n):ui.accOpen.add(n);refresh();return}
      if(a==="declare"){const have=(b.dataset.v||"").split(",").filter(Boolean);   /* un compte détecté devient déclaré, en un clic */
        await api("PUT",`/api/profiles/${encodeURIComponent(n)}/accounts`,{accounts:[...have,b.dataset.s]});toast(`${b.dataset.s} added to the accounts of “${n}”`,"ok");refresh();return}
      if(a==="reconnect"){b.disabled=true;   /* la même tâche que la cloche ouvre quand une connexion se perd */
        const r=await api("POST",`/api/profiles/${encodeURIComponent(n)}/reconnect`,{site:b.dataset.s});
        toast(r.existing?`Task #${r.id} “Log back in to ${r.site}” is already open: it is waiting for you`:`Task #${r.id} created: sign in to ${r.site} with “Take over”`,"ok");
        if(onTask)onTask(r.id);else location.hash=`#tasks/${r.id}`;refresh();return}
      if(a==="accounts"){const v=prompt(`Accounts of the profile “${n}” (sites separated by commas, e.g. fiverr.com, upwork.com):`,b.dataset.v||"");
        if(v===null)return;await api("PUT",`/api/profiles/${encodeURIComponent(n)}/accounts`,{accounts:v.split(/[,\s]+/).filter(Boolean)});refresh();return}
      if(a==="delete"){   /* une seule boîte ; Annuler annule vraiment */
        const v=await ask(`Delete the profile “${n}”?`,"Its browser and its saved logins (cookies, accounts) are erased. To keep them, use “Export” first.",
          [{v:"cancel",l:"Cancel"},{v:"purge",l:"Delete",cls:"bad"}]);
        if(v!=="purge")return;
        await api("DELETE",`/api/profiles/${encodeURIComponent(n)}?purge=true`);
      }else await api("POST",`/api/profiles/${encodeURIComponent(n)}/${a}`);
      refresh()}catch(x){say(x.message)}});
  el.querySelectorAll(".newtag input").forEach(i=>i.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();i.nextElementSibling.click()}});
  el.querySelectorAll("details[data-adv]").forEach(d=>d.ontoggle=()=>{d.open?advOpen.add(d.dataset.adv):advOpen.delete(d.dataset.adv)});
  /* une image glissée sur la photo d'un profil la remplace */
  el.querySelectorAll("button.pav[data-a=avatar]").forEach(b=>{
    b.ondragover=e=>{if([...e.dataTransfer.types].includes("Files")){e.preventDefault();b.classList.add("drop")}};
    b.ondragleave=()=>b.classList.remove("drop");
    b.ondrop=e=>{e.preventDefault();b.classList.remove("drop");const f=e.dataTransfer.files[0];if(f)putAvatar(b.dataset.n,f,refresh,b)}});
}

/* ---- tâches : en créer une (Claude la lance sur le PC, ou elle attend le terminal), filtres, lignes dépliables, chronologie ---- */
/* Le même formulaire partout : en haut de la liste des tâches (profil au choix) ou depuis la fiche d'un profil
   (profil imposé). created(t) suit une création ; ui.typing garde le rendu automatique loin du formulaire en cours. */
/* names : les profils proposés quand le profil n'est pas imposé (une liste, pas un nom à retaper) */
/* par où la tâche sort sur internet (tasks.egress, egress.CHOICES) et ce qu'elle a vraiment pris (tasks.egress_used) */
export const EGRESS=[["auto","Automatic"],["home","My connection"],["proxy","Masked IP (proxy)"]];
export const EGRESS_FR={auto:"automatic",home:"my connection (this PC's IP)",proxy:"masked IP (residential proxy)",attente:"waiting for the first address"};
/* jusqu'où un run lancé va sur la tâche (tasks.depth, depth.CHOICES) : le temps maximal suit le niveau */
export const DEPTHS=[["rapide","Quick"],["normal","Normal"],["fond","Thorough"]];
export const DEPTH_FR={rapide:"quick",normal:"normal",fond:"thorough"};
const depthTitle="How far the task goes. Quick: does what is asked and stops (10 min at most). Normal: reads what matters and checks before finishing (20 min). Thorough: every results page, the detail of each item, measured values rather than estimates (60 min)";
const depthOptions=cur=>DEPTHS.map(([k,l])=>`<option value="${k}" ${k===(cur||"normal")?"selected":""}>${l}</option>`).join("");
const egressTitle="Where the task's browser goes out to the internet. Automatic: my connection whenever an account is involved, otherwise a masked IP to read pages without an account. My connection: always this PC's IP. Masked IP: always the residential proxy, in a blank browser (never with an account)";
const CRON_PRESETS=[["0 9 * * *","Every day at 9:00"],["0 9 * * 1-5","Monday to Friday at 9:00"],["0 9 * * 1","Every Monday at 9:00"],["0 9 1 * *","1st of every month at 9:00"],["0 * * * *","Every hour"],["*/30 * * * *","Every 30 minutes"]];
export const newTaskForm=(p,names=[])=>{const saved=store.get("launch-engine","")||DEF,main=mainOf(saved);
  const isPick=main===OR_CHOOSE||main===OC_CHOOSE,prov=main===OC_CHOOSE?"oc":"or";
  const omodel=saved&&isDyn(saved)?saved:store.get(prov==="oc"?"launch-omodel-oc":"launch-omodel-or","");
  const savedDec=store.get("decision-pick","")||"",decMain=decMainOf(savedDec),isDecPick=decMain===DEC_CHOOSE;
  const decModel=isOR(savedDec)?savedDec:store.get("decision-omodel","");
  return`<form class="new task ${p?"inprof":""}" id="newtask" ${p?`data-keep="newtask"`:""}>
  <label class="f wide goalf"><span>What to do <span class="opt">or say it all in one sentence, then "Understand my sentence"</span></span><textarea name="goal" rows="2" placeholder="e.g. Every Monday at 9:00 on work, with Sonnet: list the new items on example.com" required></textarea></label>
  <div class="askplan wide" hidden aria-live="polite"></div>
  ${p?`<input type="hidden" name="identity" value="${esc(p)}">`:`<label class="f" title="The browser and signed-in accounts the task works with"><span>Profile</span><select name="identity" required>
    <option value="">Choose…</option><option value="ephemere" ${store.get("task-profile","")==="ephemere"?"selected":""}>Ephemeral (no account, blank browser)</option>${names.map(n=>`<option value="${esc(n)}" ${n===store.get("task-profile","")?"selected":""}>${esc(n)}</option>`).join("")}</select></label>`}
  <label class="f engf"><span>Run with</span><select name="launch" title="The PC starts a run on the task with this model within seconds. &quot;Don't run&quot;: the task waits for the terminal">${engineOptions(saved,true)}</select></label>
  <label class="f depthf"><span>Level</span><select name="depth" title="${depthTitle}">${depthOptions("normal")}</select></label>
  <label class="f whenf"><span>When</span><select name="when" title="Now: the task is created right away. At a date, or repeating: the PC creates it by itself at the set time (this PC's time)">
    <option value="now">Now</option><option value="at">At a date</option><option value="cron">Repeating</option></select></label>
  <label class="f omodelf" ${isPick?"":"hidden"}><span>${prov==="oc"?"Opencode":"OpenRouter"} model that does the task</span>${pickerHtml(prov,prov,omodel)}</label>
  <label class="f atf" hidden><span>Date and time</span><input type="datetime-local" name="at"></label>
  <div class="cronf wide" hidden><label class="f"><span>Repeat</span><select name="preset" title="Pick a preset, then adjust the expression if needed">${CRON_PRESETS.map(([c,l])=>`<option value="${esc(c)}">${esc(l)}</option>`).join("")}<option value="">Custom…</option></select></label>
    <label class="f"><span>Expression <a href="https://crontab.guru/" target="_blank" rel="noopener" class="opt">help</a></span><input type="text" name="cron" value="${esc(CRON_PRESETS[0][0])}" maxlength="60" spellcheck="false" placeholder="minute hour day month weekday" title="5 fields: minute hour day-of-month month day-of-week. E.g. 0 9 * * 1-5 = Monday to Friday at 9:00"></label></div>
  <details class="opts wide" ${store.get("task-opts","")==="1"?"open":""}><summary>Options</summary><div class="optg">
    <label class="f"><span>Who picks the clicks</span><select name="decision" title="${decisionTitle}">${decisionOptions(savedDec)}</select></label>
    <label class="f"><span>Internet exit</span><select name="egress" title="${egressTitle}">${EGRESS.map(([k,l])=>`<option value="${k}">${l}</option>`).join("")}</select></label>
    <label class="f sitesf"><span>Allowed sites <span class="opt">optional</span></span><input type="text" name="sites" placeholder="empty: free search · e.g. example.com" maxlength="200" title="Filled in: the task only visits these sites, its terminal included, even when run with a model. Empty: free search, on any site" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false" autocomplete="off"></label>
    ${HAS_DEC_OR?`<label class="f decmodelf" ${isDecPick?"":"hidden"}><span>Model that picks the clicks</span>${pickerHtml("dec","or",decModel)}</label>`:""}
    <div class="chks"><label class="chk" title="The task runs in the profile's own browser instead of a copy: you can watch what it does live, but only one task at a time on this profile"><input type="checkbox" name="shared"> In the profile's own browser</label>
    <label class="chk" title="No phone notification for this task; it is hidden by &quot;Hide tests&quot;"><input type="checkbox" name="quiet"> Test, no notification</label>
    ${mineBox('name="mine"')}</div></div></details>
  <div class="foot"><span class="hint">Ctrl+Enter adds the task</span><span class="sp"></span><button class="btn" type="button" data-ask title="The PC reads your sentence (profile, when, model, sites…) and shows what it understood before creating anything">Understand my sentence</button><button class="btn pri">Add task</button></div></form>`};
/* ---- une tâche dite en une phrase (orchestrator.py) : le PC la lit avec le modèle des Réglages, la page montre ce
   qu'il a compris ; rien n'est créé avant « Créer » ---- */
const localInput=ts=>{const d=new Date(ts*1000);d.setMinutes(d.getMinutes()-d.getTimezoneOffset());return d.toISOString().slice(0,16)};
const askItem=(it,n)=>{const who=it.identity==="ephemere"?"Ephemeral (no profile)":it.identity;
  const extra=[...(it.sites.length?["sites: "+it.sites.join(", ")]:[]),...(it.egress!=="auto"?["exit: "+EGRESS_FR[it.egress]]:[]),...(it.depth&&it.depth!=="normal"?["level: "+DEPTH_FR[it.depth]]:[]),
    ...(it.shared?["profile's own browser"]:[]),...(it.quiet?["test, no notification"]:[]),...(it.decision?["clicks: "+decLabel(it.decision)]:[])];
  return`<div class="aitem">${n?`<span class="anum">${n}</span>`:""}<div class="abody"><div class="ag">${it.goal?esc(it.goal):'<span class="miss">goal to write</span>'}</div>
    <div class="am"><span class="${who?"":"miss"}">${who?esc(who):"profile to choose"}</span><span>${esc(it.when)}</span><span>${it.launch?esc(it.launch_label):"don't run"}</span>${extra.map(x=>`<span>${esc(x)}</span>`).join("")}</div>
    ${it.notes.map(x=>`<div class="awarn">${esc(x)}</div>`).join("")}</div></div>`};
/* « Nouvelle tâche » : toujours une modale (profil imposé depuis une carte, sinon la liste des profils) ; elle se ferme
   sur Échap, sur « Fermer » ou sur le fond, et une fois la tâche ajoutée. Le brouillon n'est gardé que tant qu'elle est ouverte. */
export function newTaskModal({profile="",names=[],refresh=()=>{},created}){
  if(document.querySelector("dialog.ntmodal"))return;
  const d=document.createElement("dialog");d.className="ntmodal";
  d.innerHTML=`<div class="head"><h3>New task${profile?` <span class="n">${esc(profile)}</span>`:""}</h3><button class="btn ghost" type="button" data-close aria-label="Close">Close</button></div>
    <div class="ntbody">${newTaskForm(profile,names)}</div>`;
  document.body.append(d);
  bindNewTask(d,refresh,id=>{d.close();created&&created(id)});
  d.querySelector("[data-close]").onclick=()=>d.close();
  d.addEventListener("click",e=>{if(e.target===d)d.close()});   /* un clic sur le fond ferme */
  d.addEventListener("close",()=>{ui.typing=false;d.remove()});
  d.showModal();
  const g=d.querySelector("[name=goal]");if(g)g.focus()}
export function bindNewTask(el,refresh,created){   /* created(id) : la tâche a été créée ; chaque formulaire de el (onglet, carte) */
  el.querySelectorAll("form.new.task").forEach(f=>bindTaskForm(f,refresh,created))}
function bindTaskForm(f,refresh,created){
  if(f._bound)return;f._bound=true;   /* un formulaire gardé d'une carte redessinée (patch, data-keep) l'est déjà */
  f.addEventListener("input",()=>ui.typing=true);f.addEventListener("focusin",()=>ui.typing=true);   /* le curseur dans le formulaire : le rafraîchissement automatique l'épargne */
  f.addEventListener("focusout",()=>setTimeout(()=>{if(!f.contains(document.activeElement))ui.typing=false}));
  /* l'objectif tient sur plusieurs lignes : la zone grandit avec le texte, Ctrl+Entrée (ou Cmd) envoie */
  const grow=()=>{f.goal.style.height="auto";f.goal.style.height=Math.min(360,Math.max(44,f.goal.scrollHeight))+"px"};
  f.goal.addEventListener("input",grow);
  f.goal.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();f.requestSubmit()}});
  const when=()=>{const w=f.when.value;f.querySelector(".atf").hidden=w!=="at";f.querySelector(".cronf").hidden=w!=="cron";
    f.querySelector("button.pri").textContent=w==="now"?"Add task":"Schedule task";f.querySelector(".hint").hidden=w!=="now"};
  f.when.onchange=when;f.preset.onchange=()=>{if(f.preset.value){f.cron.value=f.preset.value}else{f.cron.value="";f.cron.focus()}};
  /* « Mon Claude » n'existe que pour les modèles Anthropic : la case suit le modèle choisi */
  const syncMine=()=>{const l=f.mine&&f.mine.closest("label.chk");if(l)l.style.display=MINE[f.launch.value]?"":"none"};
  /* provider OpenRouter / Opencode : le picker (recherche + modèles + pin) suit le provider choisi.
     (Le label se cache ; le span.opick porte data-ns/data-prov et le select.) */
  const syncModel=()=>{const v=f.launch.value,lbl=f.querySelector(".omodelf"),box=lbl&&lbl.querySelector("span.opick");
    if(!lbl||!box){syncMine();return}
    const isPick=v===OR_CHOOSE||v===OC_CHOOSE;lbl.hidden=!isPick;
    if(isPick){const prov=v===OC_CHOOSE?"oc":"or";box.dataset.ns=prov;box.dataset.prov=prov;
      lbl.querySelector(":scope > span").textContent=`${prov==="oc"?"Opencode":"OpenRouter"} model that does the task`;
      const sel=box.querySelector("select.omodel");
      fillPicker(box,sel&&sel.value||store.get(prov==="oc"?"launch-omodel-oc":"launch-omodel-or",""))}
    syncMine()};
  f.launch.addEventListener("change",syncModel);
  /* « Décision » OpenRouter : même picker, espace « dec » */
  const syncDec=()=>{const ds=f.decision,lbl=f.querySelector(".decmodelf"),box=lbl&&lbl.querySelector("span.opick");
    if(!ds||!lbl||!box)return;
    const isPick=ds.value===DEC_CHOOSE;lbl.hidden=!isPick;
    if(isPick){const sel=box.querySelector("select.omodel");
      fillPicker(box,sel&&sel.value||store.get("decision-omodel",""))}};
  if(f.decision)f.decision.addEventListener("change",syncDec);
  f.querySelectorAll("span.opick").forEach(b=>{bindPicker(b);syncPickerBox(b)});
  syncModel();syncDec();
  f.cron.addEventListener("input",()=>{f.preset.value=[...f.preset.options].some(o=>o.value===f.cron.value)?f.cron.value:""});
  const opts=f.querySelector("details.opts");if(opts)opts.ontoggle=()=>store.set("task-opts",opts.open?"1":"");
  /* « Comprendre la phrase » : la demande part au PC, la page suit sa lecture (1 à 15 s selon le harness des Réglages) */
  const plan=f.querySelector(".askplan");let askId=0;
  const fillFrom=it=>{f.goal.value=it.goal;grow();
    const id=f.querySelector("[name=identity]");if(id&&id.tagName==="SELECT"&&[...id.options].some(o=>o.value===it.identity))id.value=it.identity;
    const L=it.launch||"";
    if(!L||[...f.launch.options].some(o=>o.value===L)){f.launch.value=L;syncModel()}
    else if(isDyn(L)){f.launch.value=isOC(L)?OC_CHOOSE:OR_CHOOSE;syncModel();const b=f.querySelector(".omodelf span.opick");if(b)fillPicker(b,L)}
    if(it.cron){f.when.value="cron";f.cron.value=it.cron;f.preset.value=[...f.preset.options].some(o=>o.value===it.cron)?it.cron:""}
    else if(it.run_at){f.when.value="at";f.at.value=localInput(it.run_at)}else f.when.value="now";
    when();
    f.depth.value=it.depth||"normal";f.egress.value=it.egress||"auto";f.sites.value=(it.sites||[]).join(", ");f.shared.checked=!!it.shared;f.quiet.checked=!!it.quiet;
    if(f.decision){const D=it.decision||"";if([...f.decision.options].some(o=>o.value===D))f.decision.value=D;
      else if(isOR(D)){f.decision.value=DEC_CHOOSE;syncDec();const b=f.querySelector(".decmodelf span.opick");if(b)fillPicker(b,D)}syncDec()}
    if(opts&&(it.egress!=="auto"||(it.sites||[]).length||it.shared||it.quiet||it.decision))opts.open=true};
  const drawAsk=a=>{plan.hidden=false;const bar=(...b)=>`<div class="abar">${b.join("")}</div>`;
    if(["demandee","en_cours"].includes(a.status)){plan.innerHTML=`<div class="aload"><span class="spin" aria-hidden="true"></span>The PC is reading your sentence…</div>`
      +bar(`<button class="btn ghost" type="button" data-aa="cancel">Cancel</button>`);return}
    if(a.status==="erreur"){plan.innerHTML=`<div class="ahead bad">Not understood: ${esc(a.message)}</div>`
      +bar(`<button class="btn ghost" type="button" data-aa="close">Close</button>`,`<button class="btn" type="button" data-aa="retry">Retry</button>`);return}
    if(a.status!=="prete"){plan.hidden=true;return}
    const items=a.plan.items,one=items.length===1,ok=!items.some(it=>it.missing.length),p=a.plan;
    const go=!one?`Create the ${items.length} tasks`:items[0].cron||items[0].run_at?"Schedule":items[0].launch?"Create and run":"Create without running";
    plan.innerHTML=`<div class="ahead">I understood ${one?"this task":`${items.length} tasks`}<span class="note">read by ${esc(p.engine)} in ${((p.ms||0)/1000).toFixed(1)} s${typeof p.cost==="number"?` · $${p.cost.toFixed(4)}`:""}</span></div>`
      +items.map((it,i)=>askItem(it,one?0:i+1)).join("")+(p.note?`<div class="anote">${esc(p.note)}</div>`:"")+(a.message?`<div class="awarn">${esc(a.message)}</div>`:"")
      +`<div class="afix" hidden><input type="text" maxlength="1000" placeholder="What is wrong, e.g. &quot;on the pro profile&quot;, &quot;every day at 7:00 instead&quot;" aria-label="Correction"><button class="btn" type="button" data-aa="fix">Read again</button></div>`
      +bar(`<button class="btn ghost" type="button" data-aa="close">Close</button>`,`<button class="btn" type="button" data-aa="correct">Correct</button>`,
        one?`<button class="btn" type="button" data-aa="fill">${ok?"Adjust in the form":"Complete in the form"}</button>`:"",
        ok?`<button class="btn pri" type="button" data-aa="create">${go}</button>`:"")};
  const follow=async id=>{askId=id;const t0=Date.now();
    while(askId===id&&Date.now()-t0<150000){const a=await get(`/api/asks/${id}`);if(askId!==id)return;drawAsk(a);
      if(!["demandee","en_cours"].includes(a.status))return a;await new Promise(r=>setTimeout(r,600))}
    if(askId===id){plan.innerHTML=`<div class="ahead bad">The PC is not answering: is the machine running? (see the "Machine" banner)</div>`}};
  const send=async(text,parent)=>{const identity=f.querySelector('[name=identity]'),omSel=f.querySelector(".omodelf select.omodel");
    const{id}=await api("POST","/api/asks",parent?{text,parent}:{text,identity:identity?identity.value:"",launch:resolveEngine(f.launch.value,omSel&&omSel.value)||"",quiet:f.quiet.checked,depth:f.depth.value!=="normal"?f.depth.value:""});
    drawAsk({status:"demandee"});await follow(id)};
  f.querySelector("[data-ask]").onclick=async()=>{const t=f.goal.value.trim();if(!t){f.goal.focus();return say("Write your sentence first")}
    try{say("");await send(t)}catch(x){say(x.message)}};
  plan.addEventListener("click",async e=>{const b=e.target.closest("[data-aa]");if(!b)return;const a=b.dataset.aa,id=askId;
    try{
      if(a==="cancel"||a==="close"){askId=0;plan.hidden=true;plan.innerHTML="";if(id)api("POST",`/api/asks/${id}/cancel`).catch(()=>{});return}
      if(a==="retry"){await send(f.goal.value.trim());return}
      if(a==="correct"){const x=plan.querySelector(".afix");x.hidden=false;x.querySelector("input").focus();return}
      if(a==="fix"){const v=plan.querySelector(".afix input").value.trim();if(!v)return;await send(v,id);return}
      const r=await get(`/api/asks/${id}`);
      if(a==="fill"){fillFrom(r.plan.items[0]);askId=0;plan.hidden=true;plan.innerHTML="";api("POST",`/api/asks/${id}/cancel`).catch(()=>{});
        toast("Form filled in: check it, then \"Add task\"","ok");return}
      if(a==="create"){b.disabled=true;const c=await api("POST",`/api/asks/${id}/create`);askId=0;plan.hidden=true;
        const it=r.plan.items[0];if(it.identity&&identity0())store.set("task-profile",it.identity);
        ui.typing=false;f.goal.value="";f.goal.style.height="";toast(c.message,"ok");
        const t=c.created.find(x=>x.kind==="task");document.dispatchEvent(new Event("schedules"));
        if(t){created&&created(t.id)}else{const d=f.closest("dialog");if(d)d.close();location.hash="#tasks"}
        refresh()}}catch(x){b.disabled=false;say(x.message)}});
  plan.addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.matches(".afix input")){e.preventDefault();plan.querySelector('[data-aa="fix"]').click()}});
  const identity0=()=>{const i=f.querySelector('[name=identity]');return i&&i.tagName==="SELECT"};
  f.onsubmit=async e=>{e.preventDefault();
    try{say("");
      const identity=f.querySelector('[name=identity]');   /* la liste des profils, ou le profil imposé (caché) */
      const omSel=f.querySelector(".omodelf select.omodel"),decSel=f.querySelector(".decmodelf select.omodel");
      const picked=resolveEngine(f.launch.value,omSel&&omSel.value);
      if((f.launch.value===OR_CHOOSE||f.launch.value===OC_CHOOSE)&&!picked)throw new Error("Choose a model");
      const decPicked=f.decision?resolveDecision(f.decision.value,decSel&&decSel.value):"";
      if(f.decision&&f.decision.value===DEC_CHOOSE&&!decPicked)throw new Error("Choose a model to pick the clicks");
      const body={created_by:"backoffice",identity:(identity?identity.value:"").trim(),goal:f.goal.value.trim(),shared:f.shared.checked,launch:withMine(picked,f.mine&&f.mine.checked),quiet:f.quiet.checked,egress:f.egress.value,depth:f.depth.value,decision:decPicked,
        sites:(f.sites.value||"").split(/[,\s]+/).filter(Boolean)};
      const w=f.when.value;
      if(w!=="now"){   /* planifiée : le PC crée la tâche à l'heure dite (schedule.py) */
        if(w==="at"){if(!f.at.value)throw new Error("Choose the date and time");body.run_at=new Date(f.at.value).getTime()/1000}
        else body.cron=f.cron.value.trim();
        const r=await api("POST","/api/schedules",body);
        rememberEngine(picked||f.launch.value);if(picked)store.set(picked.startsWith("opencode/")?"launch-omodel-oc":"launch-omodel-or",picked);if(identity.tagName==="SELECT")store.set("task-profile",identity.value);
        ui.typing=false;f.goal.value="";f.goal.style.height="";f.when.value="now";when();
        toast(`Schedule #${r.id} added`,"ok");location.hash="#tasks";refresh();document.dispatchEvent(new Event("schedules"));return}
      const{id}=await api("POST","/api/tasks",body);
      rememberEngine(picked||f.launch.value);if(picked&&isDyn(picked))store.set(picked.startsWith("opencode/")?"launch-omodel-oc":"launch-omodel-or",picked);
      if(f.decision){store.set("decision-pick",decPicked||(f.decision.value===DEC_CHOOSE?"":f.decision.value));if(isOR(decPicked))store.set("decision-omodel",decPicked)}   /* « lancer avec », « décision » et le profil : retenus pour la prochaine tâche */
      if(identity.tagName==="SELECT")store.set("task-profile",identity.value);
      ui.typing=false;f.goal.value="";f.goal.style.height="";f.sites.value="";f.shared.checked=false;f.mine.checked=false;f.egress.value="auto";
      toast(`Task #${id} added`,"ok");
      created&&created(id);refresh()}catch(x){say(x.message)}}}

/* ---- tâches planifiées : la liste au-dessus des tâches (schedule.py) ---- */
const when=t=>t?new Date(t*1000).toLocaleString("en-GB",{weekday:"short",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).replace(/,/g,""):"";   /* « Sat 21 Nov 14:30 » */
export function scheduleRow(s){
  const eng=s.engine?engineLabel(s.engine):"waits for the terminal";
  const nxt=s.enabled?(s.next_run?`next: <b>${when(s.next_run)}</b>`:"working it out…"):(s.cron?"paused":"finished");
  return`<div class="sched ${s.enabled?"":"off"}" data-sid="${s.id}">
    <div class="sg"><b class="clampg">${esc(s.goal)}</b><div class="sm">${esc(s.when)} · ${esc(pname(s.identity))} · ${esc(eng)}${s.depth&&s.depth!=="normal"?` · level ${DEPTH_FR[s.depth]}`:""}</div>
      <div class="sm">${nxt}${s.last_task?` · last: <a href="#tasks/${s.last_task}">#${s.last_task}</a> ${agoText(s.last_run)}`:""}${s.runs?` · ${plural(s.runs,"run")}`:""}</div>
      ${s.message?`<div class="sm warn">${esc(s.message)}</div>`:""}</div>
    <div class="sa"><button class="btn" data-sa="run" title="Creates the task now, without changing the schedule">Run now</button>
      ${s.enabled?`<button class="btn" data-sa="pause">Pause</button>`:`<button class="btn" data-sa="resume">${s.cron?"Resume":"Turn back on"}</button>`}
      <button class="btn" data-sa="rm" title="Delete the schedule (tasks already created stay)">Delete</button></div></div>`}
export function bindSchedules(el,refresh){
  el.onclick=async e=>{const b=e.target.closest("[data-sa]");if(!b)return;const id=+b.closest("[data-sid]").dataset.sid,a=b.dataset.sa;
    try{
      if(a==="rm"){if(!await confirmAsk(`Delete schedule #${id}?`,"It will no longer create tasks. Tasks already created stay.","Delete","bad"))return;await api("DELETE",`/api/schedules/${id}`)}
      else if(a==="run"){await api("POST",`/api/schedules/${id}/run`);toast("Task created in a few seconds","ok")}
      else await api("PATCH",`/api/schedules/${id}`,{enabled:a==="resume"});
      refresh()}catch(x){toast(x.message)}}}

/* ---- ce qu'une tâche rend : un texte en Markdown (tasks.result) et des données typées (tasks.output, outputs.py) ---- */
/* Markdown sûr : tout est échappé d'abord, seuls titres, listes, tableaux, citations, code, gras, italique et liens
   http(s) deviennent du HTML. Un ancien résultat en texte brut s'affiche à l'identique. */
const mdInline=s=>{const keep=[],put=h=>{keep.push(h);return`\u0000${keep.length-1}\u0000`};   /* code et liens mis de côté : le gras et l'italique n'y touchent pas */
  s=s.replace(/`([^`]+)`/g,(_,c)=>put(`<code>${c}</code>`))
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,(_,t,u)=>put(`<a href="${u}" target="_blank" rel="noopener">${t}</a>`))
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g,(_,b,u)=>b+put(`<a href="${u}" target="_blank" rel="noopener">${u.replace(/^https?:\/\/(www\.)?/,"").slice(0,60)}</a>`))
    .replace(/\*\*([^*]+)\*\*/g,"<b>$1</b>").replace(/(^|[^\w*])\*([^*\s][^*]*)\*/g,"$1<i>$2</i>").replace(/(^|\W)_([^_\s][^_]*)_(?=\W|$)/g,"$1<i>$2</i>");
  return s.replace(/\u0000(\d+)\u0000/g,(_,i)=>keep[i])};
export function md(text){
  const L=esc(String(text||"").replace(/\r/g,"")).split("\n"),out=[];let i=0;
  const cells=l=>l.trim().replace(/^\||\|$/g,"").split("|").map(c=>c.trim());
  while(i<L.length){const l=L[i];
    if(/^```/.test(l)){const b=[];i++;while(i<L.length&&!/^```/.test(L[i]))b.push(L[i++]);i++;out.push(`<pre><code>${b.join("\n")}</code></pre>`);continue}
    if(/^#{1,4}\s/.test(l)){const n=l.match(/^#+/)[0].length;out.push(`<h${n+2}>${mdInline(l.replace(/^#+\s*/,""))}</h${n+2}>`);i++;continue}
    if(/^\s*(---|\*\*\*)\s*$/.test(l)){out.push("<hr>");i++;continue}
    if(/^\s*\|/.test(l)&&i+1<L.length&&/^\s*\|?\s*:?-{2,}/.test(L[i+1])){const h=cells(l);i+=2;const rows=[];
      while(i<L.length&&/^\s*\|/.test(L[i]))rows.push(cells(L[i++]));
      out.push(`<div class="tw"><table><thead><tr>${h.map(c=>`<th>${mdInline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td class="${/^[-+]?[\d\s.,]+\s?[€$%]?$/.test(c)?"num":""}">${mdInline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);continue}
    if(/^\s*([-*+]|\d+[.)])\s/.test(l)){const ol=/^\s*\d/.test(l),it=[];
      while(i<L.length&&/^\s*([-*+]|\d+[.)])\s/.test(L[i])){let x=L[i++].replace(/^\s*([-*+]|\d+[.)])\s/,"");
        while(i<L.length&&/^\s{2,}\S/.test(L[i])&&!/^\s*([-*+]|\d+[.)])\s/.test(L[i]))x+=" "+L[i++].trim();it.push(`<li>${mdInline(x)}</li>`)}
      out.push(ol?`<ol>${it.join("")}</ol>`:`<ul>${it.join("")}</ul>`);continue}
    if(/^&gt;\s?/.test(l)){const b=[];while(i<L.length&&/^&gt;\s?/.test(L[i]))b.push(L[i++].replace(/^&gt;\s?/,""));out.push(`<blockquote>${mdInline(b.join("<br>"))}</blockquote>`);continue}
    if(!l.trim()){i++;continue}
    const p=[];while(i<L.length&&L[i].trim()&&!/^(#{1,4}\s|```|\s*([-*+]|\d+[.)])\s|&gt;|\s*\|)/.test(L[i]))p.push(L[i++]);
    if(!p.length)p.push(L[i++]);
    out.push(`<p>${mdInline(p.join("<br>"))}</p>`)}
  return out.join("")}
/* un texte en Markdown sur une ligne, sans ses marques (la chronologie) */
const flat=t=>String(t||"").replace(/^#+\s*/gm,"").replace(/^\s*\|?[-:| ]+\|?\s*$/gm,"").replace(/[*`]/g,"").replace(/\[([^\]]+)\]\([^)]+\)/g,"$1").replace(/\s*\|\s*/g," · ").replace(/\s*\n+\s*/g," · ").replace(/^ · | · $/g,"");
/* la première ligne utile d'un résultat, sans Markdown : l'aperçu dans la ligne de la tâche */
export const mdLine=t=>{const ls=String(t||"").split("\n").filter(l=>l.trim()&&!/^\s*\|?[-:| ]+$/.test(l)&&!/^```/.test(l));
  const l=ls.find(l=>!/^#/.test(l))||ls[0]||"";   /* la première phrase plutôt que le titre d'un rapport */
  return l.replace(/^[#>\-*+\s|]+|[*`]/g,"").replace(/\[([^\]]+)\]\([^)]+\)/g,"$1").replace(/\s*\|\s*/g," · ").trim()};
/* un rapport : un texte en Markdown avec au moins un titre, un tableau ou une liste, sur plusieurs lignes */
export const isReport=t=>!!t&&t.includes("\n")&&/^(#{1,4}\s|\s*\|.*\||\s*([-*+]|\d+[.)])\s)/m.test(t);
export const OUT={value:"value",list:"list",record:"record",files:"files",action:"action",verdict:"verdict"};
const IMG=/\.(png|jpe?g|webp|gif|avif)(\?|#|$)/i;
const fmt=(v,dec)=>v===null||v===undefined||v===""?"":typeof v==="number"?v.toLocaleString("en-GB",dec==null?{}:{minimumFractionDigits:dec,maximumFractionDigits:dec}):typeof v==="boolean"?(v?"yes":"no"):String(v);
/* les décimales d'une colonne de nombres : autant que la valeur qui en a le plus (56.50 sous 47.82, pas 56.5) */
const decimals=vals=>Math.min(4,Math.max(0,...vals.filter(v=>typeof v==="number").map(v=>(String(v).split(".")[1]||"").length)));
const host=u=>{try{return new URL(u).hostname.replace(/^www\./,"")}catch(e){return u}};
const ext=(u,txt)=>`<a href="${esc(u)}" target="_blank" rel="noopener">${txt??esc(host(u))}</a>`;
const fileUrl=(id,f)=>`/api/files/${id}/${encodeURIComponent(f)}`;
/* l'état d'affichage d'une liste (tri, recherche, tout afficher) survit au rafraîchissement automatique */
const listState=new Map();
const LIST_PAGE=50;
function listView(id,o){const st=listState.get(id)||{sort:null,dir:1,q:"",all:false};listState.set(id,st);
  if(!(o.items||[]).length)return`<div class="note">No rows: nothing found.</div>`;
  const cols=o.columns||[],img=o.items.some(r=>r.image),link=o.items.some(r=>r.url);
  let rows=o.items.map((r,n)=>({r,n}));
  if(st.q)rows=rows.filter(({r})=>Object.values(r).join(" ").toLowerCase().includes(st.q));
  if(st.sort){const k=st.sort;rows.sort((a,b)=>{const x=a.r[k],y=b.r[k];
    if(x==null||x==="")return 1;if(y==null||y==="")return -1;
    return(typeof x==="number"&&typeof y==="number"?x-y:String(x).localeCompare(String(y),"en",{numeric:true}))*st.dir})}
  const shown=st.all?rows:rows.slice(0,LIST_PAGE);
  const num=k=>o.items.every(r=>r[k]==null||typeof r[k]==="number");
  const dec=Object.fromEntries(cols.map(c=>[c,decimals(o.items.map(r=>r[c]))]));
  return`<div class="o-list" data-list="${id}"><div class="o-bar">${o.items.length>8?`<input type="search" data-lq placeholder="Search the ${o.items.length} rows" value="${esc(st.q)}" aria-label="Search the list">`:""}
    <span class="cnt">${rows.length===o.items.length?plural(o.items.length,"row"):`${rows.length} of ${o.items.length}`}</span>
    <button class="btn mini" data-csv="${id}" title="All rows, for a spreadsheet">${IC.dl}CSV</button></div>
    <div class="tw"><table><thead><tr>${img?"<th></th>":""}${cols.map(c=>`<th class="${num(c)?"num":""}"><button data-sort="${esc(c)}" title="Sort">${esc(c)}${st.sort===c?(st.dir>0?" ↑":" ↓"):""}</button></th>`).join("")}${link?"<th></th>":""}</tr></thead>
    <tbody>${shown.map(({r})=>`<tr>${img?`<td class="im">${r.image?`<a href="${esc(r.image)}" target="_blank" rel="noopener"><img loading="lazy" referrerpolicy="no-referrer" alt="" src="${esc(r.image)}"></a>`:""}</td>`:""}${cols.map(c=>`<td class="${typeof r[c]==="number"?"num":""}">${esc(fmt(r[c],dec[c]))}</td>`).join("")}${link?`<td>${r.url?ext(r.url,"open"):""}</td>`:""}</tr>`).join("")}</tbody></table></div>
    ${rows.length>shown.length?`<button class="btn mini ghost" data-lall>Show ${plural(rows.length-shown.length,"more row")}</button>`:""}</div>`}
/* pour un tableur français : « ; » entre les champs, virgule décimale, et une cellule qui commencerait par = + - @
   (texte venu d'un site) ne devient jamais une formule */
function csv(o){const cols=[...(o.columns||[]),...(o.items.some(r=>r.url)?["url"]:[]),...(o.items.some(r=>r.image)?["image"]:[])];
  const q=x=>{let v=x==null?"":typeof x==="number"?String(x).replace(".",","):String(x);if(typeof x!=="number"&&/^[=+\-@\t\r]/.test(v))v="'"+v;
    return/[;"\n\r]/.test(v)?`"${v.replace(/"/g,'""')}"`:v};
  return"﻿"+[cols.map(q).join(";"),...o.items.map(r=>cols.map(c=>q(r[c])).join(";"))].join("\r\n")}
/* une vue par type ; les éléments communs (ce qui manque, les sources) en dessous */
export function outputView(id,o){if(!o||!OUT[o.kind])return"";let body="";
  if(o.kind==="value")body=`<div class="o-value"><b>${esc(fmt(o.value))}</b>${o.unit?`<span>${esc(o.unit)}</span>`:""}${o.label?`<small>${esc(o.label)}</small>`:""}${o.url?`<small>${ext(o.url)}</small>`:""}</div>`;
  else if(o.kind==="list")body=listView(id,o);
  else if(o.kind==="record")body=`<div class="o-record">${o.image?`<a href="${esc(o.image)}" target="_blank" rel="noopener"><img loading="lazy" referrerpolicy="no-referrer" alt="" src="${esc(o.image)}"></a>`:""}
    <dl>${Object.entries(o.fields).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(fmt(v))}</dd>`).join("")}${o.url?`<dt>page</dt><dd>${ext(o.url,esc(o.url))}</dd>`:""}</dl></div>`;
  else if(o.kind==="files"){const src=it=>it.file?fileUrl(id,it.file):it.url,isImg=it=>IMG.test(it.file||it.url);
    const im=o.items.filter(isImg),docs=o.items.filter(it=>!isImg(it));
    body=`${im.length?`<div class="o-gal">${im.map(it=>`<figure><a href="${esc(src(it))}" target="_blank" rel="noopener"><img loading="lazy" referrerpolicy="no-referrer" alt="${esc(it.name||"")}" src="${esc(src(it))}"></a>
      <figcaption>${esc(it.name||it.note||"")}${it.source?` · ${ext(it.source)}`:""}</figcaption></figure>`).join("")}</div>`:""}
      ${docs.length?`<ul class="o-docs">${docs.map(it=>`<li><a href="${esc(src(it))}" target="_blank" rel="noopener" ${it.file?"download":""}>${IC.dl}${esc(it.name||it.file||host(it.url))}</a>${it.note?` <span class="note">${esc(it.note)}</span>`:""}${it.source?` · ${ext(it.source)}`:""}</li>`).join("")}</ul>`:""}`}
  else if(o.kind==="action")body=`<div class="o-action"><div><span class="pill termine">${esc(o.done)}</span>${o.ref?` <span class="note">ref. ${esc(o.ref)}</span>`:""}</div>
    ${o.url?`<a class="btn pri" href="${esc(o.url)}" target="_blank" rel="noopener">${IC.open}Open page</a>`:""}
    ${o.file?`<a href="${esc(fileUrl(id,o.file))}" target="_blank" rel="noopener"><img loading="lazy" alt="proof" src="${esc(fileUrl(id,o.file))}"></a>`:""}</div>`;
  else if(o.kind==="verdict")body=`<div class="o-verdict"><b>${esc(o.answer)}</b>${o.confidence?` <span class="pill a_verifier">confidence ${esc(o.confidence)}</span>`:""}
    ${(o.reasons||[]).length?`<ul>${o.reasons.map(r=>`<li>${esc(r)}</li>`).join("")}</ul>`:""}</div>`;
  return`${body}${o.missing?`<div class="o-missing"><b>Not done</b> ${esc(o.missing)}</div>`:""}
    ${(o.sources||[]).length?`<details class="o-src"><summary>${plural(o.sources.length,"source")} read</summary><ul>${o.sources.map(u=>`<li>${ext(u,esc(u))}</li>`).join("")}</ul></details>`:""}`}
/* les fichiers de la tâche (admin image, --attach) que les données typées ne montrent pas déjà : une image s'ouvre
   en grand ou se télécharge, un document se télécharge */
function filesView(id,files,o,blocked){const used=new Set([o&&o.file,...((o&&o.items)||[]).map(it=>it.file)]);
  const fs=(files||[]).filter(f=>!used.has(f)),bad=(blocked||[]).filter(f=>!used.has(f));
  if(!fs.length&&!bad.length)return"";const im=fs.filter(f=>IMG.test(f)),docs=fs.filter(f=>!IMG.test(f));
  return`<div class="o-files"><b>Task files</b>${bad.length?`<p class="note">${bad.map(esc).join(", ")} - this container cannot read them (the label of the file). On the machine: chcon --reference data/files data/files/<task>/<file></p>`:""}${im.length?`<div class="o-gal">${im.map(f=>`<figure><a href="${esc(fileUrl(id,f))}" target="_blank" rel="noopener"><img loading="lazy" alt="${esc(f)}" src="${esc(fileUrl(id,f))}"></a>
    <figcaption><a href="${esc(fileUrl(id,f))}" download="${esc(f)}" title="Download">${IC.dl}${esc(f)}</a></figcaption></figure>`).join("")}</div>`:""}
    ${docs.length?`<ul class="o-docs">${docs.map(f=>`<li><a href="${esc(fileUrl(id,f))}" download="${esc(f)}">${IC.dl}${esc(f)}</a></li>`).join("")}</ul>`:""}</div>`}
/* une consigne de plus sur une tâche, quel que soit son statut : le PC relance Claude dans la session de la tâche
   (service.request_followup) ; le texte en cours de saisie est gardé au redessin (data-keep), la note suit l'état */
function followForm(t){const busy=t.launch==="en_cours",back=!!(t.needs_human&&t.human&&t.human.back);   /* une tâche qui attend : « Renvoyer à l'IA » (human.send_back, elle repasse en cours) */
  const saved=t.launch_engine||store.get("launch-engine","")||DEF,main=mainOf(saved),cur=isDyn(saved)?saved:"";
  const prov=main===OC_CHOOSE?"oc":"or",ns=prov;
  return`<form class="follow" data-follow="${t.id}" ${back?'data-back="1"':""} onclick="event.stopPropagation()">
    ${back?`<div class="olbl">Hand back to the AI</div>`:""}
    <textarea name="text" data-keep="fu${t.id}" rows="2" maxlength="4000" placeholder="${esc(back?t.human.back_hint:"Add an instruction to this task")}" title="E.g. change the title, add an image: the run picks the task up with it" aria-label="${back?"Instruction for the AI":"New instruction"}"></textarea>
    <div class="fu-bar"><select class="eng" name="engine" data-keepval="fe${t.id}" aria-label="Model">${engineOptions(saved)}</select>
      ${pickerHtml(ns,prov,cur,`fo${t.id}`)}
      ${MINE[mainOf(saved)]?mineBox(`name="mine" data-keepval="fm${t.id}"`,!!BASE[t.launch_engine]):""}<button class="btn pri" type="submit">${back?"Hand back to the AI":"Send"}</button>
      <span class="note">${back?"the task goes back to running: the AI picks the page up where it left off":t.followup?"an instruction is already waiting, this one is added to it":busy?"a run is working on it: it will read this at the end of its turn":"resumes the task"+(["termine","echec","annulee"].includes(t.status)?", which will be reopened":"")}</span></div></form>`}
export function bindFollow(r,onSent){r.querySelectorAll("form[data-follow]").forEach(f=>{if(f._bound)return;f._bound=true;
  const syncMine=()=>{const l=f.mine&&f.mine.closest("label.chk");if(l)l.style.display=MINE[f.engine.value]?"":"none"};
  const syncModel=()=>{const v=f.engine.value,box=f.querySelector(".fu-bar span.opick");
    if(box){const isPick=v===OR_CHOOSE||v===OC_CHOOSE;box.hidden=!isPick;
      if(isPick){const prov=v===OC_CHOOSE?"oc":"or";box.dataset.ns=prov;box.dataset.prov=prov;
        const sel=box.querySelector("select.omodel");
        fillPicker(box,sel&&sel.value||store.get(prov==="oc"?"launch-omodel-oc":"launch-omodel-or",""))}}
    syncMine()};
  if(f.engine)f.engine.onchange=()=>{f.engine.dataset.touched=1;syncModel()};
  if(f.mine)f.mine.addEventListener("change",()=>{f.mine.dataset.touched=1});
  f.querySelectorAll("span.opick").forEach(b=>{bindPicker(b);syncPickerBox(b)});syncModel();
  f.onsubmit=async e=>{e.preventDefault();const id=+f.dataset.follow,b=f.querySelector("button[type=submit]"),ta=f.text,text=ta.value.trim();
    if(!text||sending.has(id))return;sending.add(id);b.disabled=true;   /* ta : le champ, même si la ligne est redessinée pendant l'envoi (data-keep le déplace) ; sending : un formulaire redessiné pendant l'envoi a un bouton actif, un second clic ne renvoie pas la consigne */
    try{say("");const omSel=f.querySelector(".fu-bar select.omodel");
      const picked=resolveEngine(f.engine.value,omSel&&omSel.value);
      if((f.engine.value===OR_CHOOSE||f.engine.value===OC_CHOOSE)&&!picked)throw new Error("Choose a model");
      const engine=withMine(picked,f.mine&&f.mine.checked);
      if(isDyn(engine))store.set(engine.startsWith("opencode/")?"launch-omodel-oc":"launch-omodel-or",engine);
      rememberEngine(engine);
      const back=!!f.dataset.back,r=await api("POST",`/api/tasks/${f.dataset.follow}/${back?"sendback":"followup"}`,{text,engine});ta.value="";
      if(back)toast(r.message||"The AI is taking the task back","ok");onSent&&onSent(+f.dataset.follow,engine,back)}
    catch(x){say(x.message)}finally{sending.delete(id);b.disabled=false}}})}
const sending=new Set();
/* le résultat d'une tâche dépliée : le texte tout de suite, les données typées une fois lues (cache par mise à jour) */
const prevOpen=new Set();
/* les résultats que la tâche a rendus avant le dernier : le plus récent d'abord (le texte entier est dans la chronologie) */
async function previous(id,el){const es=(await get(`/api/tasks/${id}/events`)).filter(e=>e.kind==="result"&&!/^\((proposé par le pilote|proposed by the pilot)\)/.test(e.message)).slice(0,-1).reverse();
  if(!el.isConnected)return;
  el.innerHTML=es.map(e=>`<div class="out"><div class="olbl">${esc(new Date(e.ts*1000).toLocaleString("en-GB",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).replace(/,/g,""))}</div><div class="md">${md(e.message.replace(/^\[[^\]]+\] /,""))}</div></div>`).join("")||'<div class="note">none</div>'}
const outCache=new Map(),srcOpen=new Set(),tlCount=new Map();let tlModal=null;
export async function taskOutput(t,el){
  const key=`${t.id}:${t.updated_at}`;let o=outCache.get(key);
  if(o===undefined){try{o=await get(`/api/tasks/${t.id}/output`);outCache.set(key,o)}catch(e){o=null}}   /* un échec n'est pas gardé : réessayé au rafraîchissement */
  if(!el.isConnected)return;el.innerHTML=outputView(t.id,o)+filesView(t.id,t.files,o,t.files_unreadable);
  const src=el.querySelector(".o-src");if(src){src.open=srcOpen.has(t.id);src.ontoggle=()=>src.open?srcOpen.add(t.id):srcOpen.delete(t.id)}   /* reste ouvert au rafraîchissement */
  el.querySelectorAll("[data-sort]").forEach(b=>b.onclick=()=>{const st=listState.get(t.id);const k=b.dataset.sort;
    st.dir=st.sort===k?-st.dir:1;st.sort=k;taskOutput(t,el)});
  const q=el.querySelector("[data-lq]");
  if(q)q.oninput=()=>{listState.get(t.id).q=q.value.trim().toLowerCase();const pos=q.selectionStart;taskOutput(t,el).then(()=>{const n=el.querySelector("[data-lq]");if(n){n.focus();n.setSelectionRange(pos,pos)}})};
  const all=el.querySelector("[data-lall]");if(all)all.onclick=()=>{listState.get(t.id).all=true;taskOutput(t,el)};
  const c=el.querySelector("[data-csv]");if(c)c.onclick=()=>{const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([csv(o)],{type:"text/csv"}));a.download=`task-${t.id}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}}

/* ---- tâches : filtres, lignes dépliables, chronologie ---- */
/* Claude Code lancé depuis ici (tasks.launch) avec un moteur (tasks.launch_engine, mêmes clés que launcher.ENGINES) :
   demandé, puis pris par le PC, puis fini */
/* the agent preselected: the one the host marks as default, else the first offered */
let DEF="";
export let ENGINES=[["sonnet","Claude Sonnet 5.5"],["haiku","Claude Haiku 5.5 (low effort)"],["local","Local model (the one that is loaded)"],["deepseek","DeepSeek V4.1 Flash (OpenRouter)"],["luna","GPT-6 Luna (OpenRouter)"]];
/* la case « mon Claude » : le même modèle Anthropic avec tout son environnement (skills, MCP, clés du ~/.bashrc) au lieu du
   run isolé (launcher.ENGINES, clés « <modèle>-moi », harness claude uniquement) ; elle se coche tâche par tâche, jamais retenue */
let MINE={sonnet:"sonnet-moi",haiku:"haiku-moi"},BASE={"sonnet-moi":"sonnet","haiku-moi":"haiku"};
const withMine=(engine,mine)=>mine&&MINE[engine]||engine,baseOf=k=>BASE[k]||k;
const rememberEngine=v=>store.set("launch-engine",v||DEF);
const mineTitle="Checked: Claude runs with your whole environment (your skills, your MCP servers, the keys in ~/.bashrc, your files), as in your terminal; a page it reads could influence it. Unchecked: the profile's isolated Claude (only bin/admin)";
const mineBox=(attrs,on)=>`<label class="chk" title="${mineTitle}" onclick="event.stopPropagation()"><input type="checkbox" ${attrs} ${on?"checked":""}> My Claude (my tools and my keys)</label>`;
const enginesP=get("/api/engines").then(es=>{DEF=(es.find(e=>e.default)||es[0]||{}).key||"";ENGINES=es.filter(e=>!e.full).map(e=>[e.key,e.label]);
  HAS_OPENCODE=es.some(e=>e.harness==="opencode");
  MINE={};BASE={};es.filter(e=>e.full).forEach(e=>{MINE[e.base]=e.key;BASE[e.key]=e.base})}).catch(()=>{});   /* ceux que l'instance propose */
const ENGINE_SHORT={sonnet:"Sonnet",haiku:"Haiku",moi:"My Claude",local:"Local model",deepseek:"DeepSeek",luna:"GPT Luna"};
/* Les catalogues opencode : un modèle par API (launcher.openrouter_models / opencode_models, publiés par le host).
   [{id,label}] avec id = la clé moteur (« openrouter/<éditeur>/<modèle> », « opencode/<modèle> »). */
export let OR_MODELS=[],OC_MODELS=[];
const orP=get("/api/models/openrouter").then(ms=>{OR_MODELS=Array.isArray(ms)?ms:[]}).catch(()=>{});
const ocP=get("/api/models/opencode").then(ms=>{OC_MODELS=Array.isArray(ms)?ms:[]}).catch(()=>{});
/* « Autre modèle OpenRouter / Opencode… » : les deux providers du harness opencode. Le moteur envoyé
   est la clé du modèle choisi (« openrouter/… » ou « opencode/… »), jamais le placeholder. */
export const OR_CHOOSE="__openrouter__",OC_CHOOSE="__opencode__";
let HAS_OPENCODE=true;   /* LAUNCH_ENGINES=local : pas de harness opencode, pas de pickers (mis à jour par /api/engines) */
const isOR=k=>typeof k==="string"&&k.startsWith("openrouter/"),isOC=k=>typeof k==="string"&&k.startsWith("opencode/");
const isDyn=k=>isOR(k)||isOC(k);
/* une seule clé locale depuis le 19/11 : un ancien choix retenu (local-rtx, qwen3.8-flash-next…) = « local » */
const legacyLocal=k=>typeof k==="string"&&/^(local-(rtx|igpu)|qwen[\w.\-]*)$/.test(k)?"local":k;
const shortOf=k=>{const b=baseOf(legacyLocal(k));if(ENGINE_SHORT[b])return ENGINE_SHORT[b];
  if(typeof k==="string"&&k.includes("/")){const m=k.split("/").pop();return m.length>26?m.slice(0,25)+"…":m}return"Claude"};
export const engineLabel=k=>{k=legacyLocal(k);const f=ENGINES.find(e=>e[0]===k);if(f)return f[1];
  if(isOR(k))return`OpenRouter · ${k.slice(11)}`;if(isOC(k))return`Opencode · ${k.slice(9)}`;return k||"Claude"};
export const decLabel=k=>{const f=DECISIONS.find(d=>d[0]===k);if(f)return f[1];
  if(isOR(k))return`OpenRouter · ${k.slice(11)}`;return k||DEC_DEFAULT};
/* ---- picker provider → modèle : recherche + épinglés, pareil pour « Lancer avec » et « Décision » ---- */
/* épinglés par espace (« or » = lancer/OpenRouter, « oc » = lancer/Opencode, « dec » = décision/OpenRouter),
   retenus ; un épinglé reste en tête de sa liste ET devient un choix direct de la première sélection */
const pinsGet=ns=>{try{const a=JSON.parse(store.get("pin-"+ns,"[]"));return Array.isArray(a)?a.filter(k=>typeof k==="string"):[]}catch(e){return[]}};
const pinsSet=(ns,a)=>store.set("pin-"+ns,JSON.stringify(a));
const togglePin=(ns,k)=>{let a=pinsGet(ns);a=a.includes(k)?a.filter(x=>x!==k):[...a,k];pinsSet(ns,a);return a.includes(k)};
const pinLabel=k=>{const m=OR_MODELS.find(m=>m.id===k)||OC_MODELS.find(m=>m.id===k);return m?m.label:k.split("/").pop()};
const pinnedMainOpts=ns=>pinsGet(ns).map(k=>[k,`📌 ${pinLabel(k)}`]);
const mainOf=k=>{k=legacyLocal(k);if(isDyn(k)&&(pinsGet("or").includes(k)||pinsGet("oc").includes(k)))return k;
  return isOR(k)?OR_CHOOSE:isOC(k)?OC_CHOOSE:(k||DEF)};
const decMainOf=k=>{if(isOR(k)&&pinsGet("dec").includes(k))return k;return isOR(k)?DEC_CHOOSE:(k||"")};
/* « Choisir un modèle… » d'abord : sans modèle retenu, rien n'est choisi en douce (le premier du catalogue) */
const modelPh=cur=>`<option value="" ${cur?"":"selected"}>Choose a model…</option>`;
const orModelOptions=(cur,ns="or")=>{const pins=pinsGet(ns).filter(isOR);
  const g={};for(const m of OR_MODELS){if(pins.includes(m.id))continue;const pub=(m.id||"").split("/")[1]||"other";(g[pub]=g[pub]||[]).push(m)}
  if(!OR_MODELS.length&&!pins.length)return`<option value="">No models (is the PC offline?)</option>`;
  return modelPh(cur)+(pins.length?`<optgroup label="📌 Pinned">${pins.map(k=>`<option value="${esc(k)}" ${k===cur?"selected":""}>${esc(pinLabel(k))}</option>`).join("")}</optgroup>`:"")
    +Object.keys(g).sort().map(p=>`<optgroup label="${esc(p)}">${g[p].map(m=>`<option value="${esc(m.id)}" ${m.id===cur?"selected":""}>${esc(m.label)}</option>`).join("")}</optgroup>`).join("")};
const ocModelOptions=(cur,ns="oc")=>{const pins=pinsGet(ns).filter(isOC);
  const g=pins.length?`<optgroup label="📌 Pinned">${pins.map(k=>`<option value="${esc(k)}" ${k===cur?"selected":""}>${esc(pinLabel(k))}</option>`).join("")}</optgroup>`:"";
  const rest=OC_MODELS.filter(m=>!pins.includes(m.id)).map(m=>`<option value="${esc(m.id)}" ${m.id===cur?"selected":""}>${esc(m.label)}</option>`).join("");
  return(g+rest)?modelPh(cur)+g+rest:`<option value="">No models (is the PC offline?)</option>`};
/* un champ de recherche devant une liste de 400 modèles : ne montre que les options qui matchent (label ou id) */
const applyModelFilter=(sel,q)=>{q=(q||"").trim().toLowerCase();let n=0;
  for(const o of sel.options){const hit=!q||o.text.toLowerCase().includes(q)||o.value.toLowerCase().includes(q);o.hidden=!hit;if(hit)n++}
  for(const g of sel.querySelectorAll("optgroup"))g.hidden=[...g.children].every(o=>o.hidden);
  return n};
/* Une box picker (data-ns/data-prov : l'espace du pin et le provider) : son select modèle, sa recherche,
   son bouton pin, son compteur. Le select principal du même formulaire se retrouve depuis la box. */
const mainSelOf=box=>{const scope=box.closest("form,.launch,.fu-bar")||box;
  return scope.querySelector(box.dataset.ns==="dec"?"select[data-dec],select[name=decision]"
    :"select[data-eng],select[name=launch],select[name=engine]")};
const syncMainPins=main=>{const nss=main.matches("select[name=decision],select[data-dec]")?["dec"]:["or","oc"];
  [...main.options].forEach(o=>{if(isDyn(o.value))o.remove()});
  for(const ns of nss)for(const k of pinsGet(ns)){const o=document.createElement("option");
    o.value=k;o.textContent=`📌 ${pinLabel(k)}`;main.append(o)}};
const syncPinBtn=box=>{const b=box.querySelector("button.ombtn"),sel=box.querySelector("select.omodel");
  if(!b||!sel)return;const on=!!sel.value&&pinsGet(box.dataset.ns).includes(sel.value);
  b.textContent=on?"✓ Pinned":"📌 Pin";
  b.title=on?"Remove from pinned":"Keep at the top of the list and in the first menu"};
const syncMcount=box=>{const c=box.querySelector(".omcount"),sel=box.querySelector("select.omodel");
  if(!c||!sel)return;const n=[...sel.options].filter(o=>o.value&&!o.hidden).length;
  c.textContent=`${n} model${n===1?"":"s"}`};
/* Remplit le select modèle (groupe épinglés + catalogue), garde la sélection, réapplique la recherche */
const fillPicker=(box,cur)=>{const ns=box.dataset.ns,prov=box.dataset.prov,sel=box.querySelector("select.omodel");
  if(!sel)return;
  sel.innerHTML=prov==="oc"?ocModelOptions(cur,ns):orModelOptions(cur,ns);
  if(cur&&[...sel.options].some(o=>o.value===cur))sel.value=cur;
  const f=box.querySelector("input.omfilter");if(f)applyModelFilter(sel,f.value);
  syncPinBtn(box);syncMcount(box)};
/* L'état d'un picker déjà dessiné (recherche tapée gardée, bouton pin, compteur), sans le repeupler */
const syncPickerBox=box=>{const sel=box.querySelector("select.omodel"),f=box.querySelector("input.omfilter");
  if(sel&&f)applyModelFilter(sel,f.value);syncPinBtn(box);syncMcount(box)};
const onFilterInput=inp=>{const box=inp.parentElement,sel=box.querySelector("select.omodel");
  if(!sel)return;applyModelFilter(sel,inp.value);
  const o=sel.selectedOptions[0];
  if(inp.value.trim()&&(!o||!o.value||o.hidden)){const first=[...sel.options].find(x=>x.value&&!x.hidden);if(first){sel.value=first.value;onModelChange(sel)}}
  syncMcount(box)};
const onModelChange=sel=>{const box=sel.parentElement;syncPinBtn(box);const ns=box.dataset.ns;
  if(sel.value)store.set(ns==="dec"?"decision-omodel":ns==="oc"?"launch-omodel-oc":"launch-omodel-or",sel.value)};
const chooseOfNs=ns=>ns==="dec"?DEC_CHOOSE:ns==="oc"?OC_CHOOSE:OR_CHOOSE;
const onPinClick=btn=>{const box=btn.parentElement,sel=box.querySelector("select.omodel");
  const k=sel&&sel.value;if(!k)return;const ns=box.dataset.ns,on=togglePin(ns,k);
  fillPicker(box,k);
  const main=mainSelOf(box);
  if(main){syncMainPins(main);
    if(on)main.value=k;
    else{main.value=chooseOfNs(ns);if([...sel.options].some(o=>o.value===k))sel.value=k}
    main.dispatchEvent(new Event("change"))}
  syncPinBtn(box);syncMcount(box)};
const bindPicker=box=>{if(!box||box._bound)return;box._bound=true;
  const f=box.querySelector("input.omfilter");if(f)f.oninput=()=>onFilterInput(f);
  const s=box.querySelector("select.omodel");if(s)s.onchange=()=>onModelChange(s);
  const b=box.querySelector("button.ombtn");if(b)b.onclick=e=>{e.stopPropagation();onPinClick(b)}};
/* Le HTML d'un picker : recherche + select modèle + pin + compteur dans un span.opick
   (data-ns/data-prov : l'espace du pin et le provider). keep : préfixe data-keep dans les lignes de tâches. */
const pickerHtml=(ns,prov,cur,keep,ph)=>`<span class="opick" data-ns="${ns}" data-prov="${prov}"><input type="search" class="omfilter" ${keep?`data-keep="${keep}f" `:""}placeholder="${ph||"Search models…"}" aria-label="Search models" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false">
  <select class="eng omodel" ${keep?`data-keep="${keep}m" `:""}aria-label="Model">${prov==="oc"?ocModelOptions(cur,ns):orModelOptions(cur,ns)}</select>
  <button class="btn mini ghost ombtn" type="button" title="Keep at the top of the list and in the first menu">📌 Pin</button>
  <span class="omcount note"></span></span>`;
/* Le modèle qui choisit chaque clic de jev (tasks.decision_engine ; "" = le défaut de la configuration) : le défaut, Jev, plus tout modèle OpenRouter au choix
   (même picker que « Lancer avec ») */
export let DECISIONS=[["jev","Jev (TypeSafe)"]],HAS_DEC_OR=true,DEC_DEFAULT="Default";
const decisionsP=get("/api/decisions").then(ds=>{const list=Array.isArray(ds)?ds:ds.decisions||[];
  DECISIONS=list.map(d=>[d.key,d.label]);HAS_DEC_OR=Array.isArray(ds)?true:ds.openrouter!==false;
  if(ds.default)DEC_DEFAULT="Default: "+ds.default}).catch(()=>{});
/* les choix de l'instance sont lus : un formulaire dessiné avant (sans « Décision ») se redessine */
export const ready=Promise.all([enginesP,decisionsP,orP,ocP]);
export const choicesKey=()=>ENGINES.map(e=>e[0]).join()+"|"+DECISIONS.map(d=>d[0]).join()+"|"+DEC_DEFAULT+"|"+OR_MODELS.map(m=>m.id).join()+"|"+OC_MODELS.map(m=>m.id).join()
  +"|"+["or","oc","dec"].map(ns=>pinsGet(ns).join(",")).join("|")+"|"+(HAS_OPENCODE?"oc":"")+(HAS_DEC_OR?"dor":"");
const DECISION_ALIASES={"clef-flash":"","clef-flash-igpu":"","clef-flash-rtx":"","webjev-igpu":""};   /* modèles locaux retirés le 23/12/2026 */
export const DEC_CHOOSE="__dec_or__";
export const decisionOptions=cur=>{const main=decMainOf(DECISION_ALIASES[cur]??cur);
  return[["",DEC_DEFAULT],...DECISIONS,...(HAS_DEC_OR?[[DEC_CHOOSE,"Other OpenRouter model…"]]:[]),...pinnedMainOpts("dec")]
  .map(([k,l])=>`<option value="${k}" ${k===main?"selected":""}>${esc(l)}</option>`).join("")};
/* Le modèle de décision réellement envoyé : le modèle choisi quand un provider est sélectionné, sinon le choix. */
export const resolveDecision=(main,omodel)=>main===DEC_CHOOSE?(omodel||""):(main||"");
const decisionTitle="The model that picks each click in the browser (jev): the one your configuration says, Jev at TypeSafe, or a model on OpenRouter";
const CHOOSE_OPTS=[[OR_CHOOSE,"Other OpenRouter model…"],[OC_CHOOSE,"Other Opencode model…"]];
export const engineOptions=(cur,none)=>{const main=mainOf(cur),cats=HAS_OPENCODE?CHOOSE_OPTS:[];
  const pins=[...pinnedMainOpts("or"),...pinnedMainOpts("oc")];
  return (none?[["","Don't run (waits for the terminal)"],...ENGINES,...cats,...pins]:[...ENGINES,...cats,...pins])
  .map(([k,l])=>`<option value="${k}" ${k===main?"selected":""}>${esc(l)}</option>`).join("")};
/* Le moteur réellement envoyé : le modèle choisi du catalogue quand un provider est sélectionné, sinon le moteur. */
export const resolveEngine=(main,omodel)=>main===OR_CHOOSE||main===OC_CHOOSE?(omodel||""):(main||DEF);
/* qui a créé la tâche (provenance.py) : la clé stockée (`unit:ia-stats`, `schedule:3`, vide = inconnu) dite en mots ici seulement */
const BY_FAMILY={backoffice:"Back-office",telegram:"Telegram",schedule:"Schedule",unit:"Timer or service",routine:"Routine",run:"Launched run",session:"Claude session",api:"API client",watch:"Login watch",terminal:"Terminal"};
const BY_DETAIL=["unit","routine","schedule","run"];   /* les familles dont chaque valeur est une source à part (une routine, un minuteur) : listées une à une dans le filtre */
export const byFamily=v=>(v||"").split(":")[0];
export const byLabel=v=>{if(!v)return"Unknown";const f=byFamily(v),d=v.slice(f.length+1);
  return d?`${BY_FAMILY[f]||f} · ${f==="schedule"||f==="run"?"#"+d:d}`:(BY_FAMILY[f]||f)};
const byOptions=(all,cur)=>{const n={};all.forEach(t=>{const k=t.created_by||"";n[k]=(n[k]||0)+1;
    if(k.includes(":")){const f=byFamily(k);n[f]=(n[f]||0)+1}});
  const fams=[...Object.keys(BY_FAMILY),...Object.keys(n).filter(f=>f&&!f.includes(":")&&!BY_FAMILY[f])].filter(f=>n[f]),out=[["all","All sources"]];   /* une source que le code ne connaît pas (--by monscript) se choisit aussi */
  fams.forEach(f=>{out.push([f,`${BY_FAMILY[f]||f} (${n[f]})`]);
    if(BY_DETAIL.includes(f))Object.keys(n).filter(k=>byFamily(k)===f&&k.includes(":")).sort().forEach(k=>out.push([k,`\u00a0\u00a0${byLabel(k).split(" · ").slice(1).join(" · ")} (${n[k]})`]))});
  if(n[""])out.push(["unknown",`Unknown (${n[""]})`]);
  if(cur&&cur!=="all"&&!out.some(o=>o[0]===cur))out.push([cur,`${byLabel(cur==="unknown"?"":cur)} (0)`]);   /* le choix retenu dont plus aucune tâche ne vient reste visible */
  return out};
const LAUNCH={demandee:"requested",en_cours:"running",finie:"finished",erreur:"failed"};
const launchPill=t=>{const k=t.launch_engine||"";return`${BASE[k]?"My Claude ":""}${isOR(k)?"OpenRouter "+shortOf(k):isOC(k)?"Opencode "+shortOf(k):ENGINE_SHORT[baseOf(k)]||"Claude"} ${LAUNCH[t.launch]}`};
const LAUNCHC={demandee:"en_attente",en_cours:"en_cours",finie:"termine",erreur:"echec"};
/* mêmes statuts que db.LAUNCHABLE : personne ne pilote la tâche. Une tâche « en cours » dont le Claude n'est ni demandé
   ni en cours et qui n'a rien dit depuis STALE_S n'a plus de pilote (Claude mort, redémarrage) : « Reprendre » aussi,
   la même règle que service.request_launch */
const LAUNCHABLE=["en_attente","login","captcha","2fa","a_verifier"];
export const STALE_S=120;
const orphan=t=>t.status==="en_cours"&&!["demandee","en_cours"].includes(t.launch)&&Date.now()/1000-t.updated_at>STALE_S;
const canLaunch=t=>(LAUNCHABLE.includes(t.status)||orphan(t))&&!["demandee","en_cours"].includes(t.launch);
/* en attente : « Lancer » ; après une étape humaine ou pour vérifier un résultat : Claude reprend où elle en était */
const launchLabel=t=>t.status==="en_attente"?"Run":t.status==="a_verifier"?"Have it checked":"Resume";
const GROUPS={"@todo":["login","captcha","2fa","a_valider","a_verifier","bloque"],"@active":["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"],"@done":["termine","echec","annulee"]};
const ORDER=["bloque","login","captcha","2fa","a_valider","a_verifier","en_cours","en_attente","echec","termine","annulee"];
const SEGS=[["@todo","Needs you"],["@active","Open"],["@done","Finished"],["all","All"]];
const EMPTY={"@todo":"Nothing to do: no task is waiting for you.","@active":"Nothing open.","@done":"No finished tasks."};
const WISH={stop:"stopping…",delete:"deleting…",termine:"finishing…"};
const PCDOWN="the PC isn't responding: nothing will start";
function fill(sel,opts,cur){sel.innerHTML=opts.map(([v,l])=>`<option value="${esc(v)}">${esc(l)}</option>`).join("");
  sel.value=opts.some(o=>o[0]===cur)?cur:opts[0][0];return sel.value}
/* La liste des tâches. opts.profile : seulement ce profil (pas de choix de profil, filtres non retenus) ;
   opts.onRow(t) : appelé quand on déplie une tâche. render(all) redessine avec la dernière liste de /api/tasks. */
const PER_PAGE=[10,20,50,100];
/* les numéros de page à montrer : la première, la dernière, deux autour de la courante, « … » entre */
const pageList=(cur,n)=>{const show=p=>p===1||p===n||Math.abs(p-cur)<=1||(Math.abs(p-cur)===2&&(p===2||p===n-1));   /* « … » jamais pour une seule page */
  const out=[];for(let p=1;p<=n;p++){if(show(p))out.push(p);else if(out[out.length-1]!=="…")out.push("…")}return out};
export class TaskList{
  constructor(root,opts={}){
    this.root=root;this.opts=opts;this.open=new Set();this.all=null;
    this.page=1;const pp=+store.get("t-per",10);this.per=PER_PAGE.includes(pp)?pp:10;   /* pagination : 10 par page par défaut, retenu */
    const own=!!opts.profile;   /* la liste d'un seul profil ne touche pas aux filtres retenus de la vue complète */
    this.fProf=opts.profile||store.get("f-prof","all");this.fBy=own?"all":store.get("f-by","all");this.fStat=own?"all":store.get("f-seg","@active");this.fSort=own?"recent":store.get("f-sort","recent");this.fQ="";
    root.innerHTML=`<div class="filters"><div class="seg"></div><input type="search" placeholder="Search tasks" title="Searches all tasks, whatever the tab: number, goal${opts.profile?"":", profile"} and detail" aria-label="Search tasks">
      ${opts.profile?"":`<select class="f-prof" aria-label="Profile"></select>`}
      <button class="btn ghost f-open" type="button" aria-expanded="false" title="Source, sort order, finished tests">Filters</button>
      <span class="cnt"></span></div><div class="filters f-more" hidden>
      <select class="f-by" aria-label="Source" title="Who created the task: the back-office, Telegram, a schedule, a routine or timer, a Claude session or a terminal"></select>
      <select class="f-sort" aria-label="Sort"><option value="recent">Newest</option><option value="status">By status</option>${opts.profile?"":`<option value="profile">By profile</option>`}</select>
      <label class="chk q" title="Finished tasks created without a phone notification (tests, background checks). One that is running or waits for you always shows"><input type="checkbox" class="f-quiet" ${hideQuiet()?"checked":""}> Hide tests<span class="f-nq"></span></label></div>
      <div class="f-chips" hidden></div><div class="t-cool"></div><div class="t-list"></div><div class="t-pager"></div>`;
    const q=s=>root.querySelector(s);this.q=q;
    if(!opts.profile)q(".f-prof").onchange=e=>{this.fProf=e.target.value;store.set("f-prof",this.fProf);this.page=1;this.render()};
    q(".f-by").onchange=e=>{this.fBy=e.target.value;if(!opts.profile)store.set("f-by",this.fBy);this.page=1;this.render()};
    q(".f-open").onclick=()=>{const m=q(".f-more");m.hidden=!m.hidden;q(".f-open").setAttribute("aria-expanded",String(!m.hidden))};
    q(".f-chips").onclick=e=>{const b=e.target.closest("button[data-clear]");if(!b)return;const k=b.dataset.clear,all=k==="all";
      if(all||k==="prof"){if(!opts.profile){this.fProf="all";store.set("f-prof","all")}}
      if(all||k==="by"){this.fBy="all";if(!opts.profile)store.set("f-by","all")}
      if(all||k==="q"){this.fQ="";q("input[type=search]").value=""}
      if(all||k==="tests")store.set("f-quiet","1");
      this.page=1;this.render()};
    q(".seg").onclick=e=>{const b=e.target.closest("button");if(!b)return;this.fStat=b.dataset.k;if(!opts.profile)store.set("f-seg",this.fStat);this.page=1;this.render()};
    q("input[type=search]").oninput=e=>{this.fQ=e.target.value.trim().toLowerCase();this.page=1;this.render()};
    q(".f-sort").value=this.fSort;q(".f-sort").onchange=e=>{this.fSort=e.target.value;if(!opts.profile)store.set("f-sort",this.fSort);this.page=1;this.render()};
    q(".f-quiet").onchange=e=>{store.set("f-quiet",e.target.checked?"1":"0");this.page=1;this.render()};
    q(".t-pager").onclick=e=>{const b=e.target.closest("button[data-page]");if(!b)return;this.page=+b.dataset.page;this.render();
      q(".t-list").scrollIntoView({block:"start",behavior:"smooth"})};
    q(".t-pager").onchange=e=>{if(!e.target.matches("select"))return;this.per=+e.target.value;store.set("t-per",this.per);this.page=1;this.render()};
  }
  setStatus(k,keep=true){if(SEGS.some(s=>s[0]===k)){this.fStat=k;this.page=1;if(keep&&!this.opts.profile)store.set("f-seg",k);this.render()}}
  setCooldowns(html){this.q(".t-cool").innerHTML=html}
  expand(id){this.show(id)}
  /* ouvre une tâche dans la modale (une seule à la fois) */
  show(id){this.open=new Set([id]);try{this.opts.onRow&&this.opts.onRow((this.all||[]).find(x=>x.id===id))}catch(e){console.warn(e)}this.render()}
  /* un lien vers une tâche (#taches/12, « La voir ») : défiler jusqu'à sa ligne et la faire ressortir un instant */
  reveal(id){const r=this.root.querySelector(`.row[data-id="${id}"]`);if(!r)return false;
    r.scrollIntoView({block:"center",behavior:"smooth"});r.classList.add("flash");setTimeout(()=>r.classList.remove("flash"),2600);return true}
  render(all){
    if(all)this.all=all;all=this.all;if(!all)return;const el=this.q(".t-list");
    const hq=hideQuiet(),qbox=this.q(".f-quiet");if(qbox)qbox.checked=hq;
    const nq=all.filter(hiddenTest).length;
    if(hq)all=all.filter(t=>!hiddenTest(t)||this.open.has(t.id));   /* une tâche dépliée (un lien) reste visible, essai ou pas */
    if(this.opts.profile)all=all.filter(t=>t.identity===this.opts.profile);
    else{const profs=[...new Set(all.map(t=>t.identity))].sort();
      this.fProf=fill(this.q(".f-prof"),[["all","All profiles"],...profs.map(p=>[p,pname(p)])],this.fProf)}
    const inProf=t=>this.opts.profile||this.fProf==="all"||t.identity===this.fProf;
    this.fBy=fill(this.q(".f-by"),byOptions(all.filter(inProf),this.fBy),this.fBy);   /* les sources des tâches du profil choisi, essais masqués ou non : les chiffres sont ceux de la liste */
    const inBy=t=>this.fBy==="all"||(this.fBy==="unknown"?!t.created_by:this.fBy.includes(":")?t.created_by===this.fBy:byFamily(t.created_by)===this.fBy);
    const inSeg=(t,k)=>k==="all"||(k==="@active"?GROUPS["@active"].includes(t.status)||t.status==="en_attente":GROUPS[k].includes(t.status));
    const hit=t=>!this.fQ||`#${t.id} ${t.goal} ${t.identity} ${t.detail||""} ${byLabel(t.created_by)}`.toLowerCase().includes(this.fQ);
    if(!SEGS.some(s=>s[0]===this.fStat))this.fStat="@active";
    const seg=this.fQ?"all":this.fStat;   /* une recherche cherche dans toutes les tâches, pas seulement dans l'onglet */
    this.q(".seg").innerHTML=SEGS.map(([k,l])=>{const n=all.filter(t=>inProf(t)&&inBy(t)&&hit(t)&&inSeg(t,k)).length;
      return`<button data-k="${k}" class="${k===this.fStat?"on":""} ${k==="@todo"&&n?"todo":""}">${l}<span class="n">${n}</span></button>`}).join("");
    const ts=all.filter(t=>inProf(t)&&inBy(t)&&hit(t)&&inSeg(t,seg));
    if(this.fSort==="status")ts.sort((a,b)=>ORDER.indexOf(a.status)-ORDER.indexOf(b.status)||b.id-a.id);
    else if(this.fSort==="profile")ts.sort((a,b)=>a.identity.localeCompare(b.identity)||b.id-a.id);
    /* le total en texte discret ; les filtres repliés qui agissent se voient en pastilles, qu'un clic retire */
    const capped=this.all.length>=500&&!this.opts.profile,total=this.total||this.all.length;
    const chips=[];
    if(!this.opts.profile&&this.fProf!=="all")chips.push(["prof",`Profile: ${pname(this.fProf)}`]);
    if(this.fBy!=="all")chips.push(["by",`Source: ${byLabel(this.fBy==="unknown"?"":this.fBy)}`]);
    if(this.fQ)chips.push(["q",`Search: ${this.fQ}`]);
    if(!hq&&nq)chips.push(["tests","Tests shown"]);
    const box=this.q(".f-chips");box.hidden=!chips.length;
    const chipHtml=chips.map(([k,l])=>`<button class="btn mini" type="button" data-clear="${k}" title="Remove this filter">${esc(l)} ×</button>`).join("")+(chips.length>1?`<button class="btn mini ghost" type="button" data-clear="all">Clear all</button>`:"");
    if(box._html!==chipHtml){box.innerHTML=chipHtml;box._html=chipHtml}
    this.q(".f-nq").textContent=nq?` (${nq})`:"";
    const filtered=this.fQ||this.fBy!=="all"||(!this.opts.profile&&this.fProf!=="all"),cnt=this.q(".cnt");
    cnt.textContent=filtered?`${ts.length} match${ts.length===1?"":"es"}${this.fQ?" in all tabs":""}`
      :capped?`Latest ${this.all.length} of ${total.toLocaleString("en-GB")} tasks`:`${all.length} task${all.length===1?"":"s"}`;
    cnt.title=hq&&nq?`${nq} finished test${nq>1?"s":""} hidden (see Filters)`:"";
    const pager=this.q(".t-pager");pager.innerHTML="";
    const empty=html=>{el.innerHTML=html;this.shape=""};
    if(!all.length){empty(this.opts.profile?'<div class="empty">No tasks for this profile. From the terminal: <code>admin task add '+esc(this.opts.profile)+' "goal"</code></div>'
      :nq&&hq?'<div class="empty">Only tests so far, and they are hidden. <button class="btn mini" data-seeall>Show them</button></div>'
      :'<div class="empty">No tasks yet. From the terminal: <code>admin task add &lt;profile&gt; "goal"</code></div>');
      const b=el.querySelector("[data-seeall]");if(b)b.onclick=()=>{store.set("f-quiet","0");this.render()};return}
    if(!ts.length&&this.fQ){empty(`<div class="empty">No task contains “${esc(this.fQ)}”. <button class="btn mini" data-seeall>Clear search</button></div>`);
      el.querySelector("[data-seeall]").onclick=()=>{this.fQ="";this.q("input[type=search]").value="";this.render()};return}
    if(!ts.length&&this.fBy!=="all"&&seg==="all"){empty(`<div class="empty">No task from this source. <button class="btn mini" data-seeall>All sources</button></div>`);
      el.querySelector("[data-seeall]").onclick=()=>{this.fBy="all";if(!this.opts.profile)store.set("f-by","all");this.render()};return}
    if(!ts.length&&this.fProf!=="all"&&!this.opts.profile&&seg==="all"){empty(`<div class="empty">No tasks for this profile. <button class="btn mini" data-seeall>All profiles</button></div>`);
      el.querySelector("[data-seeall]").onclick=()=>{this.fProf="all";store.set("f-prof","all");this.render()};return}
    /* une ligne par tâche ; celles qui attendent un humain d'abord, dans leur propre groupe. La ligne garde l'essentiel
       (objectif, état, une ou deux actions) ; le choix du modèle, la consigne, la chronologie sont dans la ligne dépliée */
    const saved=store.get("launch-engine","")||DEF,main=mainOf(saved);
    const eng=main===OR_CHOOSE||main===OC_CHOOSE?saved:(ENGINES.some(e=>e[0]===saved)?saved:(ENGINES[0]||[])[0]);   /* retiré de l'instance : le premier proposé ; un catalogue : la clé complète */
    const down=pcDown();
    /* Claude sur le PC : une pastille seulement quand elle dit quelque chose (demandé, en erreur, ou en cours sur une tâche
       qui attend) ; en cours sur une tâche en cours, elle se fond dans le statut ; fini : dans la ligne dépliée. Un vœu
       (demandé) porte son âge, et l'alerte quand le PC ne répond plus */
    /* un lancement daté plus tard (limite d'usage du modèle) n'est pas « demandé à l'instant » */
    const later=t=>t.launch==="demandee"&&t.launch_at>Date.now()/1000+60;
    const clock=at=>new Date(at*1000).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit"});
    const launchBadge=t=>later(t)?`<span class="pill en_attente" title="A run is scheduled: the PC starts it at that time (usage limit of the model, or a set time)">run at ${clock(t.launch_at)}</span>`:LAUNCH[t.launch]&&t.launch!=="finie"&&!(t.launch==="en_cours"&&t.status==="en_cours")?`<span class="pill ${LAUNCHC[t.launch]}" title="Claude Code on the PC: ${LAUNCH[t.launch]}${t.launch_at?` (${agoText(t.launch_at)})`:""}">${esc(launchPill(t))}${t.launch==="demandee"&&t.launch_at?` · ${esc(agoText(t.launch_at))}`:""}</span>${t.launch==="demandee"&&down?`<span class="pill echec" title="The PC's service has stopped responding: it won't start anything until it answers">${PCDOWN}</span>`:""}`:"";
    const statusText=t=>esc(TASK[t.status]||t.status)+(t.launch==="en_cours"&&t.status==="en_cours"?` · ${esc(shortOf(t.launch_engine||DEF))}`:"");
    /* un terminal peut réfléchir plusieurs minutes sans rien écrire : la pastille dit ce qui est mesuré (le silence), pas « personne » */
    const orphanPill=t=>orphan(t)?`<span class="pill en_attente" title="Marked running, with no update for ${esc(ago(t.updated_at))}. A terminal session may still be working on it; if none is, open the task and press “Resume”">no update · ${esc(ago(t.updated_at))}</span>`:"";
    const kind=t=>t.output&&OUT[t.output.kind]?`<span class="pill kind" title="What the task returned">${esc(OUT[t.output.kind])}${t.output.n!=null?` · ${t.output.n}`:""}</span>`:isReport(t.result)?`<span class="pill kind" title="What the task returned: text with headings, lists or tables">report</span>`:"";
    /* bouton partagé : « Lancer · Sonnet » lance avec le modèle retenu ; la flèche ouvre la tâche sur le choix du modèle */
    const quickLaunch=t=>canLaunch(t)&&eng?`<span class="split"><button class="btn" data-launch="${t.id}" data-quick title="Run with ${esc(engineLabel(eng))}">${launchLabel(t)} · ${esc(shortOf(eng))}</button><button class="btn" data-pick="${t.id}" aria-label="Choose the model" title="Choose another model"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button></span>`:"";
    /* les gestes humains : « Ignorer » à l'écart (confirmé), « C'est fait » après une connexion, un captcha, un code ou un
       blocage passés à la main ; le dernier clic fait sur une page à valider (human.actions) ; « Valider le résultat » sur un résultat à vérifier */
    const ignore=t=>(t.human||{}).skip&&!t.wish?`<button class="btn ghost" data-ignore="${t.id}" title="I won't do this step: the task carries on without this site (like “Skip” on Telegram)">Skip</button>${sendBack(t)}<span class="sep"></span>`:"";
    /* les libellés viennent de human.actions (t.human), les mêmes que la page de reprise et Telegram : « J'ai cliqué
       « Submit » » quand l'IA a donné le bouton du site, sinon « C'est fait » ; « Renvoyer à l'IA » sur toute étape humaine */
    const H=t=>t.human||{};
    const sendBack=t=>!t.wish&&H(t).back?`<button class="btn ghost" data-sendback="${t.id}" title="Tell the AI what is wrong or what is left to do: the task goes back to running">Hand back to the AI</button>`:"";
    const human=t=>t.wish?"":["login","captcha","2fa","bloque"].includes(t.status)?`<button class="btn" data-done="${t.id}" title="I did this step by hand (in the browser): the AI picks the task back up">Done</button>`
      :t.status==="a_valider"?`<button class="btn clip" data-finish="${t.id}" title="${esc(H(t).done||"Done")}${H(t).todo?`: ${esc(H(t).todo)}`:"."} The task finishes.">${esc(H(t).done||"Done")}</button>`
      :t.status==="a_verifier"?`<button class="btn pri" data-finish="${t.id}" title="The result is good: the task ends as “done” without going back to the AI">Approve the result</button>`:"";
    /* une tâche qui attend : la page de reprise (téléphone : page tactile ; PC : Neko avec l'onglet de la tâche devant) ; sinon Neko */
    const browser=t=>t.needs_human&&t.takeover_url?`<a class="btn pri" href="${esc(t.takeover_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">Take over</a>`
      :t.vnc_url?`<a class="btn ${t.needs_human?"pri":""}" href="${esc(t.vnc_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${t.needs_human?"Open the browser":"Watch live"}</a>`:"";
    const launchPanel=t=>{if(!canLaunch(t))return"";const cur=t.launch_engine&&t.launch_engine!==eng?t.launch_engine:eng,cmain=mainOf(cur),ccur=isDyn(cur)?cur:"";
      const cprov=cmain===OC_CHOOSE?"oc":"or",cns=cprov;
      const dcur=t.decision_engine||"",dmain=decMainOf(dcur),dmodel=isOR(dcur)?dcur:"";
      return`<div class="launch" onclick="event.stopPropagation()">
        <div class="lrow"><span class="lbl">Run with</span><select class="eng" data-eng="${t.id}" data-keep="eng${t.id}" aria-label="Run with">${engineOptions(cur)}</select>${pickerHtml(cns,cprov,ccur,`o${t.id}`)}${MINE[cmain]?mineBox(`data-mine="${t.id}" data-keep="mine${t.id}"`):""}</div>
        <div class="lrow"><span class="lbl">Who picks the clicks</span><select class="eng" data-dec="${t.id}" data-keep="dec${t.id}" aria-label="Who picks the clicks" title="${decisionTitle}">${decisionOptions(t.decision_engine)}</select>${pickerHtml("dec","or",dmodel,`d${t.id}`)}</div>
        <div class="lrow"><span class="lbl">Level</span><select class="eng" data-depth="${t.id}" data-keep="depth${t.id}" aria-label="Level" title="${depthTitle}">${depthOptions(t.depth)}</select></div>
        <button class="btn pri" data-launch="${t.id}" title="The PC starts a run on this task with the chosen model">${launchLabel(t)}</button></div>`};
    const ended=t=>["termine","echec","annulee"].includes(t.status);
    /* un seul bloc « Résultat » : le résultat ; sinon, pour une tâche finie, son détail en entier (jamais coupé) */
    const resultBlock=t=>{const data=t.output||t.files?.length,fallback=!t.result&&ended(t)&&t.detail;
      if(!t.result&&!data&&!fallback)return"";
      return`<div class="out"><div class="olbl">Result</div>${data?`<div class="o" data-out="${t.id}" data-keep="out${t.id}"></div>`:""}${t.result?`<div class="md">${md(t.result)}</div>`:fallback?`<div class="md"><p>${esc(evText("status",t.detail))}</p></div>`:""}</div>`};
    const egressText=t=>{const asked=` (requested: ${EGRESS_FR[t.egress||"auto"]||t.egress})`;   /* le choix du formulaire, toujours visible : « automatique » explique un retour sur l'IP de ce PC */
      return t.egress_used?`internet exit: ${EGRESS_FR[t.egress_used]||t.egress_used}${t.egress_used===t.egress?"":asked}`:`internet exit: not decided yet${t.egress&&t.egress!=="auto"?asked:""}`};
    const head=t=>`<span class="id">#${t.id}</span>
      <div class="main"><div class="goal full">${goalHtml(t.goal)}</div>
        <div class="small">${esc(pname(t.identity))} · ${agoText(t.updated_at)}${t.detail?` · ${esc(evText("status",t.detail))}`:""}</div></div>
      <span class="pills">${kind(t)}${orphanPill(t)}${launchBadge(t)}<span class="pill ${esc(t.status)}">${statusText(t)}</span></span>
      <span class="act"><button class="btn mini ghost" type="button" data-copy="${esc(t.goal)}" title="Copy the task's prompt">${IC.copy}Copy</button>${ignore(t)}${human(t)}${browser(t)}</span>`;
    const row=t=>`<div class="row ${t.needs_human?"needs":""}" data-id="${t.id}" data-u="${t.updated_at}">
    <div class="line" role="button" tabindex="0" aria-haspopup="dialog" aria-label="Task ${t.id}: ${esc(goalParts(t.goal).text)}"><span class="id">#${t.id}</span>
      <div class="main"><div class="goal" title="${esc(t.goal)}">${goalHtml(t.goal)}</div>
        <div class="small">${esc(pname(t.identity))}${t.created_by?` · <span title="Created by: ${esc(byLabel(t.created_by))}">${esc(BY_FAMILY[byFamily(t.created_by)]||byFamily(t.created_by))}</span>`:""} · ${agoText(t.updated_at)}${t.detail?` · ${esc(evText("status",t.detail))}`:""}</div>
        ${t.result&&["termine","a_verifier"].includes(t.status)?`<div class="res" title="${esc(mdLine(t.result))}">${esc(mdLine(t.result))}</div>`:""}</div>
      <span class="pills">${kind(t)}${orphanPill(t)}${launchBadge(t)}<span class="pill ${esc(t.status)}" ${LAUNCH[t.launch]?`title="Claude on the PC: ${esc(launchPill(t))}"`:""}>${statusText(t)}</span></span>
      <span class="act"><button class="btn mini ghost icon" type="button" data-copy="${esc(t.goal)}" onclick="event.stopPropagation()" title="Copy the task's prompt" aria-label="Copy the task's prompt">${IC.copy}</button>${ignore(t)}${human(t)}${t.needs_human||orphan(t)&&!t.launch?"":quickLaunch(t)}${browser(t)}</span></div>
    </div>`;
    const more=t=>`<div class="more">
      ${resultBlock(t)}
      ${t.results_n>1?`<details class="prev" data-prev="${t.id}" ${prevOpen.has(t.id)?"open":""}><summary>Previous results · ${t.results_n-1}</summary><div class="prevs" data-keep="prev${t.id}"></div></details>`:""}
      ${launchPanel(t)}
      ${t.wish?"":followForm(t)}
      <details class="adv det" data-adv="t${t.id}" ${advOpen.has("t"+t.id)?"open":""}><summary title="Profile, source, internet exit, level, cost, Claude session">Details · ${ended(t)?"took":"running for"} ${dur(t.duration_s)}${t.cost_usd?` · ${usd(t.cost_usd)}`:""}</summary><div class="meta"><span>profile: ${esc(pname(t.identity))}</span><span title="Who created the task">created by: ${esc(byLabel(t.created_by))}</span>${LAUNCH[t.launch]?`<span title="Claude Code on the PC">${esc(launchPill(t))}</span>`:""}${t.decision_engine?`<span title="${decisionTitle}">clicks picked by: ${esc(decLabel(DECISION_ALIASES[t.decision_engine]??t.decision_engine))}</span>`:""}<span title="${egressTitle}">${egressText(t)}</span><span title="${depthTitle}">level: ${DEPTH_FR[t.depth||"normal"]||t.depth}</span><span title="From the creation of the task to its end">${ended(t)?"duration":"running for"} <b>${dur(t.duration_s)}</b></span>${t.cost_usd?`<span title="Claude, images and pilot, from the timeline">cost <b>${usd(t.cost_usd)}</b></span>`:""}${t.model_calls?`<span title="Calls to the TypeSafe model for jev's clicks (billed separately)">${t.model_calls} TypeSafe call${t.model_calls>1?"s":""}</span>`:""}<span>updated ${agoText(t.updated_at)}</span>${t.vnc_url?`<a href="${esc(t.vnc_url)}" target="_blank" rel="noopener">browser</a>`:""}</div>
        ${t.session?cmdLine("Claude session",t.session,"Type this in a terminal on the PC: it resumes Claude's conversation on this task (the latest one, started from here or from the terminal)"):""}</details>
      <div class="mbar">
        <span class="sp"></span>${t.wish?`<span class="note" title="The PC does the rest within seconds">${WISH[t.wish]||t.wish} · requested ${esc(agoText(t.updated_at))}${down?` · <span class="warnt">${PCDOWN}</span>`:""}</span>`:ended(t)?`<button class="btn ghost del" data-delete="${t.id}" title="Erases the task, its timeline, its screenshots and its files">${IC.trash}Delete</button>`:`<button class="btn ghost del" data-stop="${t.id}" title="Kills the Claude and the jev steps of this task; it ends up “cancelled”">${IC.stop}Stop</button>`}</div>
      <button class="btn ghost tlbtn" type="button" data-tlopen="${t.id}">Timeline${tlCount.has(t.id)?` · ${tlCount.get(t.id)} step${tlCount.get(t.id)===1?"":"s"}`:""}</button></div>`;

    /* les blocs : « À traiter » puis « Les autres » quand les deux existent ; une liste vide par défaut dit pourquoi et
       montre les dernières tâches finies ; chaque bloc n'est recréé que si la forme change, chaque ligne seulement si elle a changé */
    const grouped=seg!=="@todo"&&ts.some(toTreat)&&ts.some(t=>!toTreat(t));
    const ordered=grouped?[...ts.filter(toTreat),...ts.filter(t=>!toTreat(t))]:ts;   /* l'ordre affiché : « À traiter » d'abord */
    const pages=Math.max(1,Math.ceil(ordered.length/this.per));this.page=Math.min(Math.max(1,this.page),pages);
    const shown=ordered.slice((this.page-1)*this.per,this.page*this.per);
    if(ordered.length>PER_PAGE[0]){const at=(this.page-1)*this.per;
      pager.innerHTML=`<span class="pinfo">${at+1}–${at+shown.length} of ${ordered.length}</span>
        <span class="pnav">${this.page>1?`<button class="btn ghost mini" type="button" data-page="${this.page-1}">‹ Previous</button>`:""}
        ${pageList(this.page,pages).map(p=>p==="…"?`<span class="pgap">…</span>`:`<button class="btn mini ${p===this.page?"pri":"ghost"}" type="button" data-page="${p}" ${p===this.page?'aria-current="page"':""}>${p}</button>`).join("")}
        ${this.page<pages?`<button class="btn ghost mini" type="button" data-page="${this.page+1}">Next ›</button>`:""}</span>
        <label class="pper"><select aria-label="Tasks per page">${PER_PAGE.map(n=>`<option value="${n}" ${n===this.per?"selected":""}>${n}</option>`).join("")}</select> per page</label>`}
    const todo=shown.filter(toTreat),rest=shown.filter(t=>!toTreat(t));
    let note="",parts;
    if(!ts.length){note=EMPTY[seg]||"Nothing here.";
      const recent=seg==="@done"?[]:all.filter(t=>inProf(t)&&inBy(t)&&GROUPS["@done"].includes(t.status)).slice(0,5);
      parts=recent.length?[{label:"Latest finished",items:recent}]:[]}
    else parts=todo.length&&rest.length&&seg!=="@todo"?[{label:"Needs you",items:todo},{label:"Others",items:rest}]:[{label:"",items:shown}];
    const shape=JSON.stringify([note,parts.map(p=>p.label)]);
    if(this.shape!==shape){this.shape=shape;
      el.innerHTML=(note?`<div class="empty soft">${esc(note)}</div>`:"")+parts.map(p=>`${p.label?`<div class="group">${esc(p.label)}</div>`:""}<div class="rows"></div>`).join("")}
    const byId=new Map(all.map(t=>[t.id,t]));
    const bind=r=>{const t=byId.get(+r.dataset.id);
      /* le choix vaut pour toutes les lignes et survit au rafraîchissement ; « Mon Claude » n'existe que pour Anthropic.
         Les pickers (recherche + modèles + pin) suivent leur select principal, launch comme décision. */
      const syncRowPickers=row=>{row.querySelectorAll("span.opick").forEach(box=>{
        const main=mainSelOf(box);if(!main)return;const v=main.value;
        const isPick=v===OR_CHOOSE||v===OC_CHOOSE||v===DEC_CHOOSE;box.hidden=!isPick;
        if(isPick){const prov=box.dataset.ns==="dec"?"or":v===OC_CHOOSE?"oc":"or";
          box.dataset.prov=prov;if(box.dataset.ns!=="dec")box.dataset.ns=prov;
          const sel=box.querySelector("select.omodel");
          fillPicker(box,sel&&sel.value||"")}syncPickerBox(box)});
        row.querySelectorAll("select[data-eng]").forEach(x=>{const mb=x.parentElement.querySelector("[data-mine]");if(mb)mb.closest("label.chk").style.display=MINE[x.value]?"":"none"})};
      r.querySelectorAll("select[data-eng],select[data-dec]").forEach(x=>x.onchange=()=>{
        if(x.matches("select[data-eng]")&&x.value!==OR_CHOOSE&&x.value!==OC_CHOOSE)rememberEngine(x.value);
        const mb=x.parentElement&&x.parentElement.querySelector("[data-mine]");
        if(mb)mb.closest("label.chk").style.display=MINE[x.value]?"":"none";
        const row=x.closest(".row");if(row)syncRowPickers(row)});
      r.querySelectorAll("span.opick").forEach(b=>{bindPicker(b)});syncRowPickers(r);
      r.querySelectorAll("button[data-pick]").forEach(b=>b.onclick=e=>{e.stopPropagation();const id=+b.dataset.pick;this.show(id);
        const s=document.querySelector(`dialog.taskmodal [data-eng="${id}"]`);if(s){s.focus();s.scrollIntoView({block:"nearest",behavior:"smooth"})}});
      r.querySelectorAll("button[data-ignore]").forEach(b=>b.onclick=async e=>{e.stopPropagation();const id=+b.dataset.ignore;
        const site=(t.detail||"").match(/https?:\/\/([^/\s]+)/);
        const msg=t.status==="a_valider"?(t.human||{}).skip_confirm:`Task #${id} carries on without ${site?site[1].replace(/^www\./,""):"this site"}: whatever was meant to happen there won't be done.`;
        if(!await confirmAsk(t.status==="a_valider"?"Skip this click?":"Skip this step?",msg,"Skip","bad"))return;
        b.disabled=true;
        try{say("");const r=await api("POST",`/api/tasks/${id}/ignore`);toast(r.message||"Step skipped","ok");
          const now=this.all.find(x=>x.id===id);if(now){now.status="en_cours";now.needs_human=false;now.detail=r.message||now.detail;now.updated_at=Date.now()/1000}this.render()}
        catch(x){say(x.message);b.disabled=false}});
      r.querySelectorAll("button[data-done]").forEach(b=>b.onclick=async e=>{e.stopPropagation();const id=+b.dataset.done;b.disabled=true;
        try{say("");const r=await api("POST",`/api/tasks/${id}/done`);toast(r.message||"Noted: the AI picks the task back up","ok");
          const now=this.all.find(x=>x.id===id);if(now){now.status="en_cours";now.needs_human=false;now.detail=r.message||now.detail;now.updated_at=Date.now()/1000}this.render()}
        catch(x){say(x.message);b.disabled=false}});
      r.querySelectorAll("button[data-sendback]").forEach(b=>b.onclick=e=>{e.stopPropagation();const id=+b.dataset.sendback;this.show(id);   /* la consigne de la tâche ouverte, prête à écrire */
        setTimeout(()=>{const ta=document.querySelector(`dialog.taskmodal form[data-follow="${id}"] textarea`);if(ta){ta.scrollIntoView({block:"center",behavior:"smooth"});ta.focus()}},60)});
      r.querySelectorAll("button[data-finish]").forEach(b=>b.onclick=async e=>{e.stopPropagation();const id=+b.dataset.finish;
        if(t.status==="a_valider"&&!await confirmAsk(`${H(t).done||"Done"}?`,`Task #${id}: ${H(t).confirm||"the task will finish."}`,"Yes, finish it"))return;
        b.disabled=true;
        try{say("");const r=await api("POST",`/api/tasks/${id}/finish`);toast(r.message||"The task is finishing","ok");
          const now=this.all.find(x=>x.id===id);if(now){now.wish="termine";now.updated_at=Date.now()/1000}this.render()}
        catch(x){say(x.message);b.disabled=false}});
      r.querySelectorAll("button[data-stop],button[data-delete]").forEach(b=>b.onclick=async e=>{e.stopPropagation();
        const id=+(b.dataset.stop||b.dataset.delete),del=!!b.dataset.delete;
        if(del&&!await confirmAsk(`Delete task #${id}?`,"Its timeline, screenshots and files will be erased.","Delete","bad"))return;
        if(!del&&!await confirmAsk(`Stop task #${id}?`,"The running Claude and steps are killed; the task ends up “cancelled”.","Stop","bad"))return;
        b.disabled=true;
        try{say("");await api(del?"DELETE":"POST",del?`/api/tasks/${id}`:`/api/tasks/${id}/stop`);
          const now=this.all.find(x=>x.id===id);if(now){now.wish=del?"delete":"stop";now.updated_at=Date.now()/1000}this.render()}
        catch(x){say(x.message);b.disabled=false}});
      r.querySelectorAll("button[data-launch]").forEach(b=>b.onclick=async e=>{e.stopPropagation();b.disabled=true;
        try{say("");const id=b.dataset.launch,quick="quick"in b.dataset;   /* le bouton de la ligne : le modèle retenu, la décision de la tâche */
          let engine;
          if(quick)engine=eng;
          else{const panel=r.querySelector(".launch"),main=panel&&panel.querySelector(`[data-eng="${id}"]`);
            const om=panel&&[...panel.querySelectorAll("span.opick")].find(s=>s.dataset.ns!=="dec");
            const picked=resolveEngine(main?main.value:eng,om&&om.querySelector("select.omodel").value);
            if(main&&(main.value===OR_CHOOSE||main.value===OC_CHOOSE)&&!picked)throw new Error("Choose a model");
            engine=withMine(picked,r.querySelector(`[data-mine="${id}"]`)?.checked);
            if(isDyn(engine))store.set(engine.startsWith("opencode/")?"launch-omodel-oc":"launch-omodel-or",engine)}
          const decSel=quick?null:r.querySelector(`[data-dec="${id}"]`);
          let dec=decSel?decSel.value:"";
          if(decSel&&dec===DEC_CHOOSE){const dm=[...r.querySelectorAll("span.opick")].find(s=>s.dataset.ns==="dec");
            dec=resolveDecision(dec,dm&&dm.querySelector("select.omodel").value);
            if(!dec)throw new Error("Choose a model for the clicks");
            if(isOR(dec))store.set("decision-omodel",dec)}
          const depSel=quick?null:r.querySelector(`[data-depth="${id}"]`);
          await api("POST",`/api/tasks/${id}/launch`,{engine,...(decSel?{decision:dec}:{}),...(depSel?{depth:depSel.value}:{})});rememberEngine(engine);
          const now=this.all.find(x=>x.id===+id);if(now){now.launch="demandee";now.launch_engine=engine;now.launch_at=Date.now()/1000;if(decSel)now.decision_engine=dec;if(depSel)now.depth=depSel.value}this.render()}
        catch(x){say(x.message);b.disabled=false}});
      bindFollow(r,(id,engine,back)=>{const now=this.all.find(x=>x.id===id);if(now){if(now.launch!=="en_cours"){now.launch="demandee";now.launch_at=Date.now()/1000}now.launch_engine=engine;now.followup="…";
        if(back){now.status="en_cours";now.needs_human=false;now.human=null;now.updated_at=Date.now()/1000}}this.render()});
      /* la ligne est un bouton : Entrée ou Espace la déplient comme un clic */
      const ln=r.querySelector(".line");
      if(ln){ln.onkeydown=e=>{if(e.target===e.currentTarget&&(e.key==="Enter"||e.key===" ")){e.preventDefault();e.currentTarget.click()}};
        ln.onclick=()=>this.show(t.id)};   /* la ligne ouvre la tâche dans une modale */
      const pv=r.querySelector("details[data-prev]");if(pv){pv.ontoggle=()=>{if(pv.open){prevOpen.add(t.id);previous(t.id,pv.querySelector(".prevs"))}else prevOpen.delete(t.id)};if(pv.open)previous(t.id,pv.querySelector(".prevs"))}
      const tb=r.querySelector("button[data-tlopen]");if(tb)tb.onclick=e=>{e.stopPropagation();timelineModal(t.id)};   /* la chronologie s'ouvre dans une modale */
      r.querySelectorAll("details[data-adv]").forEach(a=>a.ontoggle=()=>{a.open?advOpen.add(a.dataset.adv):advOpen.delete(a.dataset.adv)});
      const o=r.querySelector(`[data-out="${t.id}"]`);if(o)taskOutput(t,o)};   /* une ligne (re)dessinée : ses données typées */
    [...el.querySelectorAll(".rows")].forEach((box,i)=>patch(box,parts[i].items.map(t=>({key:String(t.id),html:row(t)})),bind));
    /* la tâche ouverte : une modale, redessinée comme une ligne (patch garde la saisie en cours et ce qui est déplié) */
    const sid=[...this.open].pop(),st=sid!=null&&byId.get(sid);
    if(st){if(!this.modal||!this.modal.d.isConnected){const d=document.createElement("dialog");d.className="taskmodal";
        d.innerHTML=`<div class="tmbar"><button class="btn ghost" type="button" data-close aria-label="Close">Close</button></div><div class="tmbody"></div>`;
        document.body.append(d);this.modal={d,box:d.querySelector(".tmbody")};
        d.querySelector("[data-close]").onclick=()=>d.close();
        d.addEventListener("click",e=>{if(e.target===d)d.close()});
        d.addEventListener("close",()=>{this.open.clear();this.modal=null;d.remove();this.render()});
        d.showModal()}
      patch(this.modal.box,[{key:String(st.id),html:`<div class="row tm ${st.needs_human?"needs":""}" data-id="${st.id}"><div class="mhead">${head(st)}</div>${more(st)}</div>`}],bind)}
    else if(this.modal&&this.modal.d.open)this.modal.d.close();
    if(tlModal&&tlModal.d.isConnected)timeline(tlModal.id,tlModal.ul);   /* la chronologie ouverte suit chaque rendu */
  }
}
const KIND={consigne:"prompt",launch:"Claude",session:"Claude",status:"status",note:"note",result:"result",jev:"jev step",read:"reading",decision:"decision",run:"pilot"};
const ACT={read:"read",jev:"act",a_valider:"to review",done:"result proposed",ask:"hands back"};
const ACTC={read:"en_cours",jev:"en_cours",a_valider:"a_valider",done:"termine",ask:"en_attente"};
const RUN={proposed:"result proposed",human:"a person must act",escalate:"hands back to Claude",error:"error"};
const RUNC={proposed:"termine",human:"a_valider",escalate:"en_attente",error:"echec"};
const NEED={login:"login needed",captcha:"captcha","2fa":"2FA code",blocked:"site blocked"};
/* l'IP de sortie d'une étape sur le proxy résidentiel (rien sur l'IP de la machine) */
function ipNote(ips){if(typeof ips==="number")return ips?` · ${plural(ips,"IP")}`:"";   /* une lecture en plusieurs voies ne donne que leur nombre */
  ips=(Array.isArray(ips)?ips:[]).filter(Boolean);
  return ips.length?` · IP <code title="Exit IP measured from the browser (this PC's or the residential proxy's)">${esc(ips.slice(0,3).join(", "))}${ips.length>3?` +${ips.length-3}`:""}</code>`:""}
function jevEvent(m){try{const v=JSON.parse(m);return v&&typeof v==="object"?v:null}catch(e){return null}}
/* the reasons and verdicts the autopilot (admin run) writes in English: shown in plainer words, the raw text in a tooltip */
const EN_TEXT=[[/^the model asks:\s*/i,"the model asks: "],[/^no page prepared\b/i,"no page prepared"],[/^budget (exhausted|reached|spent)\b/i,"budget used up"],
  [/^(max|too many) (steps|decisions)( reached)?\b/i,"step limit reached"],[/^(result|proposal) proposed\b/i,"result proposed"],[/^human needed\b/i,"a person must act"],
  [/^(login|sign-?in) (required|needed)\b/i,"login needed"],[/^captcha\b/i,"captcha"],[/^blocked\b/i,"blocked"],[/^time ?out\b/i,"timed out"],[/^nothing (useful )?to do\b/i,"nothing useful to do"],
  [/^done\b/i,"done"],[/^error:?\s*/i,"error: "],[/^refused:?\s*/i,"refused: "]];
export function enText(t){t=String(t||"");for(const[r,f]of EN_TEXT)if(r.test(t))return t.replace(r,f);return t}
const enSpan=t=>{const f=enText(t);return f===t?esc(t):`<span title="${esc(t)}">${esc(f)}</span>`};
/* Lines the code stored in French before the back-office went English (journal notes, human-step details, launch lines):
   shown in English at display time. Only the FIXED start of a line is rewritten, never what follows it (a result, his
   instruction, a model's sentence, a site's text); a line that is not known stays as it is. New rows are written in English. */
const STEP_EN={connexion:"login",captcha:"captcha","code 2fa":"2FA code","site bloqué":"blocked site"},WAY_EN={"ip de la machine":"this PC's IP","proxy résidentiel":"residential proxy"};
const stepEn=w=>STEP_EN[w.toLowerCase()]||w,wayEn=w=>WAY_EN[w.toLowerCase()]||w,STEPS="connexion|captcha|code 2FA|site bloqué",WAYS="proxy résidentiel|IP de la machine",Q="«\\s*(.*?)\\s*»";
const nPages=n=>plural(+n,"page");
/* where a request came from, as older rows stored it (« le back-office », « la page de reprise »…) */
const srcEn=s=>String(s).replace(/^le back-office$/i,"the back-office").replace(/^le terminal$/i,"the terminal").replace(/^la page de reprise$/i,"the take-over page").replace(/^la planification #(\d+)$/i,"schedule #$1");
const DAY_EN={dimanche:"Sunday",lundi:"Monday",mardi:"Tuesday",mercredi:"Wednesday",jeudi:"Thursday",vendredi:"Friday",samedi:"Saturday"};
const cronEn=d=>d.replace(/^une fois$/,"once").replace(/^chaque minute$/,"every minute").replace(/^toutes les (\d+) minutes$/,"every $1 minutes").replace(/^chaque heure à (:\d\d)$/,"every hour at $1")
  .replace(/^toutes les (\d+) h à (:\d\d)$/,"every $1 h at $2").replace(/^chaque jour à (\S+)$/,"every day at $1").replace(/^du lundi au vendredi à (\S+)$/,"Monday to Friday at $1")
  .replace(/^le (\d+) de chaque mois à (\S+)$/,"on day $1 of every month at $2").replace(/^le week-end à (\S+)$/,"weekends at $1").replace(/^chaque (dimanche|lundi|mardi|mercredi|jeudi|vendredi|samedi) à (\S+)$/,(m,w,t)=>`every ${DAY_EN[w]} at ${t}`);
const EV=[
  /* status details (the word before them, « en_cours », is shown through TASK) */
  [new RegExp(`^(${STEPS}) faite à la main(?: sur (\\S+))?`,"i"),(m,w,s)=>`${stepEn(w)} done by hand${s?` on ${s}`:""}`],
  [new RegExp(`^(${STEPS}) ignorée(?: sur (\\S+))? : la tâche continue sans ce site`,"i"),(m,w,s)=>`${stepEn(w)} skipped${s?` on ${s}`:""}: the task goes on without this site`],
  [new RegExp(`^clic(?:\\s*${Q}| final) ignoré par toi : rien n'est envoyé`,"i"),(m,c)=>`${c?`click “${c}”`:"final click"} skipped by you: nothing is sent`],
  [new RegExp(`^clic\\s*${Q} fait à la main`,"i"),"click “$1” done by hand"],[/^dernier clic fait à la main/i,"last click done by hand"],[/^résultat validé par toi/i,"result approved by you"],
  [/^session (\S+) retrouvée/i,"session $1 found again"],[/^session (\S+) toujours absente/i,"session $1 still missing"],
  [/^résultat proposé par le pilote : à vérifier/i,"result proposed by the pilot: to check"],[/^reprise par le pilote/i,"resumed by the pilot"],[/^reprise : nouvelle consigne/i,"resumed: new instruction"],
  [new RegExp(`^reprise après (${STEPS}) \\((.*)\\)$`,"i"),(m,w,d)=>`resumed after ${stepEn(w)} (${/^faite à la main$/i.test(d)?"done by hand":d})`],
  [/^arrêtée à la demande/i,"stopped on request"],[/^sur (\S+)$/i,"on $1"],
  [/^Abandonnée : la machine a redémarré pendant la tâche \(dernière activité le (.*?)\), plus rien ne la pilotait\. Rouvre-la \(admin task set (\d+) en_cours\) ou recrée-la\./i,
    "Abandoned: the machine restarted during the task (last activity on $1), nothing was driving it any more. Reopen it (admin task set $2 en_cours) or create it again."],
  /* launch lines */
  [/^Demandé depuis (.+?) : /i,(m,w)=>`Requested from ${srcEn(w)}: `],[/^Relancé depuis (.+?) : /i,(m,w)=>`Restarted from ${srcEn(w)}: `],[/^Pas de relance automatique : /i,"No automatic restart: "],
  [/^Le run reprendra à la fin de son tour \((.*)\)$/i,(m,w)=>`The run will take it up at the end of its turn (${srcEn(w)})`],
  [/^Lancé sur le PC \((.*)\)( en reprenant sa session|, nouvelle session)?$/i,(m,e,h)=>`Started on the PC (${e})${h?/reprenant/.test(h)?", resuming its session":", new session":""}`],
  [/^Consigne retentée une fois après une exécution en erreur/i,"Instruction tried again once after a run that failed"],
  [/^Le run s'est arrêté sans rendre compte \(journal : (.*)\)/i,"The run stopped without reporting back (log: $1)"],
  [/^Lancement Claude annulé : tâche (\S+)/i,(m,s)=>`Claude launch cancelled: task ${TASK[s]||s}`],[/^Le run n'a pas pu démarrer : /i,"The run could not start: "],[/^Run en erreur : /i,"Run failed: "],
  [/^Coupure internet pendant le run : il est relancé dès que la connexion revient \((\d+\/\d+)\)/i,"Internet went down during the run: it starts again as soon as the connection is back ($1)"],
  [/^(.{1,60}?) : (fini|arrêté à la demande|erreur \(code (\d+)\)|arrêté au bout de ([\d.,]+) min \(niveau ([^)]*)\)) en ([\d.,]+) s(?:, (\d+) tours)?(?:, coût ([\d.,]+) \$)?( · reprendre au terminal : )?/i,
    (m,n,w,code,min,lvl,s,turns,cost,res)=>`${n}: ${code?`error (code ${code})`:min?`stopped after ${min} min (level ${lvl})`:/^fini$/i.test(w)?"finished":"stopped on request"} in ${s} s${turns?`, ${plural(+turns,"turn")}`:""}${cost?`, cost $${cost}`:""}${res?" · resume in the terminal: ":""}`],
  /* notes */
  [/^Coupure internet pendant l'étape : on attend la connexion \(jusqu'à (\S+) min\)/i,"Internet went down during the step: waiting for the connection (up to $1 min)"],
  [/^Connexion revenue après (\d+) s : l'étape est refaite/i,"Connection back after $1 s: the step is done again"],
  [/^Connexion revenue après (\d+) s : les (\d+) page\(s\) sont relues/i,(m,s,n)=>`Connection back after ${s} s: ${+n===1?"the page is":`the ${n} pages are`} read again`],
  [/^Coupure internet pendant la lecture : (\d+) page\(s\) non lue\(s\), on attend la connexion \(jusqu'à (\S+) min\)/i,(m,n,t)=>`Internet went down during the read: ${nPages(n)} not read, waiting for the connection (up to ${t} min)`],
  [/^Coupure internet : abandon, (.*) \(la connexion ne revient pas\)$/i,(m,w)=>`Internet is down: giving up, ${w.replace(/(\d+) page\(s\) non lue\(s\)/,(x,n)=>`${nPages(n)} not read`)} (the connection does not come back)`],
  [/^Éclaireur : (\S+) se lit sans compte sur le proxy : la suite est lue en parallèle, une IP résidentielle par page/i,"Scout: $1 reads fine without an account on the proxy: the rest is read in parallel, one residential IP per page"],
  [/^Terminal : /i,"Terminal: "],[/^Image : échec \(/i,"Image: failed ("],[/^Dépôt de fichier : échec \(/i,"File upload: failed ("],[/^Saisie : échec \(/i,"Typing: failed ("],
  [/^Image générée : (.*?) \((.*)\)$/i,(m,n,d)=>`Image generated: ${n} (${d.replace(/(\d+(?:\.\d+)?) \$/,"$$$1").replace(/coût inconnu/,"cost unknown")})`],
  [/^Fichier déposé dans la page : /i,"File placed in the page: "],
  [new RegExp(`^Clic final demandé par l'utilisateur : ${Q} \\(il a dit : «\\s*(.*?)\\s*»\\)$`,"is"),"Final click requested by the user: “$1” (they said: “$2”)"],
  [new RegExp(`^Clic dans la page : ${Q}`,"i"),"Click in the page: “$1”"],[new RegExp(`^Option choisie dans la page : ${Q}`,"i"),"Option chosen in the page: “$1”"],
  [/^Texte saisi dans la page \((\d+) caractères, (.*)\)$/i,"Text typed in the page ($1 characters, $2)"],
  [/^a_valider refusé au pilote : aucune page préparée ouverte/i,"Review request refused to the autopilot: no prepared page is open"],
  [/^Sortie : pas encore décidée \((.*?)\) : copie du profil en attendant la première adresse/i,"Internet exit: not decided yet ($1): profile copy until the first address"],
  [new RegExp(`^Sortie : (${WAYS}) \\((.*?)\\)( ; la copie provisoire du profil est abandonnée)?$`,"i"),(m,w,why,c)=>`Internet exit: ${wayEn(w)} (${why})${c?"; the temporary profile copy is dropped":""}`],
  [/^Sortie : retour sur l'IP de la machine \((.*)\)$/i,"Internet exit: back on this PC's IP ($1)"],
  [new RegExp(`^Sortie corrigée : le navigateur (\\S+) sort par (${WAYS}), et non par (${WAYS}) comme noté : la chronologie dit ce qui se passe`,"i"),(m,n,a,b)=>`Internet exit corrected: browser ${n} goes out through ${wayEn(a)}, not ${wayEn(b)} as noted: the timeline says what really happens`],
  [/^Sortie choisie : IP de la machine ; le navigateur de la tâche sortait en réalité par le proxy, sa copie est abandonnée et la prochaine lecture en fait une sur l'IP de la machine/i,
    "Internet exit chosen: this PC's IP; the task's browser was actually going out through the proxy, its copy is dropped and the next read makes a new one on this PC's IP"],
  [/^Sortie choisie : (.*?) ; la copie sur l'IP de la machine est abandonnée, la prochaine lecture décide de nouveau/i,(m,l)=>`Internet exit chosen: ${wayEn(l)}; the copy on this PC's IP is dropped, the next read decides again`],
  [new RegExp(`^Sortie choisie : (${WAYS})$`,"i"),(m,w)=>`Internet exit chosen: ${wayEn(w)}`],
  [new RegExp(`^Sortie mesurée : (\\S+) \\((${WAYS})\\)$`,"i"),(m,ip,w)=>`Internet exit measured: ${ip} (${wayEn(w)})`],
  [/^Sortie mesurée : (\S+) : ATTENTION, le navigateur est réglé sur le proxy résidentiel mais sort par l'IP de la machine/i,"Internet exit measured: $1: WARNING, the browser is set to the residential proxy but goes out through this PC's IP"],
  [/^Sortie mesurée : (\S+) : ATTENTION, ce n'est pas l'IP de la machine alors que ce navigateur n'a pas de proxy \(VPN ou autre sortie \?\)/i,"Internet exit measured: $1: WARNING, this is not this PC's IP although this browser has no proxy (VPN or another exit?)"],
  [/^Copie du navigateur arrêtée : aucune activité depuis (.*?) \(elle se rallume à la prochaine commande sur la tâche\)/i,(m,t)=>`Browser copy stopped: no activity for ${t.replace(/ j$/," d")} (it wakes up again on the next command on the task)`],
  [/^Copie du navigateur rallumée pour une commande/i,"Browser copy woken up for a command"],[/^Reprise sur (téléphone|PC) : /i,(m,w)=>`Take-over on ${/^pc$/i.test(w)?"PC":"phone"}: `],
  [/^Planifiée \(#(\d+)\) : (.*)$/i,(m,n,d)=>`Scheduled (#${n}): ${cronEn(d)}`],[/^Niveau : (\S+)$/i,(m,v)=>`Level: ${DEPTH_FR[v]||v}`],[/^Niveau : /i,"Level: "],
  [/^Arrêt demandé depuis (.+)$/i,(m,w)=>`Stop requested from ${srcEn(w)}`],[/^Suppression demandée depuis (.+)$/i,(m,w)=>`Deletion requested from ${srcEn(w)}`],[/^Créée depuis une demande en langage naturel \((.*)\)/i,(m,w)=>`Created from a plain-language request (${srcEn(w)})`],
  /* cookie syncs */
  [/^(\d+) cookie\(s\) du profil (\S+) repris dans la copie/i,"$1 cookie(s) of profile $2 copied into the task's copy"],[/^cookies du profil non repris : /i,"profile cookies not copied: "],
  [/^cookie\(s\) de connexion appris : /i,"login cookie(s) learned: "],[/^(\d+) cookie\(s\) rapatrié\(s\) vers le profil (\S+)/i,"$1 cookie(s) copied back to profile $2"],[/^rapatriement impossible : /i,"copy back failed: "],
  [/^rien à rapatrier \(tâche sans copie\)/i,"nothing to copy back (task without a copy)"],
  [/^la copie de la tâche n'existe plus : rien à rapatrier \(connecte-toi sur le profil lui-même\)/i,"the task's copy no longer exists: nothing to copy back (log in on the profile itself)"],
  [/^profil arrêté : cookies de la copie non rapatriés, elle part avec la tâche ; connecte-toi sur le profil lui-même/i,"profile stopped: the copy's cookies were not copied back and the copy goes away with the task; log in on the profile itself"],
  [/^profil arrêté : démarre-le \(admin profile start\) puis relance `admin task sync` avant la fin de la tâche/i,"profile stopped: start it (admin profile start), then run `admin task sync` before the task ends"]];
const EV_CONSIGNE=[[/^Depuis (.+?) \((.*?)\) : /i,(m,w,e)=>`From ${srcEn(w)} (${e}): `]],
  EV_SESSION=[[/^session Claude du terminal · reprendre : /i,"Claude session from the terminal · resume: "]],
  EV_RESULT=[[/^\[(valeur|liste|fiche|fichiers|action|verdict)\]/i,(m,l)=>`[${{valeur:"value",liste:"list",fiche:"record",fichiers:"files"}[l.toLowerCase()]||l.toLowerCase()}]`],[/^\(proposé par le pilote\)/i,"(proposed by the pilot)"]];
const cap=(m,o)=>/^[A-ZÉÀ]/.test(m)?o.charAt(0).toUpperCase()+o.slice(1):o;
/* old rows only: the fixed French phrases the engine used to write inside its own lines (reasons, errors); his words, a site's labels
   and what a model wrote are never in this list */
const LANG_EN={chinois:"Chinese",japonais:"Japanese","coréen":"Korean",anglais:"English",espagnol:"Spanish",allemand:"German",italien:"Italian",portugais:"Portuguese",russe:"Russian",arabe:"Arabic","néerlandais":"Dutch",polonais:"Polish",turc:"Turkish",vietnamien:"Vietnamese","thaï":"Thai","indonésien":"Indonesian",hindi:"Hindi","hébreu":"Hebrew"};
const FRAG=[
  [/\(sur ([^\s()]+)\)/g,"(on $1)"],
  [/\bchoisi sur la tâche\b/g,"chosen on the task"],[/\blecture sans compte sur ([^:()]+?) : navigateur vierge, IP résidentielle à part/g,"read without an account on $1: blank browser, separate residential IP"],
  [/\ble profil sort toujours par le proxy résidentiel \(profil --proxy\)/g,"the profile always goes out through the residential proxy (--proxy profile)"],
  [/\btâche sur le navigateur du profil lui-même\b/g,"task on the profile's own browser"],
  [/\bnavigateur vierge sur l'IP de la machine, rien du profil --proxy ne quitte son proxy/g,"blank browser on this PC's IP, nothing of the --proxy profile leaves its proxy"],
  [/\ble profil a un compte sur ([^()]+?)(?=\)|$)/g,"the profile has an account on $1"],[/\baucun site connu pour la tâche\b/g,"no known site for the task"],
  [/\bcopie du profil en attendant la première adresse\b/g,"profile copy until the first address"],[/\bretour sur l'IP de la machine\b/g,"back on this PC's IP"],
  [/\berreur du proxy résidentiel\b/g,"residential proxy error"],[/\bdemande une connexion\b/g,"asks for a login"],
  [/\béclaireur sur ([^:()]+?) : le profil y a un compte, mais une page est d'abord lue sans compte sur un navigateur vierge \(IP résidentielle à part\)/g,"scout on $1: the profile has an account there, but a page is first read without one on a blank browser (separate residential IP)"],
  [/\baction à préparer \(--mode act, jev --keep\) : elle se fait au nom du profil/g,"action to prepare (--mode act, jev --keep): it is done as the profile"],
  [/\baucun champ modifiable « ?(.*?) ?» dans la page/g,"no editable field “$1” in the page"],[/\baucun champ modifiable dans la page/g,"no editable field in the page"],
  [/\baucun champ fichier dans la page : donne --click avec le libellé du bouton qui ajoute un fichier/g,"no file field in the page: give --click with the label of the button that adds a file"],
  [/\baucun bouton visible « ?(.*?) ?» dans la page/g,"no visible button “$1” in the page"],
  [/\ble champ trouvé ne prend pas le focus : donne --field avec son libellé ou son texte d'aide/g,"the field found does not take focus: give --field with its label or help text"],
  [/\(champ fichier de la page\)/g,"(the page's file field)"],[/\(sélecteur ouvert par « ?(.*?) ?»\)/g,"(file picker opened by “$1”)"],
  [/^Option de liste choisie \(script CDP\) : « ?(.*?) ?»/,"List option chosen (CDP script): “$1”"],
  [/\bversion mobile non rechargée \(saisie en cours\)/g,"mobile version not reloaded (typing in progress)"],[/\bversion mobile non rechargée \(déjà en version mobile\)/g,"mobile version not reloaded (already on the mobile version)"],
  [/\bversion mobile du site rechargée en ([\d.,]+) s\b/g,"the site's mobile version reloaded in $1 s"],
  [/\bpage en (\S+) traduite en français \((\d+) textes? envoyés?, (\d+) appels?, ([\d.,]+) s pour la page, ([\d.,]+) \$/g,(m,l,t,c,sec,usd)=>`page in ${LANG_EN[l.toLowerCase()]||l} translated into French (${t} text${+t===1?"":"s"} sent, ${c} call${+c===1?"":"s"}, ${sec} s for the page, $${usd}`],
  [/^Clic final fait à la main\b/i,"Final click done by hand"],[/^clic final fait à la main\b/i,"final click done by hand"],[/^(reprise après [^(]*)\(sur (\S+)\)$/i,(m,a,u)=>`${a.replace(/^reprise après (connexion|captcha|code 2FA|site bloqué)/i,(x,w)=>"resumed after "+stepEn(w))}(on ${u})`]
];
const fragEn=h=>{for(const[r,f]of FRAG)h=h.replace(r,f);return h};
function evText(kind,msg){msg=String(msg??"");const nl=msg.indexOf("\n"),head=nl<0?msg:msg.slice(0,nl),tail=nl<0?"":msg.slice(nl),lead=head.match(/^\s*/)[0];let h=head.slice(lead.length);
  const rules=kind==="consigne"?EV_CONSIGNE:kind==="session"?EV_SESSION:kind==="result"?EV_RESULT:EV;
  for(const[r,f]of rules)if(r.test(h)){h=h.replace(r,(m,...a)=>cap(m,typeof f==="function"?f(m,...a):f.replace(/\$(\d)/g,(_,i)=>a[i-1]??"")));break}
  if(kind==="status"||kind==="note")h=h.replace(/\s\(depuis ([^()]+)\)$/,(_,s)=>` (from ${srcEn(s)})`);
  if(kind!=="result"&&kind!=="consigne"&&kind!=="prompt")h=fragEn(h);
  else if(kind==="result")h=h.replace(/^Fait à la main par toi\b/,"Done by hand by you");
  return lead+h+tail}
/* la chronologie d'une tâche dans une modale : elle défile seule, la liste derrière reste en place */
function timelineModal(id){
  const d=document.createElement("dialog");d.className="tlmodal";
  d.innerHTML=`<form method="dialog"><div class="head"><h3>Timeline · #${id} <span class="n"></span></h3><button class="btn ghost" value="cancel" formnovalidate aria-label="Close">Close</button></div>
    <div class="tlbody"><ul class="tl" data-ev="${id}"></ul></div></form>`;
  document.body.append(d);const ul=d.querySelector("ul");tlModal={id,ul,d};
  d.addEventListener("close",()=>{if(tlModal&&tlModal.d===d)tlModal=null;d.remove()});
  d.addEventListener("click",e=>{if(e.target===d)d.close()});
  d.showModal();timeline(id,ul)}
/* la chronologie d'une tâche dans el (un <ul class="tl">) */
const clampOpen=new Set();
export async function timeline(id,el){const es=await get(`/api/tasks/${id}/events`);
  if(!el.isConnected)return;
  el.onclick=ev=>{const c=ev.target.closest(".clamp");if(!c||ev.target.closest("a"))return;ev.stopPropagation();
    c.classList.toggle("open");c.classList.contains("open")?clampOpen.add(c.dataset.ck):clampOpen.delete(c.dataset.ck)};
  tlCount.set(id,es.length);const n=plural(es.length,"step"),h=el.closest("dialog")?.querySelector("h3 .n");if(h)h.textContent=n;document.querySelectorAll(`button[data-tlopen="${id}"]`).forEach(b=>b.textContent=`Timeline · ${n}`);
  el.innerHTML=es.map(e=>{try{return line(id,e)}catch(x){console.warn("timeline",e,x);return`<li><div><span class="when">${esc(new Date(e.ts*1000).toLocaleTimeString("en-GB"))}</span><b>${esc(KIND[e.kind]||e.kind)}</b> <span class="note">${esc(String(e.message).slice(0,300))}</span></div></li>`}}).join("")||'<li class="note">nothing yet</li>'}
/* une ligne de la chronologie : une ligne qui ne se dessine pas ne doit pas emporter les autres */
function line(id,e){const when=`<span class="when">${esc(new Date(e.ts*1000).toLocaleTimeString("en-GB"))}</span>`;
    const j=["jev","read","decision","run"].includes(e.kind)?jevEvent(e.message):null;
    /* a status is written in plain words (« en_attente » → « waiting ») and the older French lines in English (evText); a long
       text (Claude's summary) takes two lines, a click opens it (all of it stays in the page: Ctrl+F finds it) */
    if(!j){const m=e.kind==="result"?evText("result",flat(e.message)):e.kind==="status"?String(e.message).replace(/^(\w+)([\s\S]*)$/,(_,w,r)=>(TASK[w]||w)+evText("status",r)):evText(e.kind,e.message);
      const k=`${id}:${e.ts}`;return`<li><div class="${m.length>180?`clamp ${clampOpen.has(k)?"open":""}`:""}" data-ck="${k}" title="${m.length>180?"Click: show all / collapse":""}">${when}<b>${esc(KIND[e.kind]||e.kind)}</b> <span class="note">${esc(m)}</span></div></li>`}
    const shot=j.shot?`<a href="/api/shots/${id}/${encodeURIComponent(j.shot)}" target="_blank" rel="noopener"><img loading="lazy" alt="page at the end of the step" src="/api/shots/${id}/${encodeURIComponent(j.shot)}" onerror="this.parentNode.remove()"></a>`:"";
    if(e.kind==="decision"){const t=j.target||{},act=j.action;
      const what=act==="read"?(t.urls||[]).map(u=>`<code>${esc(u)}</code>`).join(" · "):act==="jev"?`<code>${esc(t.url||"")}</code> · ${esc(t.goal||"")}`:"";
      return`<li class="j"><div class="tx"><div>${when}<b>decision ${esc(j.n||"")}</b> <span class="pill ${act?ACTC[act]||"en_cours":"echec"}">${esc(act?ACT[act]||act:"refused")}</span> <span class="note">${enSpan(j.why||"")}${j.model?` · ${esc(j.model)}`:""}${j.fallback?" (fallback)":""}${secs(j.ms)}</span></div>
        <div class="acts">${what}${what?" · ":""}${enSpan(j.outcome||"")}${(j.refused||[]).length?` · <span style="color:var(--warn)">${plural(j.refused.length,"proposal")} refused: ${esc(j.refused[j.refused.length-1])}</span>`:""}${j.converted?" · irreversible action: stopped, waiting for your click":""}</div></div></li>`}
    if(e.kind==="run"){
      if(j.phase==="start")return`<li><div>${when}<b>autopilot started</b> <span class="note">mode: ${j.mode==="act"?"acting":"reading"} · sites: ${esc((j.sites||[]).join(", "))}${j.resumed?" · resumed":""}${j.hint?` · instruction: ${esc(j.hint)}`:""}</span></div></li>`;
      return`<li><div>${when}<b>autopilot finished</b> <span class="pill ${RUNC[j.run]||"echec"}">${esc(RUN[j.run]||j.run||"?")}</span> <span class="note">${plural(j.decisions||0,"decision")} · ${plural(j.pages||0,"page")} · ${plural(j.steps||0,"jev step")}${j.cost_usd?` · cost ${esc(usd(j.cost_usd)||"$"+j.cost_usd)}`:""}${secs(j.ms)}${j.evidence_ok===false?' · <span style="color:var(--warn)">sources not read</span>':""}</span></div><div class="acts">${enSpan(j.reason||"")}</div></li>`}
    if(e.kind==="read"){const ps=j.pages||[];
      const v=j.needs?`<span class="pill ${j.needs==="blocked"?"bloque":esc(j.needs)}">${esc(NEED[j.needs]||j.needs)}</span>`
        :`<span class="pill ${j.error?"echec":"termine"}">${j.error?"error":"read"}</span>`;
      return`<li class="j"><div class="tx"><div>${when}<b>read without a model</b> ${v} <span class="note">${ps.length}/${j.asked||ps.length} page${(j.asked||ps.length)===1?"":"s"}${j.skipped?` · ${j.skipped} paused`:""}${secs(j.ms)}${ipNote(j.ips)}</span></div>
        <div class="acts">${ps.slice(0,6).map(x=>`<code>${esc(x.url)}</code>${x.error?` <span style="color:var(--bad)">${esc(x.error)}</span>`:""}`).join(" · ")}${ps.length>6?` · +${ps.length-6}`:""}${j.error?` · <span style="color:var(--bad)">${esc(j.error)}</span>`:""}</div></div>${shot}</li>`}
    const verdict=j.needs?`<span class="pill ${j.needs==="blocked"?"bloque":esc(j.needs)}">${esc(NEED[j.needs]||j.needs)}</span>`
      :`<span class="pill ${j.status==="done"?"termine":j.status==="blocked"?"echec":"en_cours"}">${esc(j.status==="done"?"done according to jev":j.status==="blocked"?"nothing useful to do":j.status||"?")}</span>`;
    return`<li class="j"><div class="tx"><div>${when}<b>jev step</b> ${verdict} <span class="note">${plural(j.calls||0,"call")}${secs(j.ms)}${ipNote([j.ip])}</span></div>
      ${j.goal?`<div class="note"><span class="lbl" title="The instruction exactly as it was given to jev, in its own language">goal given to jev:</span> ${esc(j.goal)}</div>`:""}
      <div class="acts">${(j.actions||[]).length?"actions: "+j.actions.map(a=>esc(a)).join(" → "):"no action"} · <code>${esc(j.url||j.start||"")}</code>${j.error?` · <span style="color:var(--bad)" title="${esc(j.error)}">${esc(enText(j.error))}</span>`:""}</div></div>${shot}</li>`}

/* ---- santé, sites en pause ---- */
/* h = /api/health ; renvoie le niveau ("", "warn", "bad") et le contenu du bandeau */
/* what admin doctor says is shown as received: doctor.py writes English itself now (a result cached before that change, at most
   5 minutes old, still shows its French until the next check) */
const DOC_LEVEL={OK:"OK",WARN:"warning",FAIL:"failed"};
export function health(h){
  const age=h.reconciler_beat?h.now-h.reconciler_beat:null, rec=age===null?"bad":age>60?"bad":age>PC_SILENT_S?"warn":"";
  pulse.age=age;pulse.seen=true;
  const doc=h.doctor&&h.doctor.value, dl=doc?(doc.fail?"bad":doc.warn?"warn":""):"";
  const level=rec==="bad"||h.workers_error.length||dl==="bad"?"bad":rec||dl?"warn":"";
  const recText=age===null?"never seen (run admin daemon install)":age<15?"active":"silent for "+(age<60?Math.round(age)+" s":ago(h.reconciler_beat));
  /* three short lines; the shared IP and the diagnostic details fold away (one tap on a phone) */
  const dsum=doc?(doc.fail?plural(doc.fail,"failure"):doc.warn?plural(doc.warn,"warning"):"all good"):"";
  const copies=h.workers_copies||0;
  const open=`${plural(h.workers_running,"browser")} open${copies?` (${copies} for tasks)`:""}`;
  const short=`${plural(h.workers_running,"browser")}${copies?` (${copies} for tasks)`:""}`;
  const errors=h.workers_error.length?`<span><span class="dot bad"></span>${plural(h.workers_error.length,"browser")} with an error (${h.workers_error.map(w=>esc(w.name)).join(", ")})</span>`:"";
  const pending=h.pending&&h.pending.count?`<span title="Requests made here (run, stop, close) that the PC has not picked up yet"><span class="dot ${rec==="bad"?"bad":"warn"}"></span>${plural(h.pending.count,"request")} waiting, the oldest sent ${agoText(h.now-h.pending.oldest_s)}${rec==="bad"?": the PC is not answering, nothing will start":""}</span>`:"";
  /* au calme : une ligne, le détail au clic ; une panne (PC muet, navigateur en erreur, demande en attente) reste dehors */
  return{level,rec,recText,doc,dl,html:`<details><summary title="The PC's service starts the browsers and runs the tasks. Click for the details"><span class="dot ${level}"></span>${rec?"PC service: "+recText:"PC active"} · ${short}${dsum&&dsum!=="all good"?` · ${dsum}`:""}</summary><ul>
      <li title="The PC's service (admin daemon)">PC service: ${recText}</li>
      <li>${open}</li>
      ${h.public_ip?`<li title="Every identity goes out through this IP: a site that bans it blocks them all">Shared public IP: <b>${esc(h.public_ip)}</b></li>`:""}
      ${doc?`<li>Diagnostics: ${dsum} (admin doctor: ${plural(doc.checks,"check")}, ${agoText(h.doctor.updated)})</li>`:""}
      ${doc?doc.items.map(i=>`<li><b>${esc(DOC_LEVEL[i.level]||i.level)}</b> <span>${esc(i.what)}</span>${i.hint?` · <code>${esc(i.hint)}</code>`:""}</li>`).join(""):""}</ul></details>${errors}${pending}`}}
export const cooldowns=cs=>cs.length?`<div class="cool">${cs.map(c=>`<div><span><b>${esc(c.domain)}</b> refused us (${esc(String(c.reason).replace(/^une autre instance$/,"another instance"))}): paused, ${esc(left(c.until-Date.now()/1000))} left</span><button class="btn mini" type="button" data-uncool="${esc(c.domain)}" title="The site can be tried again right away (for every instance on this PC: there is a single IP). In a terminal: admin cooldown clear ${esc(c.domain)}">Lift pause</button></div>`).join("")}</div>`:"";
document.addEventListener("click",async e=>{const b=e.target.closest&&e.target.closest("button[data-uncool]");if(!b)return;e.stopPropagation();
  const site=b.dataset.uncool;
  if(!await confirmAsk(`Lift the pause on ${site}?`,"The site refused us a short while ago: trying again too soon can make the block last longer. The pause applies to every instance on this PC (there is a single IP).","Lift pause"))return;
  b.disabled=true;
  try{await api("DELETE",`/api/cooldowns/${encodeURIComponent(site)}`);const d=b.closest(".cool>div"),c=b.closest(".cool");if(d)d.remove();if(c&&!c.children.length)c.remove();toast(`Pause lifted for ${site}`,"ok")}
  catch(x){say(x.message);b.disabled=false}},true);

/* ---- titre de l'onglet et notifications : une tâche qui attend un humain ---- */
let seen=null;
function canNotify(){return"Notification"in window&&Notification.permission==="granted"}
export function notifButton(btn){const upd=()=>btn.hidden=!("Notification"in window)||Notification.permission!=="default";
  btn.onclick=async()=>{try{await Notification.requestPermission()}catch(e){}upd()};upd()}
export function watchTasks(all,title=(document.querySelector('meta[name="app-title"]')||{}).content||"browser-agents"){
  const due=all.filter(toTreat).length;   /* le même compte que la pastille « Needs you » */
  document.title=(due?`(${due}) `:"")+title;
  const wait=all.filter(t=>t.needs_human&&!t.quiet);   /* un essai ne notifie jamais */
  const now=new Map(wait.map(t=>[t.id,t.status]));
  if(seen&&canNotify())for(const t of wait)if(seen.get(t.id)!==t.status){
    const n=new Notification(`Task #${t.id}: ${TASK[t.status]||t.status}`,{body:t.goal.slice(0,140),tag:"task-"+t.id});
    n.onclick=()=>{window.focus();const u=t.takeover_url||t.vnc_url;if(u)window.open(u,"_blank","noopener")}}
  seen=now}

/* ---- thème : auto (système) → clair → sombre ; onChange(dark) quand le rendu change ---- */
/* optional dashboard embedding this page (HUB_ORIGIN in .env): empty by default, so the page runs standalone */
const HUB=((document.querySelector('meta[name="hub-origin"]')||{}).content||"").trim();
const THEMES=["auto","light","dark"],TLABEL={auto:"Auto",light:"Light",dark:"Dark"};
const ICON={auto:'<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
  light:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  dark:'<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'};
/* la barre d'état du téléphone (appli installée) : le fond du haut de la page, clair ou sombre comme le thème choisi
   (data-light / data-dark de la balise) ; à la souris, la couleur de l'instance reste : elle distingue les fenêtres
   browser-agents, my-project… côte à côte */
export function themeColor(dark){const m=document.querySelector('meta[name="theme-color"]');if(!m||!m.dataset.dark)return;
  if(!m.dataset.brand)m.dataset.brand=m.content;
  m.content=matchMedia("(pointer:coarse)").matches?(dark?m.dataset.dark:m.dataset.light):m.dataset.brand}
export function themeButton(btn,onChange){
  const mq=matchMedia("(prefers-color-scheme: dark)");
  let hub;   /* dans le hub (iframe) : le thème qu'il impose, jamais enregistré ; null = suivre le système */
  const current=()=>hub===undefined?store.get("theme","auto"):hub||"auto";
  const paint=t=>{if(t==="auto")delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=t;themeColor(t==="dark"||(t==="auto"&&mq.matches))};
  const dark=()=>{const t=current();return t==="dark"||(t==="auto"&&mq.matches)};
  mq.addEventListener("change",()=>themeColor(dark()));
  function set(t){store.set("theme",t);paint(current());
    btn.innerHTML=`<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">${ICON[t]}</svg><span class="lbl">Theme: ${TLABEL[t].toLowerCase()}</span>`;
    btn.title=`Theme: ${TLABEL[t].toLowerCase()} (click to change)`;
    btn.setAttribute("aria-label",`Theme: ${TLABEL[t].toLowerCase()}`);   /* le nom lu dit l'état (un « Thème » fixe le cachait : un novice cliquait sans savoir où il en était) */
    onChange&&onChange(dark())}
  btn.onclick=()=>set(THEMES[(THEMES.indexOf(store.get("theme","auto"))+1)%3]);
  mq.addEventListener("change",()=>onChange&&onChange(dark()));
  set(store.get("theme","auto"));
  if(window.top!==window&&HUB){
    addEventListener("message",e=>{if(e.origin!==HUB||!e.data||e.data.hub!=="theme")return;
      hub=e.data.theme==="light"||e.data.theme==="dark"?e.data.theme:null;paint(current());onChange&&onChange(dark())});
    parent.postMessage({hub:"ready"},HUB)}}
