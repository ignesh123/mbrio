export type Memory={id:string;content:string;category:string;source:string;confidence:number;status:string;created_at:string;updated_at:string;score?:number;embedding?:number[];degree?:number};
export type Msg={id:string;role:string;content:string;created_at?:string};
export type Conv={id:string;title:string;created_at:string;updated_at:string};
const DIM=256,STOP=new Set("the a an and or to of in is are i you my me it this that for on with as at be do does what when where who how".split(" "));
export const toks=(t:string)=>t.toLowerCase().match(/[a-z0-9']+/g)?.filter(w=>!STOP.has(w)&&w.length>1)||[];
async function sha(s:string){const b=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s));return new DataView(b).getUint32(0)}
export async function embed(text:string){const v=new Array(DIM).fill(0);const t=toks(text);const grams=[...t,...t.slice(0,-1).map((a,i)=>a+" "+t[i+1])];
 for(const g of grams){const h=await sha(g);v[h%DIM]+=((h>>8)%2===0)?1:0.6}
 const n=Math.sqrt(v.reduce((a,x)=>a+x*x,0))||1;return v.map(x=>x/n)}
export const cosine=(a:number[],b:number[])=>a.reduce((s,x,i)=>s+x*(b[i]||0),0);
export const uid=()=>Math.random().toString(16).slice(2,18);
export const now=()=>new Date().toISOString();
const seed:Memory[]=[
 ["I live in Chennai","long-term"],["My favourite language is Python","preference"],["I prefer filter coffee, less sugar","preference"],
 ["I am working on MBRIO, a local AI assistant","project"],["My gym days are Monday, Wednesday and Friday","long-term"],
 ["I want a Raspberry Pi running MBRIO at home","project"],["I study CSE with AI at SRM Ramapuram","long-term"],
 ["I prefer concise, honest answers","preference"]].map(([content,category],i)=>({id:"seed"+i,content,category,source:"demo-seed",confidence:1,status:"approved",created_at:now(),updated_at:now()}));
export class Demo{
 mem:Memory[];convs:Conv[];msgs:Record<string,Msg[]>;
 constructor(){try{const d=JSON.parse(localStorage.getItem("mbrio-demo")||"null");this.mem=d?.mem||seed;this.convs=d?.convs||[];this.msgs=d?.msgs||{}}catch{this.mem=seed;this.convs=[];this.msgs={}}}
 save(){localStorage.setItem("mbrio-demo",JSON.stringify({mem:this.mem,convs:this.convs,msgs:this.msgs}))}
 async search(q:string,limit=5){const v=await embed(q);const out:Memory[]=[];
  for(const m of this.mem.filter(m=>m.status==="approved")){const e=await embed(m.content);const s=cosine(v,e)+0.08*toks(q).filter(t=>toks(m.content).includes(t)).length;if(s>0.1)out.push({...m,score:Math.round(s*1000)/1000,embedding:e.filter((_,i)=>i%8===0)})}
  return out.sort((a,b)=>(b.score||0)-(a.score||0)).slice(0,limit)}
 extract(text:string){const pats:[RegExp,string][]=[[/remember (?:that )?(.+)/i,"long-term"],[/my (.+?) is (.+)/i,"long-term"],[/i live in ([a-z ]+)/i,"long-term"],[/i (?:like|prefer|love) (.+)/i,"preference"],[/i(?:'m| am) working on (.+)/i,"project"]];
  for(const [p,cat] of pats){const m=text.match(p);if(m){let c=p.source.includes("my (")?`My ${m[1]} is ${m[2].trim().replace(/\.$/,"")}`:p.source.includes("live")?`I live in ${m[1].trim().replace(/\.$/,"")}`:p.source.includes("working")?`I am working on ${m[1].trim().replace(/\.$/,"")}`:m[1].trim().replace(/\.$/,"");return[{content:c[0].toUpperCase()+c.slice(1),category:cat}]}}
  return[]}
 reply(q:string,mem:Memory[]){const low=q.toLowerCase();
  if(/^(hi|hello|hey)\b/.test(low)&&low.length<30)return "Hey, I'm MBRIO. I remember what you teach me — try “remember my city is Chennai”, then ask me about it.";
  if(low.includes("what do you remember"))return mem.length?"From your local memory:\n"+mem.map(m=>"• "+m.content).join("\n"):"No approved memories yet.";
  if(mem.length&&q.includes("?"))return `From your local memory: ${mem[0].content}.\n\n(Demo fallback — backend/Ollama not connected in this preview, so I'm answering from stored memory, not faking AI generation.)`;
  return "I'm in demo fallback mode (no backend/Ollama connected here), so I won't fake an AI reply or send this to the cloud. I can still store and recall memories — run the FastAPI backend + Ollama for full local inference."}
}
export async function api(path:string,opts?:RequestInit){const r=await fetch(path,{headers:{"Content-Type":"application/json"},...opts});if(!r.ok)throw new Error(String(r.status));return r.json()}
