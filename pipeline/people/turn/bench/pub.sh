# pub.sh <머리> <뼈대 폴더> <glb 폴더> <게임 그림 폴더> : 결과 폴더를 새로 채운다
cd /home/user/viking-age-pack; S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; PY=$S/bench/v/bin/python; export LENS=1600 CAM=$L/cam3.npz; R=pipeline/results/lady
cp $L/$3/lady-* $R/; cp $L/$1/hair.png $L/$1/hair.npz $L/$1/skin.png $R/work/
$PY $L/turncl.py st turn-st.jpg 0,30,60,120,180,235 >/dev/null; for v in full top; do $PY $L/dressed.py st z-$v.jpg $v > /dev/null; done
(python3 pipeline/people/posed.py pipeline/characters/lady.json $L/$2 $L/p-t.png 0,45,90,180,270,315 0.86 1.8 380 & python3 pipeline/people/posed.py pipeline/characters/lady.json $L/$2 $L/p-w.png 0,45,90,180,270,315 1.0 1.5 380 --clip=walk:8 & wait) > /dev/null 2>&1
python3 - $4 <<'PY'
import sys; from PIL import Image
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; R="/home/user/viking-age-pack/pipeline/results/lady/"
def fit(i,w): i=i.convert("RGB"); return i.resize((w,round(i.height*w/i.width)),Image.LANCZOS) if i.width>w else i
fit(Image.open(L+"turn-st.jpg"),2400).save(R+"compare-head.jpg",quality=90); fit(Image.open(L+"z-full.jpg"),2000).save(R+"compare-clothed.jpg",quality=90); fit(Image.open(L+"z-top.jpg"),2000).save(R+"compare-top.jpg",quality=90)
a=[Image.open(L+n).convert("RGB") for n in ("p-t.png","p-w.png")]; o=Image.new("RGB",(a[0].width+a[1].width+6,max(i.height for i in a)),"white"); o.paste(a[0],(0,0)); o.paste(a[1],(a[0].width+6,0)); fit(o,2000).save(R+"poses.jpg",quality=90)
G=L+sys.argv[1]+"/"; o=Image.new("RGB",(4*560,2*560))
for i,s in enumerate(("late","noon","cloud","back")):
    for j,h in enumerate(("near","talk")): im=Image.open(G+"%s-%s.png"%(s,h)).convert("RGB"); W,H=im.size; r=H*(.42 if h=="near" else .36); b=im.crop((int(W/2-r),int(H*.5-r),int(W/2+r),int(H*.5+r))); o.paste(b.resize((560,560),Image.LANCZOS),(i*560,j*560))
o.save(R+"game.jpg",quality=90)
PY
ls -la $R | awk '{print $5,$9}' | tr '\n' ' '
