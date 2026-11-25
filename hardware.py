"""Conservative CPU/RAM/GPU/Ollama diagnostics; never forces unsupported acceleration."""
from __future__ import annotations
import os,platform,subprocess

def ram_status_gb():
    try:
        import psutil;m=psutil.virtual_memory();return m.total/1024**3,m.available/1024**3
    except Exception:return None,None

def hardware_report(ollama_url='http://127.0.0.1:11434'):
    total,free=ram_status_gb();gpu={'available':False,'name':'No NVIDIA telemetry available'}
    try:
        p=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,driver_version','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=8)
        if p.returncode==0 and p.stdout.strip():
            x=[z.strip() for z in p.stdout.strip().splitlines()[0].split(',')];gpu={'available':True,'name':x[0],'memory_mb':x[1] if len(x)>1 else 'unknown','driver':x[2] if len(x)>2 else 'unknown'}
    except Exception:pass
    ollama={'available':False,'models':[]}
    try:
        import requests;r=requests.get(ollama_url+'/api/ps',timeout=2);r.raise_for_status();ollama['available']=True
        for m in r.json().get('models',[]):
            v=int(m.get('size_vram') or 0);ollama['models'].append({'name':m.get('name',''),'size_vram':v,'processor':'GPU+CPU' if v else 'CPU/unknown'})
    except Exception:pass
    return {'cpu':{'name':platform.processor() or platform.machine(),'logical_threads':os.cpu_count() or 1},'ram_total_gb':total,'ram_available_gb':free,'nvidia':gpu,'ollama':ollama}
