import os, shutil, socket, time
def status(db_path,ollama):
    ram_total=ram_used=None
    try:
        info={}
        for line in open("/proc/meminfo"):
            k,v=line.split(":"); info[k]=int(v.split()[0])*1024
        ram_total=info.get("MemTotal"); ram_used=ram_total-info.get("MemAvailable",0) if ram_total else None
    except Exception: pass
    cpu=None
    try: cpu=round(os.getloadavg()[0]/max(os.cpu_count() or 1,1)*100,1)
    except Exception: pass
    disk=shutil.disk_usage(str(db_path.parent)) if db_path.parent.exists() else None
    net=False
    try:
        s=socket.create_connection(("1.1.1.1",53),timeout=1); s.close(); net=True
    except Exception: net=False
    return {"cpu_load_percent":cpu,"ram_total_bytes":ram_total,"ram_used_bytes":ram_used,
      "storage_total_bytes":disk.total if disk else None,"storage_free_bytes":disk.free if disk else None,
      "db_path":str(db_path),"db_size_bytes":db_path.stat().st_size if db_path.exists() else 0,
      "network_online":net,"ollama":ollama.health(),"runtime":"FastAPI + SQLite (local)","telemetry":False}
