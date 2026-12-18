import functools, http.server, threading, base64, json, io, os, sys
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
from shapes import FRONT, BACK
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",8796),functools.partial(Q,directory='/home/claude/render3d/aaron/web'))
threading.Thread(target=srv.serve_forever,daemon=True).start()
OUT=sys.argv[1] if len(sys.argv)>1 else '/home/claude/render3d/aaron/assets3'; os.makedirs(OUT,exist_ok=True)
BOX=[0,0.92,1.95]; S=1500/1.95
X0,X1,Z0,Z1=-0.56,0.56,-0.02,1.86
l=int(450+X0*S); r=int(450+X1*S); t=int(750-(Z1-0.92)*S); b=int(750-(Z0-0.92)*S)
TH=600
def cr(pts, n=12):  # closed Catmull-Rom through the points
    P=np.array(pts+[pts[0]]) if False else np.array(pts); m=len(P); out=[]
    for i in range(m):
        p0,p1,p2,p3=P[(i-1)%m],P[i],P[(i+1)%m],P[(i+2)%m]
        for s in np.linspace(0,1,n,endpoint=False):
            s2,s3=s*s,s*s*s
            out.append(0.5*((2*p1)+(-p0+p2)*s+(2*p0-5*p1+4*p2-p3)*s2+(-p0+3*p1-3*p2+p3)*s3))
    return out
def shape_mask(shapes, sil):
    im=Image.new('L',(900,1500)); d=ImageDraw.Draw(im)
    for poly in shapes:
        for sg in (1,-1):
            pts=[(450+sg*x*S, 750-(z-0.92)*S) for x,z in cr(poly)]
            d.polygon(pts,fill=255)
    im=im.filter(ImageFilter.GaussianBlur(1.6))
    a=np.asarray(im,dtype=float)*np.asarray(sil,dtype=float)/255
    return Image.fromarray(a.astype(np.uint8))
def img(d): return Image.open(io.BytesIO(base64.b64decode(d.split(',')[1])))
with sync_playwright() as p:
    br=p.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
    pg=br.new_page(viewport={'width':900,'height':1500}); pg.goto('http://127.0.0.1:8796/render.html'); pg.wait_for_function('window.ready===true')
    full={v: img(pg.evaluate('([v])=>window.renderView(v,[],[],-1,%s)'%json.dumps(BOX),[v])).convert('RGBA') for v in ('front','back')}
    br.close()
cw=r-l; tw=round(cw*TH/(b-t))
base=Image.new('RGBA',(tw*2,TH))
for i,v in enumerate(('front','back')): base.paste(full[v].crop((l,t,r,b)).resize((tw,TH),Image.LANCZOS),(i*tw,0))
GAMMA=float(os.environ.get('GAMMA','1.0'))
if GAMMA!=1.0:
    arr=np.asarray(base).astype(float)/255; arr[...,:3]=arr[...,:3]**GAMMA; base=Image.fromarray((arr*255).round().astype(np.uint8))
base.save(f'{OUT}/base.webp',quality=88,method=6)
groups=['chest','back','shoulders','biceps','triceps','forearms','abs','quads','hamstrings','glutes-hips','calves']
for g in groups:
    m=Image.new('L',(tw*2,TH))
    for i,(v,D) in enumerate((('front',FRONT),('back',BACK))):
        if g in D:
            mm=shape_mask(D[g], full[v].getchannel('A')).crop((l,t,r,b)).resize((tw,TH),Image.LANCZOS); m.paste(mm,(i*tw,0))
    Image.merge('RGBA',(Image.new('L',m.size,255),)*3+(m,)).save(f'{OUT}/m-{g}.webp',lossless=True,method=6)
print(tw*2,TH)
