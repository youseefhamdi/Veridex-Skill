"""Render the six-field chart and captioned motion graphic from the saved counts."""
import json
import subprocess
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs'
DATA = json.loads((ROOT/'benchmarks/review_skill/six-field/results.json').read_text())['decision']
FIELDS = ['Engineering', 'AI', 'Security', 'Computer Science', 'Physics', 'Mathematics']
INK, WHITE, MINT, GOLD, ROSE, GREY = '#081a1b','#fff6e4','#83dfc1','#ffd08c','#ff9782','#abc3be'
FPS = 24

@lru_cache(None)
def font(face, size):
    return ImageFont.truetype('/usr/share/fonts/truetype/'+face+'.ttf',size)

def frame(t):
    page = int(t//6)
    elapsed = t%6
    image = Image.new('RGB',(1280,720),INK)
    d = ImageDraw.Draw(image)
    def text(x,y,s,size=28,color=WHITE,face='lato/Lato-Regular',anchor='lm'):
        style = font(face,size)
        bbox = d.textbbox((x,y),s,font=style,anchor=anchor)
        assert bbox[0]>=0 and bbox[2]<=1280, s
        d.text((x,y),s,fill=color,font=style,anchor=anchor)
    def label(x,y,s,color=GOLD):
        text(x,y,s,21,color,'dejavu/DejaVuSansMono')
    def reveal(start, duration=.55):
        return 1-(1-max(0,min(1,(elapsed-start)/duration)))**3
    def title(s):
        text(68,144-int(12*reveal(0)),s,58,WHITE,'dejavu/DejaVuSerif')
    label(68,51,'VERIDEX   /   RESEARCH NOTES')
    label(947,51,'SIX FIELDS    0%d / 04'%(page+1),GREY)
    d.line((68,86,1212,86),'#375453',2)
    total = DATA['all']
    if page==0:
        title('What did the checker read?')
        for j,name in enumerate(FIELDS):
            x=68+(j%3)*388
            y=224+(j//3)*185
            for k in range(2):
                h=int(108*reveal(.25+.16*j+.1*k))
                if not h: continue
                left=x+72*k
                d.rounded_rectangle((left,y+108-h,left+84,y+108),5,INK,MINT if k else GOLD,3)
                if h>85:
                    for line in range(4):
                        d.line((left+15,y+24+line*18,left+64-9*(line==3),y+24+line*18),GREY,2)
            text(x,y+139,name,29)
        footer='12 arXiv papers  /  4 synthetic statements per paper  /  48 decisions'
    elif page==1:
        title('How often was it right?')
        for j,(name,value,n,detail) in enumerate([
            ('Precision',total['tp'],total['tp']+total['fp'],'alerts were correct'),
            ('Accuracy',total['correct'],total['n'],'decisions were correct'),
            ('Recall',total['tp'],total['tp']+total['fn'],'planted errors were caught')]):
            y=252+j*132
            text(68,y,name,36)
            text(1210,y,f'{value/n:.2%}',45,MINT,'lato/Lato-Bold','rm')
            text(337,y-10,f'{value} of {n} {detail}',29)
            d.rounded_rectangle((337,y+28,963,y+41),6,'#334b49')
            w=int(626*value/n*reveal(.25+j*.35,1.15))
            if w:d.rounded_rectangle((337,y+28,337+w,y+41),6,MINT)
        footer='One false alert, one missed error and one undecided case.'
    elif page==2:
        title('Eight decisions per field')
        for j,name in enumerate(FIELDS):
            y=221+64*j
            text(68,y,name,30)
            row=DATA[name]
            for k in range(row['n']):
                x=435+65*k
                r=int(18*reveal(.12*j+.06*k))
                if k<row['correct']:
                    d.ellipse((x-r,y-r,x+r,y+r),MINT)
                elif r:
                    d.polygon([(x-r,y),(x,y-r),(x+r,y),(x,y+r)],GOLD if row['pending'] else ROSE)
            text(982,y,f"{row['correct']} / {row['n']}",29)
            note={'Engineering':'pending','AI':'false alert','Mathematics':'missed'}.get(name,'')
            text(1210,y,note,24,GOLD if row['pending'] else ROSE,anchor='rm')
        footer='Circles mark correct decisions. Diamonds mark mistakes or abstentions.'
    else:
        title('The wording matters')
        for j,(kind,n) in enumerate([('Direct statements and negations','polarity'),('Reworded statements','paraphrase')]):
            y=236+j*148
            text(68,y,kind,33)
            row=DATA[n]
            text(1210,y,f"{row['correct']} of {row['n']} correct",32,GOLD,anchor='rm')
            for k in range(row['n']):
                x=68+48*k
                height=int(36*reveal(.2+j*.4+k*.035))
                if height:d.rounded_rectangle((x,y+69-height,x+38,y+69),4,MINT if k<row['correct'] else ROSE)
        text(68,544,'Two papers per field. No independent expert grading.',32)
        footer='Whole-paper review accuracy remains unknown.'
    d.line((68,610,1212,610),'#375453',2)
    text(68,658,footer,27,GREY)
    d.rectangle((0,714,int(1280*t/24),720),GOLD)
    return image

if __name__=='__main__':
    frame(16).crop((0,0,1280,710)).save(OUT/'six-fields.png',optimize=True)
    cmd=['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720',
         '-r',str(FPS),'-i','-','-c:v','libx264','-threads','4','-crf','18','-pix_fmt','yuv420p',
         '-movflags','+faststart',str(OUT/'six-fields.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
        for i in range(24*FPS):
            ff.stdin.write(frame(i/FPS).tobytes())
    if ff.returncode: raise SystemExit(ff.returncode)
