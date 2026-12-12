const $=id=>document.getElementById(id);
let chat=0,lastQ="",online=false;
function api(path,body){
  const out=JSON.parse(Android.call(path,JSON.stringify(body||{})));
  if(out.error) throw new Error(out.error);
  return out;
}
function fill(sel,items,valueOf,labelOf){
  sel.innerHTML=""; items.forEach(x=>{const o=document.createElement("option");o.value=valueOf(x);o.textContent=labelOf(x);sel.appendChild(o)});
}
function bubble(role,text,src,media,index){
  const d=document.createElement("div");d.className="b "+(role==="user"?"u":"a");
  if(src==="gemini"){const t=document.createElement("span");t.className="tag";t.textContent="Gemini (online)";d.appendChild(t)}
  else if(src&&src.indexOf("history:")===0){const t=document.createElement("span");t.className="tag";t.textContent="WhatsApp reply from "+src.slice(8);d.appendChild(t)}
  const del=media?attachMedia(d,media,index):null;
  if(text||!media)d.appendChild(document.createTextNode(text));
  if(del)d.appendChild(del);
  if(role!=="user"&&("speechSynthesis" in window||window.Capacitor)){const b=document.createElement("button");b.className="spk sec";b.textContent="🔊";b.onclick=()=>speak(text);d.appendChild(b)}
  $("msgs").appendChild(d);return d}
const urls=[];
function blobUrl(m){const bin=atob(m.data),a=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)a[i]=bin.charCodeAt(i);
  const u=URL.createObjectURL(new Blob([a],{type:m.mime}));urls.push(u);return u}
function attachMedia(d,media,index){
  const box=document.createElement("div");d.appendChild(box);
  try{
    if(media.kind==="image"){const img=document.createElement("img");img.className="pic";img.alt=media.name||"photo";
      img.src=blobUrl(api("/media",{id:media.id}));img.onclick=()=>{$("viewimg").src=img.src;$("viewer").classList.remove("hide")};box.appendChild(img)}
    else{const b=document.createElement("button");b.className="sec";b.textContent="▶ Play audio"+(media.name?" · "+media.name.slice(0,22):"");
      b.onclick=()=>{const a=document.createElement("audio");a.controls=true;a.src=blobUrl(api("/media",{id:media.id}));b.replaceWith(a);a.play().catch(()=>{})};box.appendChild(b)}
  }catch(e){box.textContent="(file missing)"}
  if(index!==undefined){const x=document.createElement("button");x.className="sec mini";x.textContent="Delete";
    x.onclick=()=>{if(confirm("Delete this "+media.kind+"?")){try{api("/delete_message",{chat,index});loadMsgs()}catch(e){$("status").textContent=e.message}}};return x}
  return null
}
function lang(){try{return localStorage.getItem("pa_lang")||"ta-IN"}catch(e){return "ta-IN"}}
const NTTS=()=>{try{return window.Capacitor&&Capacitor.Plugins&&Capacitor.Plugins.TextToSpeech}catch(e){return null}};
async function sayText(t,locale){
  const P=NTTS();
  if(P){try{await P.stop()}catch(e){}
    try{await P.speak({text:t,lang:locale,rate:1.0,pitch:1.0,volume:1.0,category:"playback"});return}
    catch(e){try{await P.speak({text:t,lang:"en-IN"});if($("status"))$("status").textContent="Indha mozhi voice phone-la illa (Settings > Text-to-speech-la install pannunga).";return}catch(e2){}}}
  try{speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(t);u.lang=locale;speechSynthesis.speak(u)}catch(e){}}
function speak(t){sayText(t,lang())}
function scrollEnd(){const m=$("msgs");m.scrollTop=m.scrollHeight}
function loadMsgs(){urls.splice(0).forEach(u=>URL.revokeObjectURL(u));learning=null;$("learnbar").classList.add("hide");$("msgs").textContent="";if(chat)api("/messages",{chat}).messages.forEach((m,i)=>bubble(m.role,m.text,m.src,m.media,i));scrollEnd()}
function loadChats(keep){
  const c=api("/chats",{character:$("who").value}).chats;
  if(!c.length){chat=api("/new_chat",{character:$("who").value}).chat;return loadChats(chat)}
  fill($("chat"),c,x=>x.id,x=>x.title);
  chat=keep&&c.some(x=>x.id==keep)?keep:c[0].id; $("chat").value=chat; loadMsgs(); showPlans();
}
function showPlans(){const b=$("planbar");b.textContent="";let items=[];
  try{items=api("/plans_due",{character:$("who").value,now:nowObj()}).items}catch(e){}
  if(!items.length){b.classList.add("hide");return}
  items.forEach(i=>{const x=document.createElement("div");x.textContent="📌 "+i.when+": "+i.text;b.appendChild(x)});
  const ok=document.createElement("button");ok.className="sec";ok.textContent="OK";ok.style.minHeight="32px";ok.onclick=()=>b.classList.add("hide");b.appendChild(ok);b.classList.remove("hide")}
