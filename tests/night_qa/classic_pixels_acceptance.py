"""Independent W2 pixel/coverage check: signed measured rates, pure silent gap, discrete bag."""
import io
import os
from decimal import Decimal
from PIL import Image
from kk.telemetry_classic import window
from kk_classic.render import LAYOUT, render

def count(img, box, ink):
    return sum(ink(*rgb) for rgb in img.crop(box).get_flattened_data())

def run():
    os.environ["KK_CLASSIC_ART"]=""
    start=1_800_000_000
    sid="1"*32
    # Interval +1/s at the start; after a silent 840s gap, -1.5/s; known balance
    # at close is very far away and must not extend rate coverage. Bag has a
    # measured zero, a sample over 100%, and a known pollen with unknown capacity.
    samples=[(0,"100","0","100"),(60,"160","25","100"),(900,"100","182","100"),
             (960,"10","14",None),(1200,"100","100","100")]
    rows=[dict(sid=sid,at=start+t,honey=h,pollen=p,capacity=c) for t,h,p,c in samples]
    view=window(rows,dict(sid=sid,started=start,base="100"),start,start+1200)
    assert view["rates"]==[(0,60,Decimal(1)),(900,960,Decimal("-1.5"))]
    assert view["coverage"]==Decimal("0.1")
    assert view["phases"]["unknown"]==1200 and all(not n for k,n in view["phases"].items() if k!="unknown")
    assert view["balance"]==100 and view["net"]==0 and view["rate"]==0
    assert (0,0) in view["bag"] and (900,182) in view["bag"] and (960,None) in view["bag"]
    im=Image.open(io.BytesIO(render(view))).convert("RGB")
    blue=lambda r,g,b: b>100 and b>r+55 and g>r+30
    gold=lambda r,g,b: r>170 and g>100 and b<100
    def crop(kind, x, y, w, h):
        tile=next(z for z in LAYOUT["widgets"] if z["type"]==kind)
        return im.crop((x+tile["x"],y+tile["y"],x+w+tile["x"],y+h+tile["y"]))
    h=crop("line_area",109,44,1229,273)
    # Vertical location is important: positive and negative strokes must be distinguishable.
    assert count(h,(13,0,50,100),blue)>50
    assert count(h,(935,165,970,273),blue)>50
    assert count(h,(100,0,890,273),blue)==0
    assert count(h,(1010,0,1210,273),blue)==0
    bag=crop("gradient",109,44,1229,137)
    assert count(bag,(0,131,8,137),gold)>0        # zero shown at baseline
    assert count(bag,(915,0,930,8),gold)>0       # >100% retained in scaled top range
    assert count(bag,(970,0,995,137),gold)==0    # missing capacity is not filled
    print("PASS W2 signed measured series, 10% coverage, missing-time/closing gaps and discrete bag")
if __name__=="__main__":
    run()
