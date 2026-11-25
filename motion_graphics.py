"""Basic original documentary lower-third graphics (not a professional motion suite)."""
from pathlib import Path

def create_lower_third(heading:str,out_path:str|Path,width:int=1280,height:int=150)->Path:
    from PIL import Image,ImageDraw,ImageFont
    target=Path(out_path);target.parent.mkdir(parents=True,exist_ok=True)
    im=Image.new('RGBA',(width,height),(0,0,0,0));d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,18,width-40,height-18),radius=18,fill=(8,16,28,205))
    d.rounded_rectangle((0,18,12,height-18),radius=6,fill=(82,176,255,255))
    font=None
    for fp in ['C:/Windows/Fonts/segoeuib.ttf','C:/Windows/Fonts/arialbd.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']:
        try:font=ImageFont.truetype(fp,42);break
        except Exception:pass
    font=font or ImageFont.load_default();text=' '.join(str(heading or '').split())[:105]
    while text and d.textbbox((0,0),text,font=font)[2]>width-110:text=text[:-2].rstrip()+'…'
    d.text((42,52),text,font=font,fill=(248,250,252,255));im.save(target);return target

def build_scene_graphics(scenes:list[dict],folder:str|Path,width:int=1280):
    root=Path(folder);root.mkdir(parents=True,exist_ok=True);files=[]
    for i,scene in enumerate(scenes,1):files.append(create_lower_third(scene.get('heading',f'Scene {i}'),root/f'lower_third_{i:02d}.png',width))
    (root/'MOTION_GRAPHICS_REPORT.txt').write_text('Basic lower-third overlays were generated from approved scene headings.\nThis is not a full motion-graphics suite; no maps, labels or data claims are invented.\n',encoding='utf-8')
    return files
