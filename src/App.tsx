import {useEffect,useMemo,useRef,useState} from 'react';
import {Brain,MessageSquare,Network,Search,Settings,Shield,Activity,Mic,Send,Plus,Copy,Check,Trash2,Pencil,Volume2,Square,X,Sparkles,Database,Cpu,HardDrive,Wifi,Clock,Download,Paperclip,Lightbulb,History,CircleStop} from 'lucide-react';
import {Demo,Memory,Msg,Conv,api,uid,now,embed,cosine} from './lib';

const CAT:Record<string,string>={'short-term':'#f5c86b','long-term':'#3ecf8e','preference':'#7cc7ff','project':'#c792ea'};
const demo=new Demo();
type View='chat'|'memory'|'graph'|'inspect'|'system'|'settings';
export default function App(){
 const [view,setView]=useState<View>('chat');const [backend,setBackend]=useState<boolean|null>(null);
 const [convs,setConvs]=useState<Conv[]>(demo.convs);const [cid,setCid]=useState<string>('');
 const [msgs,setMsgs]=useState<Msg[]>([]);const [input,setInput]=useState('');const [busy,setBusy]=useState(false);
 const [memories,setMemories]=useState<Memory[]>(demo.mem);const [engine,setEngine]=useState('checking…');
 const [toast,setToast]=useState('');const [copied,setCopied]=useState('');
 const [voice,setVoice]=useState(false);const [transcript,setTranscript]=useState('');const [secs,setSecs]=useState(0);
 const recog=useRef<any>(null);const timer=useRef<any>(null);
 const say=(t:string)=>{setToast(t);setTimeout(()=>setToast(''),2600)};
 useEffect(()=>{api('/api/health').then(h=>{setBackend(true);setEngine(h.ollama?.available&&h.ollama?.model_present?`Ollama · ${h.ollama.active_model}`:'Local fallback (Ollama unavailable)');refresh()}).catch(()=>{setBackend(false);setEngine('Demo fallback · local memory only')})},[]);
 async function refresh(){try{setConvs(await api('/api/conversations'));setMemories(await api('/api/memories'))}catch{}}
 function persistDemo(){demo.mem=memories;demo.convs=convs;demo.save()}
 useEffect(()=>{if(backend===false)persistDemo()},[memories,convs,backend]);
 async function openConv(c:Conv){setCid(c.id);setView('chat');
   if(backend){setMsgs(await api(`/api/conversations/${c.id}/messages`))}else setMsgs(demo.msgs[c.id]||[])}
 function newChat(){setCid('');setMsgs([]);setView('chat')}
 async function send(text=input){
   const q=text.trim();if(!q||busy)return;setInput('');setBusy(true);
   const userMsg:Msg={id:uid(),role:'user',content:q,created_at:now()};setMsgs(m=>[...m,userMsg]);
   if(backend){
     try{
       const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:q,conversation_id:cid||null})});
       const reader=r.body!.getReader();const dec=new TextDecoder();let buf='',full='';const aid=uid();
       setMsgs(m=>[...m,{id:aid,role:'assistant',content:''}]);
       while(true){const {done,value}=await reader.read();if(done)break;buf+=dec.decode(value);
         for(const line of buf.split('\n\n')){if(!line.startsWith('data:'))continue;try{const d=JSON.parse(line.slice(5));
           if(d.type==='meta'){setCid(d.conversation_id);setEngine(d.engine==='ollama'?`Ollama · ${d.model}`:'Local fallback (Ollama unavailable)');
             if(d.candidates?.length)say('Memory candidate saved for your approval in Memory')}
           if(d.type==='token'){full+=d.content;setMsgs(m=>m.map(x=>x.id===aid?{...x,content:full}:x))}}catch{}}
         buf=buf.split('\n\n').pop()||''}
       refresh();
     }catch{setMsgs(m=>[...m,{id:uid(),role:'assistant',content:'Backend error — nothing was sent to the cloud. Check the FastAPI server is running on :8000.'}])}
   }else{
     let id=cid;if(!id){id=uid();const c={id,title:q.slice(0,48),created_at:now(),updated_at:now()};setConvs(cs=>[c,...cs]);demo.convs=[c,...demo.convs];setCid(id)}
     const relevant=await demo.search(q);const cands=demo.extract(q);
     if(cands.length){const nm:Memory={id:uid(),content:cands[0].content,category:cands[0].category,source:'chat-extraction',confidence:.85,status:'pending',created_at:now(),updated_at:now()};
       if(!memories.some(m=>m.content.toLowerCase()===nm.content.toLowerCase())){setMemories(ms=>[nm,...ms]);say('Memory candidate pending your approval')}}
     const full=demo.reply(q,relevant);const aid=uid();setMsgs(m=>[...m,{id:aid,role:'assistant',content:''}]);
     let i=0;const words=full.split(' ');
     await new Promise<void>(res=>{const iv=setInterval(()=>{i++;setMsgs(m=>m.map(x=>x.id===aid?{...x,content:words.slice(0,i).join(' ')}:x));if(i>=words.length){clearInterval(iv);res()}},24)});
     demo.msgs[id]=[...(demo.msgs[id]||[]),userMsg,{id:aid,role:'assistant',content:full}];demo.save();
   }
   setBusy(false);
 }
 function startVoice(){setVoice(true);setTranscript('');setSecs(0);
   timer.current=setInterval(()=>setSecs(s=>s+1),1000);
   const SR=(window as any).SpeechRecognition||(window as any).webkitSpeechRecognition;
   if(SR){const r=new SR();r.continuous=true;r.interimResults=true;r.onresult=(e:any)=>{let t='';for(const res of e.results)t+=res[0].transcript;setTranscript(t)};r.onerror=()=>setTranscript(t=>t||'Microphone unavailable — type below instead.');r.start();recog.current=r}
   else setTranscript('Speech recognition not supported in this browser — type below (Whisper can be wired locally, see README).')}
 function stopVoice(){clearInterval(timer.current);try{recog.current?.stop()}catch{}}
 function speak(text:string){try{const u=new SpeechSynthesisUtterance(text);speechSynthesis.cancel();speechSynthesis.speak(u)}catch{}}
 const pending=memories.filter(m=>m.status==='pending');
 return <div className="min-h-screen flex bg-ink">
  <aside className="hidden md:flex w-72 shrink-0 flex-col border-r border-line bg-[#0e1318] p-4 gap-1">
    <div className="flex items-center gap-3 px-2 py-3"><div className="w-10 h-10 rounded-2xl bg-mint/15 border border-mint/40 grid place-items-center"><Brain className="text-mint" size={22}/></div>
    <div><div className="font-bold tracking-[.25em]">MBRIO</div><div className="text-xs text-zinc-400">Intelligence that remembers</div></div></div>
    <div className="mx-2 mb-3 text-xs px-3 py-2 rounded-xl bg-white/5 border border-line flex items-center gap-2"><span className={`w-2 h-2 rounded-full ${backend?'bg-mint':'bg-amber-400'} pulseDot`}/>{engine}</div>
    {([['chat',MessageSquare,'Chat'],['memory',Database,'Memories'],['graph',Network,'Memory Graph'],['inspect',Search,'Retrieval Inspector'],['system',Activity,'System'],['settings',Settings,'Settings & Privacy']] as const).map(([v,Icon,label])=>
      <button key={v} onClick={()=>setView(v)} className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm ${view===v?'bg-mint/15 text-mint':'text-zinc-300 hover:bg-white/5'}`}><Icon size={18}/>{label}{v==='memory'&&pending.length>0&&<span className="ml-auto bg-amber-400 text-black text-xs font-bold rounded-full px-2">{pending.length}</span>}</button>)}
    <button onClick={newChat} className="mt-3 flex items-center justify-center gap-2 bg-mint text-black font-semibold rounded-xl py-2.5"><Plus size={18}/>New conversation</button>
    <div className="mt-4 text-xs uppercase tracking-widest text-zinc-500 px-2">Threads</div>
    <div className="overflow-y-auto flex-1 space-y-1">{convs.map(c=><button key={c.id} onClick={()=>openConv(c)} className={`w-full text-left px-3 py-2 rounded-lg text-sm truncate ${cid===c.id?'bg-white/10':'text-zinc-400 hover:bg-white/5'}`}>{c.title}</button>)}
    {!convs.length&&<p className="text-xs text-zinc-600 px-2">No conversations yet</p>}</div>
    <div className="text-xs text-zinc-500 px-2 flex gap-2"><Shield size={14} className="text-mint"/>Local-first · no telemetry · no cloud by default</div>
  </aside>
  <main className="flex-1 min-w-0 flex flex-col">
    <header className="md:hidden flex items-center gap-2 p-3 border-b border-line overflow-x-auto">
      <span className="font-bold tracking-[.2em] mr-1">MBRIO</span>
      {(['chat','memory','graph','inspect','system','settings'] as View[]).map(v=><button key={v} onClick={()=>setView(v)} className={`px-3 py-1.5 rounded-full text-xs capitalize whitespace-nowrap ${view===v?'bg-mint text-black font-semibold':'bg-white/5'}`}>{v}</button>)}
    </header>
    {view==='chat'&&<Chat msgs={msgs} input={input} setInput={setInput} send={send} busy={busy} copied={copied} setCopied={setCopied} speak={speak} startVoice={startVoice} memories={memories} setMsgs={setMsgs} backend={!!backend} say={say}/>}
    {view==='memory'&&<MemoryDash memories={memories} setMemories={setMemories} backend={!!backend} refresh={refresh} say={say} convs={convs}/>}
    {view==='graph'&&<Graph memories={memories.filter(m=>m.status==='approved')}/>}
    {view==='inspect'&&<Inspector memories={memories.filter(m=>m.status==='approved')} backend={!!backend}/>}
    {view==='system'&&<SystemView backend={backend} memories={memories} convs={convs}/>}
    {view==='settings'&&<SettingsView backend={!!backend} say={say} setMemories={setMemories} setConvs={setConvs}/>}
  </main>
  {voice&&<div className="fixed inset-0 bg-black/80 backdrop-blur grid place-items-center z-50 p-4">
    <div className="w-full max-w-lg bg-panel border border-line rounded-3xl p-6 text-center fadeUp">
      <div className="text-xs tracking-widest text-mint uppercase">Voice · local only · no cloud</div>
      <div className="text-4xl font-light mt-2 tabular-nums">{String(Math.floor(secs/60)).padStart(2,'0')}:{String(secs%60).padStart(2,'0')}</div>
      <div className="flex items-end justify-center gap-1 h-20 my-4">{Array.from({length:36}).map((_,i)=><div key={i} className="w-1.5 rounded bg-mint pulseDot" style={{height:`${14+Math.abs(Math.sin(i*1.7+secs))*56}px`,animationDelay:`${i*60}ms`}}/>)}</div>
      <textarea value={transcript} onChange={e=>setTranscript(e.target.value)} placeholder="Listening… transcript appears here" className="w-full bg-ink border border-line rounded-2xl p-3 min-h-24"/>
      <div className="flex flex-wrap gap-2 justify-center mt-4">
        <button onClick={stopVoice} className="px-4 py-2 rounded-full bg-white/10 flex gap-2"><CircleStop size={18}/>Stop</button>
        <button onClick={()=>{stopVoice();setVoice(false);if(transcript.trim())send(transcript)}} className="px-4 py-2 rounded-full bg-mint text-black font-semibold">Send to MBRIO</button>
        <button onClick={()=>{const nm:Memory={id:uid(),content:transcript.trim(),category:'short-term',source:'voice-note',confidence:1,status:'pending',created_at:now(),updated_at:now()};if(nm.content){setMemories(ms=>[nm,...ms]);say('Voice note saved as pending memory')}stopVoice();setVoice(false)}} className="px-4 py-2 rounded-full bg-white/10">Save as memory</button>
        <button onClick={()=>{stopVoice();setVoice(false)}} className="px-4 py-2 rounded-full bg-white/5"><X size={18}/></button>
      </div><p className="text-xs text-zinc-500 mt-3">Browser speech recognition may use the browser vendor's service; Whisper local integration is documented in the README. Nothing is saved until you choose.</p>
    </div></div>}
  {toast&&<div className="fixed bottom-5 left-1/2 -translate-x-1/2 bg-mint text-black font-medium px-4 py-2 rounded-full z-50 fadeUp">{toast}</div>}
 </div>
}

function Chat(p:any){
 const end=useRef<HTMLDivElement>(null);useEffect(()=>{end.current?.scrollIntoView({behavior:'smooth'})},[p.msgs]);
 const suggestions=['Remember my city is Chennai','What do you remember about me?','What do I prefer?','Help me plan my project'];
 return <div className="flex-1 flex flex-col min-h-0">
  <div className="flex-1 overflow-y-auto px-4 py-6">
   {!p.msgs.length?<div className="max-w-3xl mx-auto pt-10 fadeUp">
     <div className="flex gap-2 mb-8 flex-wrap">{['Local AI','Memory','Private','Offline-ready'].map(t=><span key={t} className="px-3 py-1 rounded-full bg-white/5 border border-line text-xs text-zinc-300">{t}</span>)}</div>
     <h1 className="text-4xl md:text-5xl font-light leading-tight">Good {new Date().getHours()<12?'morning':new Date().getHours()<18?'afternoon':'evening'}.<br/><span className="text-zinc-400">What should MBRIO remember?</span></h1>
     <p className="text-zinc-400 mt-4 max-w-xl">A personal AI with persistent, inspectable memory. Your data stays on this device; inference runs through your local Ollama when available.</p>
     <div className="grid sm:grid-cols-2 gap-3 mt-8">{suggestions.map(s=><button key={s} onClick={()=>p.send(s)} className="text-left p-4 rounded-2xl bg-panel border border-line hover:border-mint/50 flex gap-3"><Lightbulb className="text-mint shrink-0" size={18}/><span className="text-sm">{s}</span></button>)}</div>
     <div className="mt-6 flex items-center gap-2 text-xs text-zinc-500"><History size={14}/>{p.memories.filter((m:Memory)=>m.status==='approved').length} approved memories stored locally</div>
   </div>
   :<div className="max-w-3xl mx-auto space-y-5">{p.msgs.map((m:Msg)=><div key={m.id} className={`flex ${m.role==='user'?'justify-end':''}`}>
     <div className={`max-w-[85%] rounded-3xl px-4 py-3 whitespace-pre-wrap leading-relaxed ${m.role==='user'?'bg-mint text-black rounded-br-md':'bg-panel border border-line rounded-bl-md'}`}>
       {m.content||<span className="pulseDot">●●●</span>}
       {m.role==='assistant'&&m.content&&<div className="flex gap-2 mt-2 text-zinc-400">
         <button title="Copy" onClick={()=>{navigator.clipboard?.writeText(m.content);p.setCopied(m.id)}}>{p.copied===m.id?<Check size={15} className="text-mint"/>:<Copy size={15}/>}</button>
         <button title="Listen" onClick={()=>p.speak(m.content)}><Volume2 size={15}/></button></div>}
       {m.role==='user'&&<button title="Edit" className="block ml-auto mt-1 opacity-60" onClick={async()=>{const t=prompt('Edit message',m.content);if(t){p.setMsgs((ms:Msg[])=>ms.map(x=>x.id===m.id?{...x,content:t}:x));if(p.backend)await api(`/api/messages/${m.id}`,{method:'PATCH',body:JSON.stringify({content:t})}).catch(()=>{});p.say('Message edited')}}}><Pencil size={13}/></button>}
     </div></div>)}<div ref={end}/></div>}
  </div>
  <div className="p-4"><div className="max-w-3xl mx-auto bg-panel border border-line rounded-3xl p-2 flex items-end gap-2 shadow-2xl">
    <button className="p-2.5 text-zinc-400" title="Attach (coming with local file memory)" onClick={()=>p.say('Attachments arrive with local file memory — see roadmap')}><Paperclip size={20}/></button>
    <textarea value={p.input} onChange={e=>p.setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();p.send()}}}
      placeholder="Ask MBRIO, or teach it: “remember …”" rows={1} className="flex-1 bg-transparent resize-none py-2.5 max-h-32 border-0" style={{boxShadow:'none'}}/>
    <button onClick={p.startVoice} className="p-2.5 rounded-full bg-white/5 hover:text-mint" title="Voice"><Mic size={20}/></button>
    <button onClick={()=>p.send()} disabled={p.busy} className="p-3 rounded-full bg-mint text-black disabled:opacity-40"><Send size={18}/></button>
  </div><p className="text-center text-xs text-zinc-600 mt-2">Deep thinking = semantic memory retrieval · MBRIO can be wrong — memories are inspectable and deletable</p></div>
 </div>
}

function MemoryDash(p:any){
 const [q,setQ]=useState('');const [cat,setCat]=useState('all');const [filter,setFilter]=useState('all');
 const [form,setForm]=useState({content:'',category:'long-term'});
 const list=p.memories.filter((m:Memory)=>(cat==='all'||m.category===cat)&&(filter==='all'||m.status===filter)&&m.content.toLowerCase().includes(q.toLowerCase()));
 const counts=useMemo(()=>Object.fromEntries(['short-term','long-term','preference','project'].map(c=>[c,p.memories.filter((m:Memory)=>m.category===c&&m.status==='approved').length])),[p.memories]);
 async function add(){if(!form.content.trim())return;
   if(p.backend){await api('/api/memories',{method:'POST',body:JSON.stringify(form)});p.refresh()}
   else p.setMemories((ms:Memory[])=>[{id:uid(),...form,source:'user',confidence:1,status:'approved',created_at:now(),updated_at:now()},...ms]);
   setForm({...form,content:''});p.say('Memory stored locally')}
 async function patch(m:Memory,body:any){if(p.backend){await api(`/api/memories/${m.id}`,{method:'PATCH',body:JSON.stringify(body)});p.refresh()}
   else p.setMemories((ms:Memory[])=>ms.map(x=>x.id===m.id?{...x,...body,updated_at:now()}:x))}
 async function del(m:Memory){if(p.backend){await api(`/api/memories/${m.id}`,{method:'DELETE'});p.refresh()}
   else p.setMemories((ms:Memory[])=>ms.filter(x=>x.id!==m.id));p.say('Memory deleted')}
 return <div className="flex-1 overflow-y-auto p-5 md:p-8"><div className="max-w-5xl mx-auto fadeUp">
  <h1 className="text-3xl font-light">Memory <span className="text-mint">dashboard</span></h1>
  <p className="text-zinc-400 text-sm mt-1">Persistent · inspectable · you control every memory. Status: <span className="text-mint">● local database healthy</span> · {p.convs.length} sessions · {p.memories.filter((m:Memory)=>m.status==='pending').length} in approval queue</p>
  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-6">{Object.entries(counts).map(([c,n]:any)=><button key={c} onClick={()=>setCat(c)} className="p-4 rounded-2xl bg-panel border border-line text-left"><div className="text-2xl font-semibold" style={{color:CAT[c]}}>{n}</div><div className="text-xs text-zinc-400 capitalize">{c} memories</div></button>)}</div>
  <div className="flex flex-wrap gap-2 mt-5">
    <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search memories…" className="flex-1 min-w-48 bg-panel border border-line rounded-xl px-3 py-2.5"/>
    {['all','approved','pending'].map(f=><button key={f} onClick={()=>setFilter(f)} className={`px-3 py-2 rounded-xl text-sm capitalize ${filter===f?'bg-mint text-black font-semibold':'bg-white/5'}`}>{f}</button>)}
    <button onClick={()=>setCat('all')} className="px-3 py-2 rounded-xl bg-white/5 text-sm">All categories</button></div>
  <div className="flex flex-wrap gap-2 mt-3 bg-panel border border-line rounded-2xl p-3">
    <input value={form.content} onChange={e=>setForm({...form,content:e.target.value})} placeholder="Teach MBRIO a memory…" className="flex-1 min-w-52 bg-ink border border-line rounded-xl px-3 py-2.5"/>
    <select value={form.category} onChange={e=>setForm({...form,category:e.target.value})} className="bg-ink border border-line rounded-xl px-3">{Object.keys(CAT).map(c=><option key={c}>{c}</option>)}</select>
    <button onClick={add} className="bg-mint text-black font-semibold px-4 rounded-xl">Store</button></div>
  <div className="mt-5 space-y-2">{list.map((m:Memory)=><div key={m.id} className="p-4 rounded-2xl bg-panel border border-line flex gap-3 items-start">
    <span className="w-2.5 h-2.5 rounded-full mt-1.5 shrink-0" style={{background:CAT[m.category]}}/>
    <div className="flex-1 min-w-0"><div>{m.content}</div>
    <div className="text-xs text-zinc-500 mt-1 capitalize">{m.category} · {m.status} · source: {m.source} · confidence {Math.round(m.confidence*100)}% · {new Date(m.created_at).toLocaleDateString()}</div></div>
    {m.status==='pending'&&<><button onClick={()=>patch(m,{status:'approved'})} className="text-mint text-sm font-semibold">Approve</button><button onClick={()=>del(m)} className="text-red-400 text-sm">Reject</button></>}
    <button onClick={()=>{const t=prompt('Edit memory',m.content);if(t)patch(m,{content:t})}} className="text-zinc-400"><Pencil size={16}/></button>
    <button onClick={()=>del(m)} className="text-zinc-400 hover:text-red-400"><Trash2 size={16}/></button></div>)}
  {!list.length&&<div className="p-10 text-center text-zinc-500 border border-dashed border-line rounded-3xl">No memories match. Teach MBRIO something above.</div>}</div>
  <h2 className="mt-8 mb-3 text-lg">Activity timeline</h2>
  <div className="space-y-2">{[...p.memories].sort((a:Memory,b:Memory)=>b.created_at.localeCompare(a.created_at)).slice(0,8).map((m:Memory)=>
    <div key={m.id} className="flex gap-3 text-sm text-zinc-400"><Clock size={15} className="mt-0.5 text-mint"/><span><b className="text-zinc-200 capitalize">{m.source}</b> · {m.content} <span className="text-zinc-600">({new Date(m.created_at).toLocaleString()})</span></span></div>)}</div>
 </div></div>
}

function Graph({memories}:{memories:Memory[]}){
 const [sel,setSel]=useState<Memory|null>(null);const [edges,setEdges]=useState<any[]>([]);const [th,setTh]=useState(0.25);
 useEffect(()=>{(async()=>{const out:any[]=[];
   const vecs=await Promise.all(memories.map(m=>embed(m.content)));
   memories.forEach((a,i)=>memories.forEach((b,j)=>{if(j>i){const s=cosine(vecs[i],vecs[j]);if(s>=th)out.push({a:a.id,b:b.id,w:s})}}));
   setEdges(out)})()},[memories,th]);
 const pos=useMemo(()=>memories.map((m,i)=>{const a=(i/Math.max(memories.length,1))*Math.PI*2;const r=34+(i%3)*9;return{x:50+Math.cos(a)*r,y:50+Math.sin(a)*r*0.82}}),[memories]);
 const byId=Object.fromEntries(memories.map((m,i)=>[m.id,i]));
 return <div className="flex-1 overflow-y-auto p-5 md:p-8"><div className="max-w-6xl mx-auto fadeUp">
  <h1 className="text-3xl font-light">Memory <span className="text-mint">graph</span></h1>
  <p className="text-zinc-400 text-sm mt-1">Nodes are real stored memories; edges are cosine similarity of their local embeddings. Click a node to inspect.</p>
  <label className="text-sm text-zinc-400 flex gap-3 items-center mt-4">Similarity threshold {th.toFixed(2)}<input type="range" min="0.05" max="0.7" step="0.01" value={th} onChange={e=>setTh(+e.target.value)} className="accent-emerald-400"/></label>
  <div className="grid lg:grid-cols-[1fr_300px] gap-4 mt-4">
   <div className="relative bg-panel border border-line rounded-3xl h-[520px] overflow-hidden">
    <svg className="absolute inset-0 w-full h-full">{edges.map((e,i)=><line key={i} x1={pos[byId[e.a]].x+'%'} y1={pos[byId[e.a]].y+'%'} x2={pos[byId[e.b]].x+'%'} y2={pos[byId[e.b]].y+'%'} stroke="#3ecf8e" strokeOpacity={0.15+e.w*0.6} strokeWidth={1+e.w*2}/>)}</svg>
    {memories.map((m,i)=><button key={m.id} onClick={()=>setSel(m)} title={m.content}
      className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-2 grid place-items-center text-[10px] font-bold text-black transition hover:scale-125"
      style={{left:pos[i].x+'%',top:pos[i].y+'%',width:34+edges.filter(e=>e.a===m.id||e.b===m.id).length*5,height:34+edges.filter(e=>e.a===m.id||e.b===m.id).length*5,background:CAT[m.category],borderColor:sel?.id===m.id?'#fff':'transparent'}}>
      {m.content.split(' ').slice(0,2).map(w=>w[0]).join('').toUpperCase()}</button>)}
    {!memories.length&&<div className="grid place-items-center h-full text-zinc-500">No approved memories yet</div>}
   </div>
   <div className="bg-panel border border-line rounded-3xl p-5">
     <h3 className="font-semibold mb-3">Inspector</h3>
     {sel?<><p className="leading-relaxed">{sel.content}</p><div className="text-xs text-zinc-400 mt-3 space-y-1 capitalize">
       <div>Category: <span style={{color:CAT[sel.category]}}>{sel.category}</span></div><div>Source: {sel.source}</div>
       <div>Created: {new Date(sel.created_at).toLocaleString()}</div>
       <div>Connections: {edges.filter(e=>e.a===sel.id||e.b===sel.id).length}</div></div>
       <h4 className="text-sm font-semibold mt-4 mb-2">Linked memories</h4>
       {edges.filter(e=>e.a===sel.id||e.b===sel.id).map((e,i)=>{const o=memories[byId[e.a===sel.id?e.b:e.a]];return <button key={i} onClick={()=>setSel(o)} className="block text-left text-sm text-zinc-300 hover:text-mint py-1">{o.content} <span className="text-zinc-500">({e.w.toFixed(2)})</span></button>})}</>
     :<p className="text-sm text-zinc-500">Select a node. Communities form around shared topics — preferences, projects and facts cluster by meaning, not keywords alone.</p>}
     <div className="mt-5 space-y-1">{Object.entries(CAT).map(([c,col])=><div key={c} className="flex items-center gap-2 text-xs capitalize text-zinc-400"><span className="w-2.5 h-2.5 rounded-full" style={{background:col}}/>{c}</div>)}</div>
   </div></div></div></div>
}

function Inspector(p:any){
 const [q,setQ]=useState('What coffee do I like?');const [th,setTh]=useState(0.1);const [res,setRes]=useState<any>(null);const [loading,setLoading]=useState(false);
 async function run(){setLoading(true);
   if(p.backend){try{setRes(await api(`/api/memories/inspect?q=${encodeURIComponent(q)}&threshold=${th}`));setLoading(false);return}catch{}}
   const v=await embed(q);const rows=[];
   for(const m of p.memories){const e=await embed(m.content);const s=cosine(v,e);if(s>=th)rows.push({...m,score:Math.round(s*10000)/10000,embedding:e.filter((_,i)=>i%8===0)})}
   rows.sort((a,b)=>b.score-a.score);
   setRes({query:q,threshold:th,query_embedding:v.filter((_,i)=>i%8===0),best_score:rows[0]?.score||0,results:rows});setLoading(false)}
 useEffect(()=>{run()},[]);
 const heat=(vals:number[])=><div className="flex gap-[2px] flex-wrap">{vals.map((v,i)=><div key={i} title={v.toFixed(3)} className="w-3 h-3 rounded-[3px]" style={{background:v>=0?`rgba(62,207,142,${Math.min(1,Math.abs(v)*3)})`:`rgba(244,114,182,${Math.min(1,Math.abs(v)*3)})`}}/>)}</div>;
 return <div className="flex-1 overflow-y-auto p-5 md:p-8"><div className="max-w-5xl mx-auto fadeUp">
  <h1 className="text-3xl font-light">Retrieval <span className="text-mint">inspector</span></h1>
  <p className="text-zinc-400 text-sm mt-1">Contextual memory retrieval, made transparent: real local embedding vectors, cosine similarity, thresholding.</p>
  <div className="flex flex-wrap gap-2 mt-5"><input value={q} onChange={e=>setQ(e.target.value)} className="flex-1 min-w-56 bg-panel border border-line rounded-xl px-3 py-2.5"/>
   <button onClick={run} className="bg-mint text-black font-semibold px-4 rounded-xl">{loading?'Searching…':'Vector search'}</button></div>
  <label className="text-sm text-zinc-400 flex gap-3 items-center mt-4">Threshold {th.toFixed(2)}<input type="range" min="0" max="0.8" step="0.01" value={th} onChange={e=>setTh(+e.target.value)} className="accent-emerald-400"/></label>
  {res&&<><div className="grid sm:grid-cols-3 gap-3 mt-5">
    <div className="p-4 bg-panel border border-line rounded-2xl"><div className="text-2xl text-mint font-semibold">{res.best_score.toFixed(3)}</div><div className="text-xs text-zinc-400">Best cosine similarity</div></div>
    <div className="p-4 bg-panel border border-line rounded-2xl"><div className="text-2xl font-semibold">{res.results.length}</div><div className="text-xs text-zinc-400">Memories above threshold</div></div>
    <div className="p-4 bg-panel border border-line rounded-2xl"><div className="text-xs text-zinc-400 mb-2">Query embedding (32 of 256 dims)</div>{heat(res.query_embedding)}</div></div>
   <div className="space-y-2 mt-5">{res.results.map((m:any,i:number)=><div key={m.id} className="p-4 bg-panel border border-line rounded-2xl">
     <div className="flex gap-3 items-start"><span className="text-mint font-bold">#{i+1}</span><div className="flex-1">{m.content}
       <div className="h-1.5 bg-white/5 rounded mt-2"><div className="h-full bg-mint rounded" style={{width:`${Math.min(100,m.score*100)}%`}}/></div>
       <div className="mt-2">{heat(m.embedding||[])}</div></div>
     <span className="font-mono text-mint">{m.score.toFixed(3)}</span></div></div>)}
   {!res.results.length&&<p className="text-zinc-500 p-6 text-center border border-dashed border-line rounded-2xl">Nothing above threshold — MBRIO injects no memory rather than guessing.</p>}</div></>}
 </div></div>
}

function SystemView(p:any){
 const [s,setS]=useState<any>(null);
 useEffect(()=>{if(p.backend)api('/api/system').then(setS).catch(()=>{})},[p.backend]);
 const gb=(n?:number)=>n?(n/1e9).toFixed(1)+' GB':'—';
 const cards=s?[[Cpu,'CPU load',s.cpu_load_percent!=null?s.cpu_load_percent+'%':'—'],[Activity,'RAM',`${gb(s.ram_used_bytes)} / ${gb(s.ram_total_bytes)}`],
  [HardDrive,'Storage free',gb(s.storage_free_bytes)],[Database,'Memory DB',`${(s.db_size_bytes/1024).toFixed(0)} KB · SQLite`],
  [Wifi,'Network',s.network_online?'Online (not required)':'Offline — fully functional'],[Brain,'Ollama',s.ollama.available?(s.ollama.model_present?s.ollama.active_model:'running, model missing'):'not detected — local fallback']]
  :[[Cpu,'Runtime','Demo preview (no backend)'],[Database,'Memories',String(p.memories.length)],[MessageSquare,'Sessions',String(p.convs.length)],[Shield,'Telemetry','None'],[Wifi,'Cloud','Never by default'],[Brain,'Model','llama3.2:3b via Ollama when running']];
 return <div className="flex-1 overflow-y-auto p-5 md:p-8"><div className="max-w-5xl mx-auto fadeUp">
  <h1 className="text-3xl font-light">System <span className="text-mint">status</span></h1>
  <p className="text-zinc-400 text-sm mt-1">{p.backend?'Live from the local FastAPI backend.':'Backend not connected in this preview — run it locally for live metrics (README).'}</p>
  <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-6">{cards.map(([Icon,label,val]:any)=>
   <div key={label} className="p-5 bg-panel border border-line rounded-3xl"><Icon className="text-mint mb-3" size={22}/><div className="text-lg font-medium break-words">{val}</div><div className="text-xs text-zinc-500 mt-1">{label}</div></div>)}</div>
  <div className="mt-6 p-5 bg-panel border border-line rounded-3xl text-sm text-zinc-300 leading-relaxed">
   <b className="text-white">Network transparency:</b> MBRIO makes no outbound calls by default. The only optional network target is your own Ollama runtime
   ({s?.ollama?.active_model||'llama3.2:3b'}). No API keys, no telemetry, no cloud memory.</div>
 </div></div>
}

function SettingsView(p:any){
 const [model,setModel]=useState('llama3.2:3b');const [base,setBase]=useState('http://localhost:11434');
 const [approval,setApproval]=useState(true);const [retention,setRetention]=useState('7');
 async function save(){if(p.backend)await api('/api/settings',{method:'PUT',body:JSON.stringify({model:{model,base_url:base,embedding_model:'nomic-embed-text'},privacy:{cloud_allowed:false,telemetry:false,auto_extract:true,require_memory_approval:approval},retention:{short_term_days:+retention,long_term:'forever'}})}).catch(()=>{});
   p.say('Settings saved locally')}
 return <div className="flex-1 overflow-y-auto p-5 md:p-8"><div className="max-w-3xl mx-auto fadeUp space-y-4">
  <h1 className="text-3xl font-light">Settings & <span className="text-mint">privacy</span></h1>
  <section className="p-5 bg-panel border border-line rounded-3xl space-y-3"><h3 className="font-semibold flex gap-2"><Cpu size={18} className="text-mint"/>Local model (Ollama)</h3>
   <label className="block text-sm text-zinc-400">Model<input value={model} onChange={e=>setModel(e.target.value)} className="mt-1 w-full bg-ink border border-line rounded-xl px-3 py-2.5 text-white"/></label>
   <label className="block text-sm text-zinc-400">Ollama base URL<input value={base} onChange={e=>setBase(e.target.value)} className="mt-1 w-full bg-ink border border-line rounded-xl px-3 py-2.5 text-white"/></label>
   <p className="text-xs text-zinc-500">Pi guidance: 4 GB → llama3.2:1b / qwen2.5:1.5b · 8 GB → llama3.2:3b. Embeddings: nomic-embed-text optional; built-in local vectors work offline.</p></section>
  <section className="p-5 bg-panel border border-line rounded-3xl space-y-3"><h3 className="font-semibold flex gap-2"><Shield size={18} className="text-mint"/>Privacy</h3>
   <label className="flex justify-between text-sm">Require my approval for extracted memories<input type="checkbox" checked={approval} onChange={e=>setApproval(e.target.checked)} className="accent-emerald-400 w-5 h-5"/></label>
   <label className="flex justify-between text-sm text-zinc-400">Cloud AI providers<span className="text-mint font-semibold">Off — always</span></label>
   <label className="flex justify-between text-sm text-zinc-400">Telemetry<span className="text-mint font-semibold">None</span></label>
   <label className="block text-sm text-zinc-400">Short-term memory retention (days)<input type="number" value={retention} onChange={e=>setRetention(e.target.value)} className="mt-1 w-full bg-ink border border-line rounded-xl px-3 py-2.5 text-white"/></label></section>
  <button onClick={save} className="bg-mint text-black font-semibold px-5 py-2.5 rounded-xl">Save settings</button>
  <section className="p-5 bg-panel border border-line rounded-3xl space-y-3"><h3 className="font-semibold">Your data</h3>
   <div className="flex flex-wrap gap-2">
    <button className="px-4 py-2 rounded-xl bg-white/5 flex gap-2" onClick={async()=>{const data=p.backend?await api('/api/export'):JSON.parse(localStorage.getItem('mbrio-demo')||'{}');
      const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download='mbrio-export.json';a.click()}}><Download size={16}/>Export everything</button>
    <button className="px-4 py-2 rounded-xl bg-red-500/15 text-red-300" onClick={async()=>{if(!confirm('Delete ALL local MBRIO data?'))return;
      if(p.backend)await api('/api/data',{method:'DELETE'}).catch(()=>{});localStorage.removeItem('mbrio-demo');p.setMemories([]);p.setConvs([]);p.say('All local data deleted')}}>Delete all data</button>
   </div><p className="text-xs text-zinc-500">Voice: browser speech in/out built in. Whisper (recognition) and Piper (synthesis) local integration points are documented in the README.</p></section>
 </div></div>
}