function autoRem(){try{return localStorage.getItem("pa_autorem")==="1"}catch(e){return false}}
function autoRead(){try{return localStorage.getItem("pa_auto")==="1"}catch(e){return false}}
function refreshMode(){const s=api("/settings");online=s.online&&s.has_key;$("mode").textContent=online?"online AI on":"offline";return s}
function toggleMode(){try{const s=api("/settings");
  if(!s.has_key){alert("Online AI needs a Gemini key. Add it in Settings (the gear), then tap here to switch.");return}
  api("/save_settings",{online:!s.online});const n=refreshMode();
  $("status").textContent=n.online?"Online AI ON (Gemini helps only when memory has no answer).":"Offline only."}catch(e){alert(e.message)}}
$("mode").onclick=toggleMode;$("mode").onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();toggleMode()}};
function start(){
  $("lock").classList.add("hide"); ["top","msgs","foot"].forEach(i=>$(i).classList.remove("hide"));
  refreshMode();fill($("who"),api("/characters").characters,x=>x,x=>x); loadChats();
}
async function askGemini(q,who){
  const k=api("/gemini_key",{character:who});
  const sys="You are "+(who==="Default PA"?"a helpful personal assistant":who+", a friendly assistant character")+". Reply briefly in the same language and script the user used (Tamil, Tanglish, Telugu, Tenglish or English)."+(k.context?"\n\nBackground material for this character (use it when relevant):\n"+k.context:"");
  const r=await fetch("https://generativelanguage.googleapis.com/v1beta/models/"+encodeURIComponent(k.model)+":generateContent",
    {method:"POST",headers:{"Content-Type":"application/json","x-goog-api-key":k.key},
     body:JSON.stringify({systemInstruction:{parts:[{text:sys}]},contents:[{role:"user",parts:[{text:q}]}]})});
  if(!r.ok){let m="";try{m=((await r.json()).error||{}).message||""}catch(e){}throw new Error("Gemini error "+r.status+(m?": "+m.slice(0,140):"")+(r.status===400||r.status===403?" (check the API key / model)":""))}
  const j=await r.json();
  const t=(((j.candidates||[])[0]||{}).content||{}).parts;
  const out=(t||[]).map(p=>p.text||"").join("").trim();
  if(!out)throw new Error("Gemini sent an empty answer");
  return out;
}
let busy=false,learning=null;
function nowObj(){const n=new Date();return {y:n.getFullYear(),m:n.getMonth()+1,d:n.getDate(),h:n.getHours(),mi:n.getMinutes()}}
async function send(t){
  t=(t===undefined?$("text").value:t).trim(); if(!t||busy)return;
  let r,u,a;
  try{
    if(learning&&(/[?？]\s*$/.test(t)||/^remember this$/i.test(t))){learning=null;$("learnbar").classList.add("hide")}
    if(learning){
      const q=learning;learning=null;$("learnbar").classList.add("hide");
      api("/teach",{character:$("who").value,question:q,answer:t});
      bubble("user",t);bubble("assistant","Sari, kathukkitten. Ini \""+q+"\" nu kettaa idhu thaan answer.");$("text").value="";scrollEnd();
      $("status").textContent="Learned and saved on this phone";return}
    r=api("/send",{character:$("who").value,chat,text:t,online,now:nowObj()});
    u=bubble("user",t);a=bubble("assistant",r.reply,r.src);$("text").value="";scrollEnd();
    lastQ=r.can_teach?t:lastQ;
    $("status").textContent=(r.saved?"Saved on this phone":"Done")+" | Offline";if(r.saved)showPlans();
    if(r.can_teach){$("tq").value=t;$("status").textContent="No match. Tap Teach to add the answer."}
  }catch(e){$("status").textContent=e.message;return}
  const r0=r.reply;
  if(r.can_teach&&online){
    busy=true;$("status").textContent="Asking Gemini (online)…";
    try{
      const ans=await askGemini(t,$("who").value);
      const auto=autoRem();
      api("/replace_last",{chat,text:ans,remember_for:auto?$("who").value:""});
      a.remove();a=bubble("assistant",ans,"gemini");scrollEnd();
      $("status").textContent=auto?"Answer from Gemini (online). Saved to memory, ini offline-la varum.":"Answer from Gemini (online). Tap Remember to keep it.";
      r.reply=ans;
    }catch(e){$("status").textContent=(navigator.onLine?"":"No internet. ")+e.message}
    busy=false;
  }
  if(r.can_teach&&!(online&&r.reply!==r0)){learning=t;$("learnbar").classList.remove("hide")}
  if(autoRead())speak(r.reply);
}
function init(){
  const s=api("/state");
  if(s.unlocked)return start();
  $("lockmsg").textContent=s.new
    ?"First time: choose a passphrase. Everything is encrypted with it and it cannot be recovered."
    :"Enter your passphrase.";
  $("pw2").classList.toggle("hide",!s.new); $("unlock").textContent=s.new?"Create":"Unlock";
}
$("unlock").onclick=()=>{
  try{api("/unlock",{password:$("pw").value,confirm:$("pw2").value});$("pw").value=$("pw2").value="";start()}
  catch(e){$("lockerr").textContent=e.message}
};
$("pw").addEventListener("keydown",e=>{if(e.key==="Enter")$("unlock").click()});
$("send").onclick=()=>send();
$("rem").onclick=()=>{learning=null;$("learnbar").classList.add("hide");const t=$("text").value.trim();send(t?t+" remember this":"remember this")};
$("text").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send()}});
$("who").onchange=()=>loadChats();
$("chat").onchange=()=>{chat=+$("chat").value;loadMsgs()};
$("new").onclick=()=>{chat=api("/new_chat",{character:$("who").value}).chat;loadChats(chat)};
$("addc").onclick=()=>{
  const n=prompt("New character name"); if(!n)return;
  try{const c=api("/add_character",{name:n}).characters;fill($("who"),c,x=>x,x=>x);$("who").value=n.trim();loadChats()}
  catch(e){$("status").textContent=e.message}
};
$("teachbtn").onclick=()=>{$("teach").classList.toggle("hide");if(!$("tq").value)$("tq").value=lastQ};
$("learncancel").onclick=()=>{learning=null;$("learnbar").classList.add("hide")};
$("tcancel").onclick=()=>$("teach").classList.add("hide");
$("tsave").onclick=()=>{
  try{api("/teach",{character:$("who").value,question:$("tq").value,answer:$("ta").value,aliases:$("tal").value});
    $("ta").value="";$("tal").value="";learning=null;$("learnbar").classList.add("hide");$("teach").classList.add("hide");$("status").textContent="Answer saved for "+$("who").value}
  catch(e){$("status").textContent=e.message}
};
init();

