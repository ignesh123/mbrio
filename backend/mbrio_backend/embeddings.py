"""Deterministic local embeddings: hashed TF-IDF style vectors, stdlib only.
No model download, no network. Optional Ollama embeddings can replace this."""
import hashlib, math, re
DIM=256
STOP=set("the a an and or to of in is are i you my me it this that for on with as at be do does what when where who how".split())
def tokens(t): return [w for w in re.findall(r"[a-z0-9']+",t.lower()) if w not in STOP and len(w)>1]
def embed(text):
    v=[0.0]*DIM; toks=tokens(text)
    grams=toks+[a+" "+b for a,b in zip(toks,toks[1:])]
    for g in grams:
        h=int(hashlib.sha256(g.encode()).hexdigest()[:8],16); v[h%DIM]+=1.0 if (h>>8)%2==0 else 0.6
    n=math.sqrt(sum(x*x for x in v)) or 1.0
    return [x/n for x in v]
def cosine(a,b): return sum(x*y for x,y in zip(a,b))
