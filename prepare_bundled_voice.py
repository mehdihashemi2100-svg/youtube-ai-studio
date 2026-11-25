"""Download and validate the default Piper voice pack for a Windows release build."""
from __future__ import annotations
import hashlib,json,re,sys
from pathlib import Path
import requests
VOICE='en_US-ljspeech-medium';ROOT=Path(__file__).resolve().parent;OUT=ROOT/'voices'
# Pin an exact upstream snapshot so the weights and preserved Model Card cannot silently drift.
VOICE_REVISION='bae641dcb5a608cff81ccaf7ff018baaca1a33e1'
BASE=f'https://huggingface.co/rhasspy/piper-voices/resolve/{VOICE_REVISION}/en/en_US/ljspeech/medium'
UA='YouTubeAIStudio-WindowsRelease/1.1.0'

def fetch(url: str,dest:Path,minimum:int)->str:
    tmp=dest.with_suffix(dest.suffix+'.download');tmp.unlink(missing_ok=True);digest=hashlib.sha256();size=0
    try:
        with requests.get(url,headers={'User-Agent':UA},stream=True,timeout=(20,180)) as r:
            r.raise_for_status()
            with tmp.open('wb') as f:
                for part in r.iter_content(1024*1024):
                    if not part:continue
                    size+=len(part)
                    if size>180*1024*1024:raise RuntimeError('Unexpectedly large Piper asset; refusing it.')
                    digest.update(part);f.write(part)
        if size<minimum:raise RuntimeError(f'{dest.name} is too small/incomplete ({size} bytes).')
        tmp.replace(dest);return digest.hexdigest()
    finally:tmp.unlink(missing_ok=True)

def main()->int:
    OUT.mkdir(parents=True,exist_ok=True);card_path=OUT/f'{VOICE}.MODEL_CARD'
    try:
        with requests.get(f'{BASE}/MODEL_CARD',headers={'User-Agent':UA},timeout=40) as r:r.raise_for_status();card=r.content
        text=card.decode('utf-8','replace');lic=re.search(r'(?im)^\s*\*?\s*License\s*:\s*(.+)$',text)
        license_text=lic.group(1).strip().lower() if lic else ''
        training=re.search(r'(?is)##\s*Training(.*?)(?:\n##|\Z)',text)
        if 'public domain' not in license_text and 'cc0' not in license_text:raise RuntimeError(f'MODEL_CARD does not clearly state Public Domain/CC0 dataset: {license_text or "missing"}')
        if training and re.search(r'lessac|ryan',training.group(1),re.I):raise RuntimeError('MODEL_CARD refers to Lessac/Ryan training lineage; refusing this voice for the monetized-channel profile.')
        card_path.write_bytes(card)
        model_hash=fetch(f'{BASE}/{VOICE}.onnx',OUT/f'{VOICE}.onnx',10_000_000)
        config_hash=fetch(f'{BASE}/{VOICE}.onnx.json',OUT/f'{VOICE}.onnx.json',1_000)
        manifest={
            'voice':VOICE,
            'repository':'https://huggingface.co/rhasspy/piper-voices',
            'revision':VOICE_REVISION,
            'model_card':card_path.name,
            'model_card_sha256':hashlib.sha256(card).hexdigest(),
            'model_url':f'{BASE}/{VOICE}.onnx',
            'config_url':f'{BASE}/{VOICE}.onnx.json',
            'model_sha256':model_hash,
            'config_sha256':config_hash,
            'dataset_license':license_text,
            'piper_engine_version':'1.8.0',
            'note':'Keep this exact MODEL_CARD with the model. The dataset license and the trained voice/model licensing analysis are distinct; check the current upstream Piper commercial-use guide. This is not legal advice.'
        }
        manifest_tmp=OUT/'VOICE_BUNDLE_MANIFEST.json.tmp'
        manifest_tmp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        manifest_tmp.replace(OUT/'VOICE_BUNDLE_MANIFEST.json')
        print('Validated voice pack:',VOICE);return 0
    except Exception as exc:print(f'VOICE PACK ERROR: {type(exc).__name__}: {exc}',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