// ---- settings: online AI, backup, voice ----
$("gear").onclick=()=>{const s=refreshMode();$("s_online").checked=s.online;$("s_model").value=s.model;$("s_key").value="";
  $("s_msg").textContent=s.has_key?"A key is saved.":"No key saved.";$("v_lang").value=lang();$("v_auto").checked=autoRead();$("v_rem").checked=autoRem();
  $("settings").classList.remove("hide")};
$("sclose").onclick=()=>{$("settings").classList.add("hide");refreshMode()};
$("s_save").onclick=()=>{try{const s=api("/save_settings",{online:$("s_online").checked,key:$("s_key").value,model:$("s_model").value});
  $("s_key").value="";$("s_msg").textContent=s.online?"Online AI is ON.":"Online AI is OFF (offline only).";refreshMode()}catch(e){$("s_msg").textContent=e.message}};
$("s_clear").onclick=()=>{try{api("/save_settings",{clear_key:true});$("s_online").checked=false;$("s_msg").textContent="Key removed. Offline only.";refreshMode()}catch(e){$("s_msg").textContent=e.message}};
$("v_lang").onchange=()=>{try{localStorage.setItem("pa_lang",$("v_lang").value)}catch(e){}};
$("v_rem").onchange=()=>{try{localStorage.setItem("pa_autorem",$("v_rem").checked?"1":"0")}catch(e){}};
$("v_auto").onchange=()=>{try{localStorage.setItem("pa_auto",$("v_auto").checked?"1":"0")}catch(e){}};
async function saveBackup(arr,name){
  const C=window.Capacitor;
  if(C&&C.isNativePlatform&&C.isNativePlatform()&&C.Plugins&&C.Plugins.Filesystem&&C.Plugins.Share){   // Android app
    let s="";for(let i=0;i<arr.length;i+=0x8000)s+=String.fromCharCode.apply(null,arr.subarray(i,i+0x8000));
    const r=await C.Plugins.Filesystem.writeFile({path:name,data:btoa(s),directory:"CACHE"});
    await C.Plugins.Share.share({title:name,text:"Best PA backup",url:r.uri,dialogTitle:"Save backup (Files / Drive / WhatsApp)"});
    return "Backup ready: choose where to keep it (Files, Drive, WhatsApp). Keep the password safe; it cannot be recovered."}
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([arr],{type:"application/octet-stream"}));
  a.download=name;document.body.appendChild(a);a.click();a.remove();
  return "Backup file saved to Downloads. Keep the password safe; it cannot be recovered."}
$("b_exp").onclick=async()=>{try{
  const d=api("/export_backup",{password:$("b_pw").value}).data;
  const bin=atob(d),arr=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)arr[i]=bin.charCodeAt(i);
  $("b_msg").textContent=await saveBackup(arr,"MyGoodPA-backup-"+new Date().toISOString().slice(0,10)+".mgpabak")}catch(e){$("b_msg").textContent=e.message}};
$("b_imp").onclick=()=>{ if(!$("b_pw").value){$("b_msg").textContent="Type the backup password first.";return} $("b_file").click()};
$("b_file").onchange=async()=>{const f=$("b_file").files[0];if(!f)return;
  try{const buf=new Uint8Array(await f.arrayBuffer());let bin="";for(let i=0;i<buf.length;i+=8192)bin+=String.fromCharCode.apply(null,buf.subarray(i,i+8192));
    const r=api("/import_backup",{data:btoa(bin),password:$("b_pw").value});
    $("b_msg").textContent="Imported: "+r.records+" memory records, "+r.chats+" chats added.";loadChats(chat)}
  catch(e){$("b_msg").textContent=e.message}$("b_file").value=""};
