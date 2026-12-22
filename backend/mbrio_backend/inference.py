import json, os, re, urllib.request, urllib.error
class Ollama:
    def __init__(self,base=None,model=None):
        self.base=(base or os.environ.get("OLLAMA_HOST","http://localhost:11434")).rstrip("/")
        self.model=model or os.environ.get("MBRIO_MODEL","llama3.2:3b")
    def health(self):
        try:
            with urllib.request.urlopen(self.base+"/api/tags",timeout=2) as r:
                data=json.loads(r.read()); models=[m["name"] for m in data.get("models",[])]
                return {"available":True,"models":models,"active_model":self.model,"model_present":self.model in models}
        except Exception as e:
            return {"available":False,"models":[],"active_model":self.model,"model_present":False,"error":str(e)[:160]}
    def chat_stream(self,messages):
        body=json.dumps({"model":self.model,"messages":messages,"stream":True}).encode()
        req=urllib.request.Request(self.base+"/api/chat",data=body,headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=120) as r:
            for line in r:
                if line.strip():
                    d=json.loads(line); chunk=d.get("message",{}).get("content","")
                    if chunk: yield chunk
                    if d.get("done"): break
def local_reply(message,memories):
    """Honest offline fallback: memory-grounded rules, NOT a language model."""
    low=message.lower().strip()
    if re.search(r"\b(hi|hello|hey)\b",low) and len(low)<30: return "Hey, I'm MBRIO. I remember what you teach me — try “remember my city is Chennai”, then ask me about it."
    if "what do you remember" in low or "your memories" in low:
        return "Here's what I have stored locally:\n"+"\n".join(f"• {m['content']}" for m in memories) if memories else "I don't have any approved memories yet. Tell me something with “remember …”."
    if memories and ("?" in message or low.startswith(("what","where","who","when","which","do i","am i"))):
        top=memories[0]
        return f"From your local memory: {top['content']}.\n\n(Local fallback mode — no Ollama model is running, so I'm answering from stored memory, not generating with an AI model.)"
    if "help" in low: return "I can remember facts, recall them semantically, and chat fully locally once Ollama is running. Try: “remember I prefer filter coffee”, “what do I prefer?”, or open the Memory dashboard."
    return "I'm in local fallback mode right now (no Ollama model detected), so I can't generate a full AI reply — and I won't pretend otherwise or send this to the cloud. I can still store and recall memories. Start Ollama (`ollama serve`, then `ollama pull llama3.2:3b`) for full local inference."
