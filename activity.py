import os,json,urllib.request,math
from datetime import date,timedelta
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageOps

STYLE='cat'
W,H=1080,382

def font(n):
    return ImageFont.truetype("DejaVuSansMono.ttf",n)
    
    
def board(total,end,counts):
    im=Image.new('L',(W,H),4)
    d=ImageDraw.Draw(im)
    
    for x,label,val in [(35,'CONTRIBUTIONS',total),(410,'ACTIVE DAYS',sum(v>0 for v in counts.values())),(766,'PAST 12 MONTHS',end.isoformat())]:
        d.text((x,328),str(val),font=font(25 if x!=766 else 18),fill=235,anchor='lm')
        d.text((x,356),label,font=font(15),fill=154,anchor='lm')
        
    for x in (365,718):d.line((x,315,x,362),46)
    first=min(counts)
    left=first-timedelta(days=(first.weekday()+1)%7)
    cols=(end-left).days//7+1
    step=19 if cols<=53 else 18
    start=(W-cols*step)//2+2
    
    for day,n in counts.items():
        col,row=divmod((day-left).days,7)
        x,y=start+step*col,123+row*19
        c=35 if not n else 135+round(115*math.sqrt(n/max(counts.values())))
        d.rounded_rectangle((x,y,x+14,y+14),3,fill=c)
        
        if day.day<=7 and row==0 and col<cols-1:
            d.text((x,262),day.strftime('%b'),font=font(14),fill=146)
    return im


def cat(t):
    # 3 px per sprite pixel
    pic=Image.new('L',(56,28),0)
    d=ImageDraw.Draw(pic)
    
sleep=.43<t<.65
    sit=.39<t<.69
    walk=round(80*t)%4
    rise=0 if sit else walk%2
    
    if sit:
        d.ellipse((13,11,34,24),255)
        d.rectangle((15,18,35,24),255)
        d.line([(19,22),(11,23),(6,21),(5,18+round(2*math.sin(12*t*math.pi)))],255,4)
        hx,hy=22,10 if sleep else 5
    else:
        d.rounded_rectangle((13,12-rise,36,21-rise),4,255)
        
        for pos,offset in [(17,0),(21,2),(30,2),(34,0)]:
            dx=[-3,0,3,0][(walk+offset)%4]
            dy=2 if (walk+offset)%4==3 else 0
            d.line((pos,18,pos+dx,24-dy),255,3)
            d.line((pos+dx,24-dy,pos+dx+2,24-dy),255,2)
        a=round(2*math.sin(12*math.pi*t))
        d.line([(16,16),(10,14),(7,8),(4+a,6),(2+a,8)],255,3)
        hx,hy=26,5-rise
    x,y=hx,hy
    d.rounded_rectangle((x,y+3,x+15,y+14),4,255)
    
    for k in (0,10):
        d.polygon([(x+k,y+6),(x+k,y),(x+k+3,y+2),(x+k+5,y+5)] if not k else [(x+10,y+5),(x+15,y),(x+15,y+6)],255)
    mask=pic.filter(ImageFilter.MaxFilter(3))
    out=Image.new('L',pic.size,206)
    out.paste(6,mask=pic)
    d=ImageDraw.Draw(out)
    
    for k in (4,11):
        if sleep:d.line((x+k-1,y+9,x+k+1,y+9),245)
        else:d.rectangle((x+k,y+7,x+k+1,y+9),255)
    d.point((x+8,y+11),226)
    
    if sleep:
        for i in range(2):
            u,v=40+i*7,8-i*5+round(math.sin(t*math.pi*24))
            for layer in (out,mask):ImageDraw.Draw(layer).line([(u,v),(u+3,v),(u,v+3),(u+3,v+3)],255)
    return [q.resize((168,84),Image.Resampling.NEAREST) for q in (out,mask)]
    
    
def animate(board):
    if STYLE=='chains':
        tile=Image.open('link.png').convert('RGBA')
        strip=Image.new('RGBA',(1596,34))
        for x in range(0,1596,84):strip.paste(tile,(x,0))
        
        def band(slope,cy):
            a=math.atan(slope);c,s=math.cos(a),math.sin(a)
            return c,s,cy
        bands=[band(.025,72),band(-.009,295),band(-.77,28-465*.77),band(-.77,272+464*.77)]
    frames=[]
    N=120 if STYLE=='cat' else 48
    for i in range(N):
        t=i/N
        f=board.copy()
        if STYLE=='cat':
            p,m=cat(t)
            x=round(-156+816*min(1,t/.39)+450*max(0,(t-.69)/.31))
            jump=sum(38*math.sin(math.pi*(t-a)/.10) for a in [.13,.29,.74] if a<t<a+.1)
            f.paste(p,(x,44-round(jump)),m)
        else:
            for j,(c,s,cy) in enumerate(bands):
                coeff=(c,s,790-c*540-s*cy+(1 if j%2 else -1)*84*t,-s,c,17+s*540-c*cy)
                part=strip.transform(f.size,Image.Transform.AFFINE,coeff,Image.Resampling.BILINEAR)
                f.paste(part.getchannel('R'),(0,0),part.getchannel('A'))
        frames.append(f)
    frames[0].save('activity.gif',save_all=True,append_images=frames[1:],loop=0,duration=80 if STYLE=='cat' else 50,optimize=True)
if __name__=='__main__':
    query='query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}'
    body=json.dumps({'query':query,'variables':{'login':os.environ['GITHUB_REPOSITORY_OWNER']}}).encode()
    req=urllib.request.Request('https://api.github.com/graphql',body,{'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as resp:
        data=json.load(resp)
    if data.get('errors'):
        raise RuntimeError(data['errors'])
    calendar=data['data']['user']['contributionsCollection']['contributionCalendar']
    days=[day for week in calendar['weeks'] for day in week['contributionDays']]
    counts={date.fromisoformat(day['date']):day['contributionCount'] for day in days}
    animate(board(calendar['totalContributions'],max(counts),counts))