// ---- voice input (native Android recognizer in the APK, Chrome recognizer on the web) ----
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
const NSR=()=>{try{return window.Capacitor&&Capacitor.Plugins&&Capacitor.Plugins.SpeechRecognition}catch(e){return null}};
async function listen(locale){
  const P=NSR();
  if(P){
    const av=await P.available();
    if(!av.available)throw new Error("This phone has no speech recognizer (turn on the Google app / voice typing).");
    try{await P.requestPermissions()}catch(e){}
    const r=await P.start({language:locale,maxResults:1,prompt:"Pesunga…",partialResults:false,popup:true});
    return String((r&&r.matches&&r.matches[0])||"").trim()}
  if(!SR)throw new Error("Voice input is not available here.");
  return await new Promise((ok,bad)=>{const rc=new SR();rc.lang=locale;rc.interimResults=false;rc.maxAlternatives=1;
    rc.onresult=e=>ok(String(e.results[0][0].transcript||"").trim());rc.onerror=e=>bad(new Error("Voice problem: "+e.error));
    rc.onend=()=>ok("");try{rc.start()}catch(e){bad(e)}})}
// Keeps listening through pauses until stop() is called; each heard piece goes to onSeg.
function startListen(locale,onSeg,onEnd){
  const P=NSR();let on=true,errs=0,rc=null;
  const ctl={stop(){on=false;try{if(P)P.stop();else if(rc)rc.stop()}catch(e){}}};
  (async()=>{
    try{
      if(P){
        const av=await P.available();
        if(!av.available)throw new Error("This phone has no speech recognizer (turn on the Google app / voice typing).");
        try{await P.requestPermissions()}catch(e){}
        while(on){
          try{const r=await P.start({language:locale,maxResults:1,partialResults:false,popup:false});
            const t=String((r&&r.matches&&r.matches[0])||"").trim();
            if(t){errs=0;onSeg(t)}else if(++errs>=4)break}
          catch(e){if(!on)break;if(++errs>=4)throw e}
          await new Promise(k=>setTimeout(k,200))}
      }else{
        if(!SR)throw new Error("Voice input is not available here.");
        await new Promise((ok,bad)=>{rc=new SR();rc.lang=locale;rc.continuous=true;rc.interimResults=false;
          rc.onresult=e=>{for(let i=e.resultIndex;i<e.results.length;i++)if(e.results[i].isFinal){const t=String(e.results[i][0].transcript||"").trim();if(t)onSeg(t)}};
          rc.onerror=e=>{if(e.error!=="no-speech"&&e.error!=="aborted")bad(new Error("Voice problem: "+e.error))};
          rc.onend=()=>{if(on){try{rc.start()}catch(e){ok()}}else ok()};
          try{rc.start()}catch(e){bad(e)}})}
    }catch(e){onEnd(e);return}
    onEnd(null)})();
  return ctl}
if(!SR&&!NSR())$("mic").classList.add("hide");
let micCtl=null;
$("mic").onclick=()=>{
  if(micCtl){micCtl.stop();return}
  $("mic").textContent="⏹";$("status").textContent="Listening… pesi mudichathum ⏹ thattunga (needs internet)";
  micCtl=startListen(lang(),t=>{$("text").value=($("text").value?$("text").value+" ":"")+t},e=>{
    micCtl=null;$("mic").textContent="🎤";$("status").textContent=e?(e.message||"Voice problem"):"Offline | Data stays on this phone"})};

// ---- Train: paste text / file, triggers, saved answers (per character) ----
function row(box,text,buttons){
  const d=document.createElement("div");d.className="item";d.appendChild(document.createTextNode(text));
  const r=document.createElement("div");r.className="row";
  buttons.forEach(([label,fn])=>{const b=document.createElement("button");b.className="sec";b.textContent=label;b.onclick=fn;r.appendChild(b)});
  d.appendChild(r);box.appendChild(d)}
function refreshTrain(){
  const who=$("who").value;
  let box=$("t_list");box.textContent="";
  api("/texts",{character:who}).texts.forEach(t=>row(box,"Story: "+t.title+" ("+t.chars+" characters)",
    [["Delete",()=>{if(confirm("Delete this story?")){api("/delete_text",{index:t.index});refreshTrain()}}]]));
  box=$("g_list");box.textContent="";
  api("/triggers",{character:who}).triggers.forEach(t=>row(box,t.triggers.join(" | ")+"\n→ "+t.replies.join(" | "),
    [["Delete",()=>{if(confirm("Delete this trigger?")){api("/delete_trigger",{index:t.index});refreshTrain()}}]]));
  box=$("s_list");box.textContent="";
  const items=api("/saved",{character:who}).saved;
  if(!items.length)box.textContent="Nothing saved yet.";
  items.forEach(it=>row(box,(it.kind==="qa"?"Q: "+it.question+"\nA: ":"Note: ")+it.answer+(it.saved?"\n(saved "+it.saved.replace("T"," ").slice(0,16)+")":""),[
    ["Edit",()=>{try{
        const q=it.kind==="qa"?prompt("Question",it.question):"";if(q===null)return;
        const a=prompt(it.kind==="qa"?"Answer":"Note",it.answer);if(a===null)return;
        api("/edit_saved",{character:who,id:it.id,question:q,answer:a});refreshTrain()}catch(e){$("t_msg").textContent=e.message}}],
    ["Delete",()=>{if(confirm("Delete this saved answer?")){try{api("/delete_saved",{character:who,id:it.id});refreshTrain()}catch(e){$("t_msg").textContent=e.message}}}]]));
}
function b64(buf){let s="";const a=new Uint8Array(buf);for(let i=0;i<a.length;i+=0x8000)s+=String.fromCharCode.apply(null,a.subarray(i,i+0x8000));return btoa(s)}
let waFile=null;
function refreshWa(){const box=$("w_list");box.textContent="";
  api("/wa_list",{character:$("who").value}).items.forEach(e=>row(box,
    "WhatsApp: "+e.title+"\nReplies as "+e.replier+" · "+e.messages+" messages · "+e.pairs+" reply pairs\n"+e.first+" → "+e.last,
    [["Delete",()=>{if(confirm("Delete this imported chat?")){try{api("/wa_delete",{character:$("who").value,id:e.id});refreshWa()}catch(x){$("w_msg").textContent=x.message}}}]]))}
