const $=s=>document.querySelector(s),input=$("#input"),messages=$("#messages"),welcome=$("#welcome"),hints=$("#hints"),chat=$("#chat");
function readStore(key,fallback){try{const v=JSON.parse(localStorage.getItem(key)||"null");return Array.isArray(v)?v:fallback}catch{return fallback}}
let history=readStore("baza_history",[]).filter(m=>m&&["user","assistant"].includes(m.role)&&typeof m.text==="string"),memory=readStore("baza_memory_1100",[]).filter(x=>typeof x==="string"),busy=false,timer;
function save(){localStorage.setItem("baza_history",JSON.stringify(history.slice(-80)));localStorage.setItem("baza_memory_1100",JSON.stringify(memory.slice(-30)))}
function esc(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function markdown(src){
 const lines=esc(String(src)).replace(/\r/g,"").split("\n");
 const out=[];let para=[],list=[],code=false,codeLines=[];
 const flushPara=()=>{if(para.length){out.push("<p>"+para.join("<br>")+"</p>");para=[]}};
 const flushList=()=>{if(list.length){out.push("<ul>"+list.map(x=>"<li>"+x+"</li>").join("")+"</ul>");list=[]}};
 for(const line of lines){
  if(line.startsWith("```")){flushPara();flushList();if(code){out.push("<pre><code>"+codeLines.join("\n")+"</code></pre>");codeLines=[];code=false}else code=true;continue}
  if(code){codeLines.push(line);continue}
  if(!line.trim()){flushPara();flushList();continue}
  let m;
  if((m=line.match(/^\s*[-*]\s+(.+)$/))){flushPara();list.push(m[1]);continue}
  flushList();
  if((m=line.match(/^(#{1,3})\s+(.+)$/))){flushPara();const n=m[1].length;out.push("<h"+n+">"+m[2]+"</h"+n+">");continue}
  para.push(line);
 }
 flushPara();flushList();
 if(code)out.push("<pre><code>"+codeLines.join("\n")+"</code></pre>");
 return out.join("")
  .replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>")
  .replace(/__(.+?)__/g,"<strong>$1</strong>")
  .replace(/\*([^*]+)\*/g,"<em>$1</em>")
  .replace(/_([^_]+)_/g,"<em>$1</em>")
  .replace(/`([^`]+)`/g,"<code>$1</code>");
}
function add(role,text,artifact=null){let row=document.createElement("div");row.className="message "+role;let av=document.createElement("div");av.className="avatar";av.textContent="";let body=document.createElement("div"),meta=document.createElement("div"),bubble=document.createElement("div");body.className="content";meta.className="meta";meta.textContent=role==="user"?"Вы":"Baza AI";bubble.className="bubble";if(role==="user")bubble.textContent=text;else bubble.innerHTML=markdown(text);body.append(meta,bubble);
 if(role==="assistant"){
  const controls=document.createElement("div");controls.className="feedback-controls";
  const query=[...history].reverse().find(x=>x.role==="user")?.text||"";
  [["1","Полезно"],["-1","Не помогло"]].forEach(([rating,label])=>{
   const btn=document.createElement("button");btn.type="button";btn.textContent=label;
   btn.onclick=async()=>{btn.disabled=true;try{const r=await fetch("/api/learn/feedback",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,answer:text,rating:Number(rating),concepts:[]})});const d=await r.json();btn.textContent=d.ok?"Учтено":"Ошибка"}catch{btn.textContent="Нет связи"}};
   controls.append(btn);
  });body.append(controls);
 }
 if(artifact&&artifact.type==="svg"){const box=document.createElement("div");box.className="artifact";const head=document.createElement("div");head.className="artifact-head";const label=document.createElement("span");label.textContent="SVG · векторная иллюстрация";const btn=document.createElement("button");btn.textContent="Скачать SVG";btn.onclick=()=>downloadArtifact(artifact.content,artifact.filename||"baza-art.svg","image/svg+xml");head.append(label,btn);const frame=document.createElement("iframe");frame.setAttribute("sandbox","");frame.srcdoc=artifact.content;box.append(head,frame);body.append(box)}
 if(artifact&&artifact.type==="code"){const box=document.createElement("div");box.className="artifact";const head=document.createElement("div");head.className="artifact-head";const label=document.createElement("span");label.textContent=(artifact.language||"code").toUpperCase()+" · "+(artifact.filename||"project");const btn=document.createElement("button");btn.textContent="Скачать код";btn.onclick=()=>downloadArtifact(artifact.content,artifact.filename||"code.txt","text/plain");head.append(label,btn);const pre=document.createElement("pre");const code=document.createElement("code");code.textContent=artifact.content;pre.append(code);box.append(head,pre);body.append(box)}
 row.append(body);messages.append(row);chat.scrollTop=chat.scrollHeight}
function render(){messages.innerHTML="";welcome.style.display=history.length?"none":"block";history.forEach(m=>add(m.role,m.text,m.artifact||null))}
function downloadArtifact(content,name,type){const blob=new Blob([content],{type:type+";charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function typing(){let row=document.createElement("div");row.className="message";row.id="typing";row.innerHTML='<div class="avatar">B</div><div class="content"><div class="meta">Baza AI · 1201</div><div class="typing"><span></span><span></span><span></span></div></div>';messages.append(row);chat.scrollTop=chat.scrollHeight;return row}
function memoryCommand(text){let t=text.trim();let m=t.match(/^(?:запомни|сохрани в память)[: ,-]*(?:что )?(.+)$/i);if(m){let fact=m[1].trim().slice(0,180);if(!fact)return null;if(!memory.some(x=>x.toLowerCase()===fact.toLowerCase()))memory.push(fact);memory=memory.slice(-30);save();return "Запомнил: **"+fact+"**\n\nЭта заметка сохранена локально в памяти браузера. Её можно посмотреть командой «Что ты помнишь обо мне?»."}
if(/^(что ты помнишь|покажи память|мои воспоминания)/i.test(t)){return memory.length?"Вот что сохранено в памяти этого браузера:\n\n"+memory.map(x=>"- "+x).join("\n"):"Пока память пуста. Напиши, например: «Запомни, что я предпочитаю короткие ответы»."}
if(/^(забудь всё|очисти память|удали память)/i.test(t)){memory=[];save();return "Локальная память очищена."}
let d=t.match(/^забудь[: ,-]*(.+)$/i);if(d){let before=memory.length;memory=memory.filter(x=>!x.toLowerCase().includes(d[1].toLowerCase()));save();return before===memory.length?"Не нашёл такую заметку в памяти.":"Удалил подходящие заметки из локальной памяти."}
return null}
async function send(text=input.value.trim()){if(!text||busy)return;busy=true;$("#send").disabled=true;welcome.style.display="none";hints.classList.remove("show");input.value="";input.style.height="auto";history.push({role:"user",text});add("user",text);save();let wait=typing();try{await new Promise(r=>setTimeout(r,650+Math.random()*550));let local=memoryCommand(text);let answer=local;if(!answer){let r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text,history:history.slice(-12),memory,model:$("#model").value})});let d=await r.json();answer=d.answer;var artifact=d.artifact||null}wait.remove();history.push({role:"assistant",text:answer,artifact});add("assistant",answer,artifact);save()}catch{wait.remove();add("assistant","Не удалось связаться с сервером. Попробуй ещё раз.")}finally{busy=false;$("#send").disabled=false;input.focus()}}
async function getHints(q){try{let r=await fetch("/api/suggest?q="+encodeURIComponent(q)),d=await r.json();hints.innerHTML="";(d.suggestions||[]).slice(0,5).forEach(s=>{let b=document.createElement("button");b.className="hint";b.textContent=s;b.onclick=()=>{input.value=s;send(s)};hints.append(b)});hints.classList.toggle("show",!!d.suggestions?.length)}catch{}}
input.addEventListener("input",()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,150)+"px";clearTimeout(timer);timer=setTimeout(()=>getHints(input.value.trim()),160)});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send()}});
$("#send").onclick=()=>send();
$("#new").onclick=()=>{history=[];save();render();input.focus()};
render();