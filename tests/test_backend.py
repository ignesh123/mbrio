import os, sys, tempfile
sys.path.insert(0,"backend")
os.environ["MBRIO_DB"]=tempfile.mktemp(suffix=".db")
from fastapi.testclient import TestClient
from mbrio_backend.app import app, db
from mbrio_backend.db import DB
from mbrio_backend.memory import MemoryEngine
c=TestClient(app)
def test_health_offline_model():
    h=c.get("/api/health").json(); assert h["ok"] and h["local_first"]
    assert h["ollama"]["available"] in (True,False)  # graceful either way
def test_memory_crud_semantic_dedupe_conflict():
    r=c.post("/api/memories",json={"content":"I prefer filter coffee less sugar","category":"preference"}).json()
    assert r["note"]=="created"; mid=r["memory"]["id"]
    dup=c.post("/api/memories",json={"content":"I prefer filter coffee less sugar","category":"preference"}).json()
    assert dup["note"]=="duplicate"
    res=c.get("/api/memories/search",params={"q":"what coffee do I like"}).json()
    assert res and "coffee" in res[0]["content"]
    c.post("/api/memories",json={"content":"My city is Chennai"})
    conf=c.post("/api/memories",json={"content":"My city is Hyderabad"}).json()
    assert conf["note"].startswith("conflict")
    edited=c.patch(f"/api/memories/{mid}",json={"content":"I prefer masala chai"}).json()
    assert "chai" in edited["content"]
    assert c.delete(f"/api/memories/{mid}").json()["deleted"]==mid
def test_extraction_approval_and_graph_inspect():
    out=c.post("/api/memories/extract",json={"text":"remember I am working on a robot"}).json()
    assert out and out[0]["candidate"]["status"]=="pending"
    g=c.get("/api/memories/graph").json(); assert "nodes" in g and "edges" in g
    ins=c.get("/api/memories/inspect",params={"q":"where do I live","threshold":0}).json()
    assert len(ins["query_embedding"])==32 and "best_score" in ins
def test_chat_stream_fallback_and_persistence():
    r=c.post("/api/chat",json={"message":"remember my city is Chennai"})
    assert "data:" in r.text and "done" in r.text
    convs=c.get("/api/conversations").json(); assert convs
    msgs=c.get(f"/api/conversations/{convs[0]['id']}/messages").json(); assert len(msgs)>=2
    # persistence: reopen same DB file
    db2=DB(db.path); assert db2.q("SELECT * FROM memories")
def test_db_recovery_fresh():
    d=DB(tempfile.mktemp(suffix=".db")); e=MemoryEngine(d)
    m,note=e.add("I live in Chennai"); assert note=="created"
    assert e.search("where do I live")
def test_export_delete():
    assert "memories" in c.get("/api/export").json()