function refreshJournal(){const box=$("j_list");box.textContent="";
  const items=api("/journal_list",{character:$("who").value}).items;
  const bal={};items.forEach(e=>{if(e.person){const k=e.person.toLowerCase();bal[k]=bal[k]||{n:e.person,v:0};bal[k].v+=e.delta}});
  $("j_bal").textContent=Object.values(bal).map(b=>b.n+": "+(b.v>0?"you owe "+b.v:b.v<0?"owes you "+(-b.v):"settled")).join("   |   ");
  if(!items.length)box.textContent="Nothing yet.";
  items.slice(0,100).forEach(e=>row(box,(e.plan?"PLAN for "+e.date:e.date+" "+e.time)+(e.person?"  ["+(e.delta>0?"+":"")+e.delta+" "+e.person+"]":"")+"\n"+e.text,
    [["Delete",()=>{if(confirm("Delete this entry?")){try{api("/journal_delete",{character:$("who").value,id:e.id});refreshJournal()}catch(x){$("w_msg").textContent=x.message}}}]]))}
$("w_filebtn").onclick=()=>$("w_file").click();
$("w_file").onchange=async()=>{const f=$("w_file").files[0];$("w_file").value="";if(!f)return;
  $("w_msg").textContent="Reading…";$("w_prev").classList.add("hide");waFile=null;
  try{waFile=/\.zip$/i.test(f.name)?{name:f.name,b64:b64(await f.arrayBuffer())}:{name:f.name,text:await f.text()};
    const p=api("/wa_preview",waFile);
    $("w_info").textContent=p.count+" messages, "+p.first+" → "+p.last;
    $("w_who").textContent="";p.people.forEach(x=>{const o=document.createElement("option");o.value=x.name;o.textContent=x.name+" ("+x.count+")";$("w_who").appendChild(o)});
    $("w_prev").classList.remove("hide");$("w_msg").textContent="Pick the person the app should talk like, then Import."}
  catch(e){$("w_msg").textContent=e.message;waFile=null}};
$("w_import").onclick=()=>{if(!waFile)return;$("w_msg").textContent="Importing…";
  setTimeout(()=>{try{const e=api("/wa_import",{...waFile,character:$("who").value,replier:$("w_who").value});
    $("w_msg").textContent="Trained: "+e.pairs+" reply pairs from "+e.messages+" messages. Offline now.";
    $("w_prev").classList.add("hide");waFile=null;refreshWa()}catch(x){$("w_msg").textContent=x.message}},30)};
$("addtxt").onclick=()=>{$("t_who").textContent=$("who").value;$("t_msg").textContent="";$("g_msg").textContent="";$("w_msg").textContent="";$("w_prev").classList.add("hide");waFile=null;refreshTrain();refreshWa();refreshJournal();$("textp").classList.remove("hide")};
$("t_close").onclick=()=>$("textp").classList.add("hide");
function saved(r){return "Saved: "+r.qa+" Q&A pair(s)"+(r.story_chars?" + story of "+r.story_chars+" characters":"")+"."}
$("t_save").onclick=()=>{try{
  const r=api("/add_text",{character:$("who").value,title:$("t_title").value,text:$("t_text").value});
  $("t_msg").textContent=saved(r);$("t_text").value="";$("t_title").value="";refreshTrain()}catch(e){$("t_msg").textContent=e.message}};
$("t_filebtn").onclick=()=>$("t_file").click();
$("t_file").onchange=async()=>{const f=$("t_file").files[0];if(!f)return;
  try{const r=api("/import_file",{character:$("who").value,name:f.name,text:await f.text()});$("t_msg").textContent=saved(r);refreshTrain()}
  catch(e){$("t_msg").textContent=e.message}$("t_file").value=""};
$("g_save").onclick=()=>{try{
  api("/add_trigger",{character:$("who").value,triggers:$("g_trig").value,replies:$("g_rep").value});
  $("g_trig").value=$("g_rep").value="";$("g_msg").textContent="Trigger saved.";refreshTrain()}catch(e){$("g_msg").textContent=e.message}};

