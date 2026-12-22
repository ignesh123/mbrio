import json, os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from .db import DB, now, uid
from .memory import MemoryEngine, public, CATEGORIES
from .inference import Ollama, local_reply
from .system import status as sys_status
from .embeddings import embed, cosine

db=DB(); mem=MemoryEngine(db)
def ollama():
    cfg=db.setting("model",{})
    return Ollama(cfg.get("base_url"),cfg.get("model"))
app=FastAPI(title="MBRIO API",version="1.0.0",description="Local-first personal AI. No telemetry, no cloud by default.")
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_methods=["*"],allow_headers=["*"])

class ChatIn(BaseModel): message:str; conversation_id:str|None=None
class ConvIn(BaseModel): title:str="New conversation"
class MsgEdit(BaseModel): content:str
class MemIn(BaseModel): content:str; category:str="long-term"; source:str="user"
class MemEdit(BaseModel): content:str|None=None; category:str|None=None; status:str|None=None
class SettingsIn(BaseModel): model:dict|None=None; privacy:dict|None=None; retention:dict|None=None

@app.get("/api/health")
def health(): return {"ok":True,"service":"mbrio","local_first":True,"ollama":ollama().health()}
@app.get("/api/system")
def system(): return sys_status(db.path,ollama())
@app.get("/api/settings")
def get_settings(): return {"model":db.setting("model",{"base_url":"http://localhost:11434","model":"llama3.2:3b","embedding_model":"nomic-embed-text"}),
 "privacy":db.setting("privacy",{"cloud_allowed":False,"telemetry":False,"auto_extract":True,"require_memory_approval":True}),
 "retention":db.setting("retention",{"short_term_days":7,"long_term":"forever"})}
@app.put("/api/settings")
def put_settings(s:SettingsIn):
    for k,v in s.model_dump(exclude_none=True).items(): db.set_setting(k,v)
    return get_settings()
@app.get("/api/conversations")
def convs(): return db.q("SELECT * FROM conversations ORDER BY updated_at DESC")
@app.post("/api/conversations")
def new_conv(c:ConvIn):
    i=uid(); ts=now(); db.run("INSERT INTO conversations VALUES(?,?,?,?)",(i,c.title,ts,ts)); return db.one("SELECT * FROM conversations WHERE id=?",(i,))
@app.delete("/api/conversations/{cid}")
def del_conv(cid:str): db.run("DELETE FROM messages WHERE conversation_id=?",(cid,)); db.run("DELETE FROM conversations WHERE id=?",(cid,)); return {"deleted":cid}
@app.get("/api/conversations/{cid}/messages")
def msgs(cid:str): return db.q("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at",(cid,))
@app.patch("/api/messages/{mid}")
def edit_msg(mid:str,e:MsgEdit):
    if not db.one("SELECT id FROM messages WHERE id=?",(mid,)): raise HTTPException(404,"message not found")
    db.run("UPDATE messages SET content=?,edited_at=? WHERE id=?",(e.content,now(),mid)); return db.one("SELECT * FROM messages WHERE id=?",(mid,))
@app.get("/api/memories")
def memories(category:str|None=None,status:str|None=None,q:str|None=None):
    if q: return mem.search(q,limit=50,min_score=0.05)
    sql="SELECT * FROM memories WHERE 1=1"; p=[]
    if category: sql+=" AND category=?"; p.append(category)
    if status: sql+=" AND status=?"; p.append(status)
    return [public(m) for m in db.q(sql+" ORDER BY created_at DESC",p)]
@app.post("/api/memories")
def add_mem(m:MemIn):
    created,note=mem.add(m.content,m.category,m.source); return {"memory":created,"note":note}
@app.patch("/api/memories/{mid}")
def edit_mem(mid:str,e:MemEdit):
    cur=db.one("SELECT * FROM memories WHERE id=?",(mid,))
    if not cur: raise HTTPException(404,"memory not found")
    content=e.content or cur["content"]; cat=e.category or cur["category"]; st=e.status or cur["status"]
    if cat not in CATEGORIES: raise HTTPException(422,"bad category")
    db.run("UPDATE memories SET content=?,category=?,status=?,embedding=?,updated_at=? WHERE id=?",(content,cat,st,json.dumps(embed(content)),now(),mid))
    return public(db.one("SELECT * FROM memories WHERE id=?",(mid,)))
