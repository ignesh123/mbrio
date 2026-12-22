import json, re
from .db import now, uid
from .embeddings import embed, cosine, tokens
CATEGORIES=["short-term","long-term","preference","project"]
def public(m):
    if not m: return None
    m=dict(m); m.pop("embedding",None); return m
class MemoryEngine:
    def __init__(self,db): self.db=db
    def add(self,content,category="long-term",source="user",confidence=1.0,status="approved",expires_at=None):
        content=content.strip()
        dup=self.find_duplicate(content)
        if dup: return public(dup), "duplicate"
        conflict=self.find_conflict(content)
        mid=uid(); ts=now()
        self.db.run("INSERT INTO memories VALUES(?,?,?,?,?,?,?,?,?,?)",(mid,content,category if category in CATEGORIES else "long-term",source,confidence,status,json.dumps(embed(content)),ts,ts,expires_at))
        return public(self.db.one("SELECT * FROM memories WHERE id=?",(mid,))), ("conflict:"+conflict["id"] if conflict else "created")
    def find_duplicate(self,content):
        v=embed(content)
        for m in self.db.q("SELECT * FROM memories WHERE status='approved'"):
            if m["content"].lower()==content.lower() or cosine(v,json.loads(m["embedding"]))>0.92: return m
        return None
    def find_conflict(self,content):
        # same subject pattern "my X is Y" / "I live in Y" with different value
        def subj(t):
            m=re.match(r"(?:my|the) (.+?) is (.+)",t.lower().strip(" .")); 
            if m: return m.group(1),m.group(2)
            m=re.match(r"i live in (.+)",t.lower().strip(" ."));
            if m: return "city",m.group(1)
            m=re.match(r"i (?:like|prefer|love) (.+)",t.lower().strip(" ."));
            if m: return "preference:"+m.group(1).split()[-1],m.group(1)
            return None
        s=subj(content)
        if not s: return None
        for m in self.db.q("SELECT * FROM memories WHERE status='approved'"):
            o=subj(m["content"])
            if o and o[0]==s[0] and o[1]!=s[1]: return m
        return None
    def search(self,query,limit=5,min_score=0.12):
        v=embed(query); out=[]
        for m in self.db.q("SELECT * FROM memories WHERE status='approved'"):
            score=cosine(v,json.loads(m["embedding"]))
            # lexical boost for exact token overlap
            overlap=len(set(tokens(query))&set(tokens(m["content"]))); score+=0.08*overlap
            if score>=min_score: out.append({**public(m),"score":round(score,3)})
        return sorted(out,key=lambda x:-x["score"])[:limit]
    def extract_candidates(self,text):
        cands=[]
        patterns=[(r"\bremember (?:that )?(.+)", "long-term"),(r"\bmy (.+?) is (.+)",None),(r"\bi live in ([A-Za-z ]+)", "long-term"),(r"\bi (?:like|prefer|love) (.+)", "preference"),(r"\bi(?:'m| am) working on (.+)", "project"),(r"\bcall me (.+)", "preference")]
        low=text.strip()
        for pat,cat in patterns:
            m=re.search(pat,low,re.I)
            if m:
                if pat.startswith(r"\bmy"): content=f"My {m.group(1)} is {m.group(2).strip(' .')}" ; cat="long-term"
                elif "live in" in pat: content=f"I live in {m.group(1).strip(' .')}"
                elif "working" in pat: content=f"I am working on {m.group(1).strip(' .')}"
                elif "call me" in pat: content=f"Call me {m.group(1).strip(' .')}"
                else: content=m.group(1).strip(' .'); content=content[0].upper()+content[1:] if content else content
                if content and len(content)>3:
                    if re.search(r"\b(prefer|like|love|favourite|favorite)\b",content,re.I): cat="preference"
                    cands.append({"content":content,"category":cat or "long-term","confidence":0.85})
                break
        return cands