// ---- photos and audio (saved only, offline) ----
function b64(buf){const a=new Uint8Array(buf);let s="";for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode.apply(null,a.subarray(i,i+8192));return btoa(s)}
function sheet(on){$("sheet").classList.toggle("hide",!on)}
$("plus").onclick=()=>sheet(true);$("a_close").onclick=()=>sheet(false);
$("a_cam").onclick=()=>$("f_cam").click();$("a_pic").onclick=()=>$("f_pic").click();$("a_aud").onclick=()=>$("f_aud").click();
$("viewer").onclick=()=>$("viewer").classList.add("hide");
function addMedia(kind,name,mime,buf){
  try{
    const caption=$("text").value;
    api("/add_media",{character:$("who").value,chat,kind,name,mime,data:b64(buf),caption});
    $("text").value="";loadMsgs();$("status").textContent=(kind==="image"?"Photo":"Audio")+" saved on this phone"}
  catch(e){$("status").textContent=e.message}
  sheet(false)}
async function photo(file){
  if(!file)return;
  try{ // shrink big photos (max 1600 px JPEG) so they stay small
    const bmp=await createImageBitmap(file);const k=Math.min(1,1600/Math.max(bmp.width,bmp.height));
    const c=document.createElement("canvas");c.width=Math.round(bmp.width*k);c.height=Math.round(bmp.height*k);
    c.getContext("2d").drawImage(bmp,0,0,c.width,c.height);
    const blob=await new Promise(r=>c.toBlob(r,"image/jpeg",0.85));
    return addMedia("image",(file.name||"photo").replace(/\.\w+$/,"")+".jpg","image/jpeg",await blob.arrayBuffer());
  }catch(e){}
  addMedia("image",file.name||"photo",file.type||"image/jpeg",await file.arrayBuffer())}
$("f_cam").onchange=async()=>{const f=$("f_cam").files[0];$("f_cam").value="";await photo(f)};
$("f_pic").onchange=async()=>{const f=$("f_pic").files[0];$("f_pic").value="";await photo(f)};
$("f_aud").onchange=async()=>{const f=$("f_aud").files[0];$("f_aud").value="";if(f)addMedia("audio",f.name||"audio",f.type||"audio/mpeg",await f.arrayBuffer())};
let mr=null,chunks=[],tick=null,t0=0,cancelled=false;
function recEnd(){clearInterval(tick);$("recbar").classList.add("hide");if(mr&&mr.stream)mr.stream.getTracks().forEach(t=>t.stop())}
$("a_rec").onclick=async()=>{
  sheet(false);
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    mr=new MediaRecorder(stream);chunks=[];cancelled=false;
    mr.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    mr.onstop=async()=>{const type=(mr.mimeType||"audio/webm").split(";")[0];recEnd();
      if(cancelled||!chunks.length)return;const blob=new Blob(chunks,{type});
      addMedia("audio","recording-"+new Date().toISOString().slice(0,16).replace(/[:T]/g,"-")+(type.includes("mp4")?".m4a":".webm"),type,await blob.arrayBuffer())};
    mr.start();t0=Date.now();$("recbar").classList.remove("hide");
    tick=setInterval(()=>{const s=Math.floor((Date.now()-t0)/1000);$("rectime").textContent=Math.floor(s/60)+":"+String(s%60).padStart(2,"0");if(s>=300)$("recstop").click()},500);
  }catch(e){$("status").textContent="Microphone not allowed: "+(e.message||e.name)}
};
$("recstop").onclick=()=>{if(mr&&mr.state!=="inactive")mr.stop()};
$("reccancel").onclick=()=>{cancelled=true;if(mr&&mr.state!=="inactive")mr.stop();else recEnd()};

// ---- Translate: offline phrase book, online Gemini, live conversation ----
const TL={en:["English","en-IN"],ta:["தமிழ் Tamil","ta-IN"],te:["తెలుగు Telugu","te-IN"],tg:["Tanglish","en-IN"],tn:["Tenglish","en-IN"],
 hi:["हिन्दी Hindi","hi-IN"],kn:["ಕನ್ನಡ Kannada","kn-IN"],ml:["മലയാളം Malayalam","ml-IN"],bn:["বাংলা Bengali","bn-IN"],mr:["मराठी Marathi","mr-IN"],gu:["ગુજરાતી Gujarati","gu-IN"],pa:["ਪੰਜਾਬੀ Punjabi","pa-IN"],ur:["اردو Urdu","ur-IN"],ar:["العربية Arabic","ar-SA"],fr:["Français French","fr-FR"],de:["Deutsch German","de-DE"],es:["Español Spanish","es-ES"],zh:["中文 Chinese","zh-CN"],ja:["日本語 Japanese","ja-JP"]};
const BASE5=["en","ta","te","tg","tn"];
const TNAME={en:"English",ta:"Tamil (Tamil script)",te:"Telugu (Telugu script)",tg:"Tanglish (Tamil written in English letters)",tn:"Tenglish (Telugu written in English letters)",
 hi:"Hindi (Devanagari)",kn:"Kannada",ml:"Malayalam",bn:"Bengali",mr:"Marathi",gu:"Gujarati",pa:"Punjabi (Gurmukhi)",ur:"Urdu",ar:"Arabic",fr:"French",de:"German",es:"Spanish",zh:"Chinese (Simplified)",ja:"Japanese"};
const SPEAKABLE=Object.keys(TL).filter(k=>k!=="tg"&&k!=="tn");
function trFill(sel,withAuto,val){sel.innerHTML="";if(withAuto){const o=document.createElement("option");o.value="auto";o.textContent="Auto detect";sel.appendChild(o)}
  Object.keys(TL).forEach(k=>{const o=document.createElement("option");o.value=k;o.textContent=TL[k][0];sel.appendChild(o)});sel.value=val}