@app.delete("/api/memories/{mid}")
def del_mem(mid:str): db.run("DELETE FROM memories WHERE id=?",(mid,)); return {"deleted":mid}
@app.get("/api/memories/search")
def search(q:str,limit:int=5): return mem.search(q,limit)
@app.get("/api/memories/graph")
def graph(threshold:float=0.25):
    rows=db.q("SELECT * FROM memories WHERE status='approved'")
    nodes=[{**public(m),"degree":0} for m in rows]; edges=[]
    for i,a in enumerate(rows):
        for b in rows[i+1:]:
            s=cosine(json.loads(a["embedding"]),json.loads(b["embedding"]))
            if s>=threshold:
                edges.append({"source":a["id"],"target":b["id"],"weight":round(s,3)})
                nodes[i]["degree"]+=1
                for n in nodes:
                    if n["id"]==b["id"]: n["degree"]+=1
    return {"nodes":nodes,"edges":edges}
@app.post("/api/memories/extract")
def extract(body:dict):
    cands=mem.extract_candidates(body.get("text","")); out=[]
    privacy=db.setting("privacy",{"require_memory_approval":True})
    for c in cands:
        status="pending" if privacy.get("require_memory_approval",True) else "approved"
        created,note=mem.add(c["content"],c["category"],"extraction",c["confidence"],status)
        out.append({"candidate":created,"note":note})
    return out
@app.get("/api/export")
def export():
    return {"conversations":convs(),"memories":[public(m) for m in db.q("SELECT * FROM memories")],"settings":get_settings(),"exported_at":now()}
@app.delete("/api/data")
def delete_all():
    for t in ["messages","conversations","memories"]: db.run(f"DELETE FROM {t}")
    return {"deleted":"all local data"}
@app.post("/api/chat")
def chat(c:ChatIn):
    cid=c.conversation_id
    if not cid or not db.one("SELECT id FROM conversations WHERE id=?",(cid,)):
        conv=new_conv(ConvIn(title=c.message[:48])); cid=conv["id"]
    ts=now(); db.run("INSERT INTO messages VALUES(?,?,?,?,?,NULL)",(uid(),cid,"user",c.message,ts))
    relevant=mem.search(c.message,limit=5)
    candidates=[]
    privacy=db.setting("privacy",{"auto_extract":True,"require_memory_approval":True})
    if privacy.get("auto_extract",True):
        for cand in mem.extract_candidates(c.message):
            status="pending" if privacy.get("require_memory_approval",True) else "approved"
            created,note=mem.add(cand["content"],cand["category"],"chat-extraction",cand["confidence"],status)
            candidates.append({"memory":created,"note":note})
    history=msgs(cid)[-12:]
    ol=ollama(); health=ol.health()
    def gen():
        yield f"data: {json.dumps({'type':'meta','conversation_id':cid,'memories_used':relevant,'candidates':candidates,'engine':'ollama' if health['available'] and health['model_present'] else 'local-fallback','model':ol.model})}\n\n"
        full=""
        try:
            if health["available"] and health["model_present"]:
                ctx="\n".join(f"- {m['content']}" for m in relevant)
                prompt=[{"role":"system","content":"You are MBRIO, a privacy-first local assistant. Use only these approved memories if relevant:\n"+(ctx or "(none)")}]+[{"role":m["role"],"content":m["content"]} for m in history]
                for chunk in ol.chat_stream(prompt):
                    full+=chunk; yield f"data: {json.dumps({'type':'token','content':chunk})}\n\n"
            else:
                full=local_reply(c.message,relevant)
                for word in full.split(" "):
                    yield f"data: {json.dumps({'type':'token','content':word+' '})}\n\n"
        except Exception as e:
            full=local_reply(c.message,relevant)+f"\n\n(Ollama error: {str(e)[:120]})"
            yield f"data: {json.dumps({'type':'token','content':full})}\n\n"
        db.run("INSERT INTO messages VALUES(?,?,?,?,?,NULL)",(uid(),cid,"assistant",full,now()))
        db.run("UPDATE conversations SET updated_at=? WHERE id=?",(now(),cid))
        yield f"data: {json.dumps({'type':'done','conversation_id':cid})}\n\n"
    return StreamingResponse(gen(),media_type="text/event-stream")
@app.get("/api/memories/inspect")
def inspect(q:str,threshold:float=0.1):
    v=embed(q); rows=[]
    for m in db.q("SELECT * FROM memories WHERE status='approved'"):
        e=json.loads(m["embedding"]); s=cosine(v,e)
        rows.append({**public(m),"score":round(s,4),"embedding":[round(x,3) for x in e[::8]]})
    rows=sorted([r for r in rows if r["score"]>=threshold],key=lambda x:-x["score"])
    return {"query":q,"threshold":threshold,"query_embedding":[round(x,3) for x in v[::8]],"best_score":rows[0]["score"] if rows else 0,"results":rows}