function speakAs(t,code){sayText(t,(TL[code]||TL.en)[1])}
async function geminiTranslate(text,src,dst){
  const k=api("/gemini_key",{character:$("who").value});
  const from=src==="auto"?"Detect the source language (Tamil, Telugu, English, Tanglish or Tenglish).":"Source language: "+TNAME[src]+".";
  const sys="You are a translator. "+from+" Translate into "+TNAME[dst]+". Output ONLY the translation, nothing else. Keep names and numbers unchanged.";
  const r=await fetch("https://generativelanguage.googleapis.com/v1beta/models/"+encodeURIComponent(k.model)+":generateContent",
    {method:"POST",headers:{"Content-Type":"application/json","x-goog-api-key":k.key},
     body:JSON.stringify({systemInstruction:{parts:[{text:sys}]},contents:[{role:"user",parts:[{text:text}]}]})});
  if(!r.ok){let m="";try{m=((await r.json()).error||{}).message||""}catch(e){}throw new Error("Gemini error "+r.status+(m?": "+m.slice(0,140):"")+(r.status===400||r.status===403?" (check the API key / model)":""))}
  const j=await r.json();const t=(((j.candidates||[])[0]||{}).content||{}).parts;
  const out=(t||[]).map(p=>p.text||"").join("").trim();if(!out)throw new Error("Gemini sent an empty answer");return out}
async function translateText(text,src,dst){
  if((src==="auto"||BASE5.includes(src))&&BASE5.includes(dst)){
    const o=api("/tr_lookup",{text,src,dst});
    if(o.found)return {text:o.text,how:"Offline phrase book"}}
  if(src===dst)return {text,how:"Same language"};
  refreshMode();
  if(!online)throw new Error("Offline phrase book-la illa. Online AI ON panni (Settings: Gemini key) try pannunga, illa 'Save phrase' la add pannunga.");
  if(!navigator.onLine)throw new Error("Internet illa. Online translate-ku internet venum.");
  return {text:await geminiTranslate(text,src,dst),how:"Gemini (online)"}}
let trLast="";
function trShow(t,how){const o=$("tr_out");o.textContent=t;o.classList.remove("hide");$("tr_actions").classList.remove("hide");trLast=t;$("tr_msg").textContent=how}
$("trbtn").onclick=()=>{trFill($("tr_src"),true,"auto");trFill($("tr_dst"),false,"ta");trFill($("lv_me"),false,"ta");trFill($("lv_they"),false,"en");
  try{const v=localStorage.getItem("pa_lv");if(v){const j=JSON.parse(v);$("lv_me").value=j.me;$("lv_they").value=j.they}}catch(e){}
  $("lv_auto").checked=lvAuto();refreshPhrases();refreshConvs();$("tr").classList.remove("hide")};
$("trclose").onclick=()=>{$("tr").classList.add("hide");try{speechSynthesis.cancel();const P=NTTS();if(P)P.stop()}catch(e){}};
$("tr_swap").onclick=()=>{const a=$("tr_src").value,b=$("tr_dst").value;if(a!=="auto")$("tr_dst").value=a;$("tr_src").value=b};
$("tr_clear").onclick=()=>{$("tr_in").value="";$("tr_out").classList.add("hide");$("tr_actions").classList.add("hide")};
$("tr_go").onclick=async()=>{const t=$("tr_in").value.trim();if(!t)return;$("tr_msg").textContent="Translating…";
  try{const r=await translateText(t,$("tr_src").value,$("tr_dst").value);trShow(r.text,r.how)}catch(e){$("tr_msg").textContent=e.message}};
let trCtl=null;
$("tr_mic").onclick=()=>{
  if(trCtl){trCtl.stop();return}
  const sl=$("tr_src").value;const code=SPEAKABLE.includes(sl)?sl:(sl==="tg"?"ta":sl==="tn"?"te":"en");
  let got="";$("tr_mic").textContent="⏹";$("tr_msg").textContent="Listening… ("+TL[code][0]+") pesi mudichathum ⏹ thattunga";
  trCtl=startListen(TL[code][1],t=>{got+=(got?" ":"")+t;$("tr_in").value=got},e=>{
    trCtl=null;$("tr_mic").textContent="🎤";
    if(e){$("tr_msg").textContent=e.message;return}
    if(got)$("tr_go").onclick();else $("tr_msg").textContent="Onnum kekkala."})};
$("tr_copy").onclick=async()=>{try{await navigator.clipboard.writeText(trLast);$("tr_msg").textContent="Copied."}catch(e){$("tr_msg").textContent="Copy panna mudiyala. Text-a thottu select pannunga."}};
$("tr_say").onclick=()=>speakAs(trLast,$("tr_dst").value);
$("tr_save").onclick=()=>{const e={};const s=$("tr_src").value;
  if(!BASE5.includes($("tr_dst").value)||(s!=="auto"&&!BASE5.includes(s))){$("tr_msg").textContent="Phrase book-la English, Tamil, Telugu, Tanglish, Tenglish mattum save aagum.";return}if(s!=="auto"){e[s]=$("tr_in").value.trim()}else{$("tr_msg").textContent="Save panna source mozhi-ya select pannunga (Auto illa).";return}
  e[$("tr_dst").value]=trLast;try{api("/tr_add",e);$("tr_msg").textContent="Phrase saved. Ini offline-la varum.";refreshPhrases()}catch(x){$("tr_msg").textContent=x.message}};
let lvSid="",lvLines=[],lvSent=0;
function lvAuto(){try{return localStorage.getItem("pa_lvauto")==="1"}catch(e){return false}}
function lvFlush(){
  if(lvSent>=lvLines.length)return false;
  if(!lvSid)lvSid=Date.now().toString(36)+Math.random().toString(36).slice(2,6);
  api("/conv_append",{sid:lvSid,me:$("lv_me").value,they:$("lv_they").value,lines:lvLines.slice(lvSent),now:nowObj()});
  lvSent=lvLines.length;refreshConvs();return true}
$("lv_auto").onchange=()=>{try{localStorage.setItem("pa_lvauto",$("lv_auto").checked?"1":"0")}catch(e){}if($("lv_auto").checked){try{lvFlush()}catch(e){}}};
$("lv_save").onclick=()=>{try{$("tr_msg").textContent=lvFlush()?"Conversation saved on this phone.":(lvLines.length?"Already saved.":"Saved panna onnum illa.")}catch(e){$("tr_msg").textContent=e.message}};
$("lv_new").onclick=()=>{lvSid="";lvLines=[];lvSent=0;$("lv_log").textContent="";$("tr_msg").textContent="Pudhu conversation."};
function refreshConvs(){const box=$("c_list");box.textContent="";
  api("/conv_list").items.forEach(c=>{const t=c.date+" "+c.time+"  ("+(TL[c.they]||[c.they])[0].split(" ").pop()+" ↔ "+(TL[c.me]||[c.me])[0].split(" ").pop()+")\n"+
      c.lines.map(l=>(l.who==="me"?"Naan: ":"Avanga: ")+l.orig+"\n   → "+l.tr).join("\n");
    row(box,t,[["Delete",()=>{if(confirm("Delete this conversation?")){api("/conv_delete",{id:c.id});refreshConvs()}}]])})}
function lvAdd(who,orig,tr,code){lvLines.push({who,orig,tr});if(lvAuto()){try{lvFlush()}catch(e){}}const d=document.createElement("div");d.className="b "+(who==="me"?"u":"a");d.style.maxWidth="100%";
  d.appendChild(document.createTextNode(tr+"\n"));const small=document.createElement("span");small.className="tag";small.textContent=(who==="me"?"Naan: ":"Avanga: ")+orig;d.appendChild(small);
  const b=document.createElement("button");b.className="spk sec";b.textContent="🔊";b.onclick=()=>speakAs(tr,code);d.appendChild(b);
  $("lv_log").appendChild(d);$("lv_log").scrollTop=$("lv_log").scrollHeight}
let lvCtl=null,lvBtn=null,lvLabel="";
function lvTurn(who){
  const btn=$(who==="me"?"lv_me_btn":"lv_they_btn");
  if(lvCtl){if(lvBtn===btn)lvCtl.stop();return}
  const me=$("lv_me").value,they=$("lv_they").value;
  try{localStorage.setItem("pa_lv",JSON.stringify({me,they}))}catch(e){}
  const from=who==="me"?me:they,to=who==="me"?they:me;
  const code=SPEAKABLE.includes(from)?from:(from==="tg"?"ta":"te");
  let got="";lvBtn=btn;lvLabel=btn.textContent;btn.textContent="⏹ Mudinjuduchu (Stop)";
  $("tr_msg").textContent="Listening… ("+TL[code][0]+") pesi mudichathum Stop thattunga";
  lvCtl=startListen(TL[code][1],t=>{got+=(got?" ":"")+t;$("tr_msg").textContent="Kettadhu: "+got},async e=>{
    lvCtl=null;btn.textContent=lvLabel;
    if(e){$("tr_msg").textContent=e.message;return}
    if(!got){$("tr_msg").textContent="Onnum kekkala.";return}
    try{$("tr_msg").textContent="Translating…";const r=await translateText(got,from,to);
      lvAdd(who,got,r.text,to);$("tr_msg").textContent=r.how;if($("lv_read").checked)speakAs(r.text,to)}
    catch(x){$("tr_msg").textContent=x.message}})}
$("lv_they_btn").onclick=()=>lvTurn("they");$("lv_me_btn").onclick=()=>lvTurn("me");
function refreshPhrases(){const box=$("p_list");box.textContent="";
  api("/tr_list").items.forEach(it=>{const t=Object.keys(TL).filter(k=>it[k]).map(k=>TL[k][0].split(" ").pop()+": "+it[k]).join("\n");
    row(box,t,[["Delete",()=>{if(confirm("Delete this phrase?")){api("/tr_delete",{id:it.id});refreshPhrases()}}]])})}
$("p_add").onclick=()=>{const e={};["en","ta","te","tg","tn"].forEach(k=>{const v=$("p_"+k).value.trim();if(v)e[k]=v});
  try{api("/tr_add",e);["en","ta","te","tg","tn"].forEach(k=>$("p_"+k).value="");$("p_msg").textContent="Saved. Offline-la use aagum.";refreshPhrases()}catch(x){$("p_msg").textContent=x.message}};
