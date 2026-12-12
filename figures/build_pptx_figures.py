"""Edit the four method exhibits in PowerPoint or regenerate them here.
Coordinates are physical PDF points on a 6.5 inch artboard.
"""
import os
import json
import re
import subprocess
import tempfile
from pathlib import Path
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.xmlchemy import OxmlElement

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "pdf" if (ROOT / "pdf").exists() else ROOT
INK, BLUE, TEAL, RUST = "192D40", "203F5A", "00736F", "AF431E"
PALE, MINT, SAND, WHITE = "E8F0F6", "DFF2EE", "FAE9DF", "FFFFFF"
GREY, LIGHT = "506578", "B2C2CC"
rgb = RGBColor.from_string


class Exhibit:
    def __init__(self, name, h):
        self.name = name
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Pt(468), Pt(h)
        self.p.core_properties.author = "Zixi Wang and Weimin Wu"
        self.p.core_properties.title = name.replace("_", " ")
        self.p.core_properties.comments = ""
        self.sh = self.p.slides.add_slide(self.p.slide_layouts[6]).shapes

    def text(self, x, y, w, h, label, pt=9, color=INK, bold=False, left=False, italic=False):
        shape = self.sh.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
        shape.name = label
        f = shape.text_frame
        f.word_wrap = False
        f.auto_size = MSO_AUTO_SIZE.NONE
        f.vertical_anchor = MSO_ANCHOR.MIDDLE
        f.margin_left = f.margin_top = f.margin_right = f.margin_bottom = 0
        for i, line in enumerate(label.splitlines()):
            p = f.add_paragraph() if i else f.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if left else PP_ALIGN.CENTER
            p.space_before = p.space_after = Pt(0)
            for word in re.split(r"(\b[uvxpqK]\b)", line):
                if not word:
                    continue
                r = p.add_run()
                r.text = word
                r.font.name = "Arial"
                r.font.size = Pt(pt)
                r.font.color.rgb = rgb(color)
                r.font.bold = bold
                r.font.italic = italic or word in {"u","v","x","p","q","K"}
        return shape

    def box(self, x,y,w,h, fill, edge=None, circle=False, lw=.8):
        shape = self.sh.add_shape(MSO_SHAPE.OVAL if circle else MSO_SHAPE.RECTANGLE,
                                  Pt(x),Pt(y),Pt(w),Pt(h))
        shape.shadow.inherit = False
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(fill)
        if edge:
            shape.line.color.rgb = rgb(edge)
            shape.line.width = Pt(lw)
        else:
            shape.line.fill.background()
        return shape

    def line(self,x1,y1,x2,y2,c=GREY,lw=.9,arrow=False,dash=False):
        edge=self.sh.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x1),Pt(y1),Pt(x2),Pt(y2))
        edge.shadow.inherit=False
        edge.line.width=Pt(lw)
        edge.line.color.rgb=rgb(c)
        if dash:
            edge.line.dash_style=4
        if arrow:
            tail=OxmlElement("a:tailEnd")
            tail.set("type","triangle")
            edge.line._get_or_add_ln().append(tail)
        return edge

    def node(self,x,y,t,dim=18,hot=False):
        profile=t in ("p","q")
        fill,stroke=(MINT,TEAL) if profile else (PALE,BLUE)
        if hot:
            fill,stroke=SAND,RUST
        self.box(x-dim/2,y-dim/2,dim,dim,fill,stroke,profile,1)
        self.text(x-dim/2,y-dim/2,dim,dim,t,10,stroke,True,italic=True)

    def header(self,x,w,label):
        self.text(x,0,w,17,label,10,BLUE,True,left=True)
        self.line(x,19,x+w,19,LIGHT,.75)

    def save(self):
        target=ROOT/(self.name+".pptx")
        # Impress otherwise applies its own shared theme shadow to connectors.
        for shape in self.sh:
            for ref in shape._element.xpath(".//a:effectRef"):
                ref.set("idx","0")
        self.p.save(target)
        return target


def choice():
    f=Exhibit("fig1_scenario",171)
    f.header(2,172,"(a)   Two inspection bays")
    f.header(188,278,"(b)   Assignments in the only slot")
    f.sh.add_picture(str(ROOT/"fig1a_scene.png"),Pt(2),Pt(20),width=Pt(172))
    f.text(22,21,36,14,"u",11,BLUE,True,italic=True)
    f.text(123,28,34,13,"v",11,TEAL,True,italic=True)
    f.text(6,123,45,16,"p₁",10,BLUE,True)
    f.text(118,141,44,14,"q₁",10,TEAL,True)
    f.text(57,147,44,15,"p₂",10,RUST,True)
    for x,lab in [(188,"Task"),(268,"Team first"),(372,"Joint choice")]:
        f.text(x,23,75 if x==188 else 91,17,lab,9,INK,True)
    for i,(row,first,joint) in enumerate([("u","p₁   (0)","p₁   (0)"),("v","p₂   (K)","q₁   (1)"),("Total cost","K","1")]):
        y=41+24*i
        f.text(188,y,75,22,row,9,INK,i==2,italic=i!=2)
        for j,(item,fill,accent) in enumerate([(first,SAND,RUST),(joint,MINT,TEAL)]):
            x=268+j*104
            f.box(x,y,91,22,PALE if i==0 else fill if i==1 else WHITE)
            f.text(x,y,91,22,item,12 if i==2 else 10,accent if i else INK,i>0)
    f.line(188,113,466,113,LIGHT,.6)
    f.text(188,125,88,18,"Eligibility",9,BLUE,True,left=True)
    f.line(282,134,450,134)
    for j,t in enumerate("upvq"):
        f.node(282+j*56,134,t)
    f.text(188,150,278,15,"Squares denote tasks. Circles denote profiles.",8.5,GREY)
    return f.save()


def forest():
    f=Exhibit("fig2_forest",171)
    f.header(2,132,"(a)   Set aside v")
    f.header(147,134,"(b)   Pass the witness")
    f.header(294,172,"(c)   Assign the calls")
    loc={"u":(19,59),"p":(65,59),"q":(119,109),"v":(119,59),"x":(65,109)}
    for a,b in ["up","pv","px","xq","vq"]:
        f.line(*loc[a],*loc[b],RUST if "v" in (a,b) else BLUE,1.15,dash="v" in (a,b))
    for a,xy in loc.items():
        f.node(*xy,a,19,a=="v")
    f.text(1,136,134,27,"v keeps slot 0.\nIts team is still open.",9)
    for a,b in [((210,42),(170,79)),((210,42),(230,79)),((230,79),(230,117))]:
        f.line(*a,*b,BLUE)
    for x,y,t in [(210,42,"p"),(170,79,"u"),(230,79,"x"),(230,117,"q")]:
        f.node(x,y,t)
    f.line(248,117,248,80,TEAL,1.5,True)
    f.line(248,75,224,39,TEAL,1.5,True)
    f.text(252,83,28,18,"{v}",9,TEAL,True,italic=True)
    f.text(146,136,135,27,"q supplies v.\nx requests p in shift B.",9)
    for x,w,t in [(335,41,"A"),(377,87,"B")]:
        f.box(x,31,w,17,SAND if t=="A" else PALE)
        f.text(x,31,w,17,t,9,INK,True)
    for i,label in enumerate(["Slot","p₁","q₁"]):
        y=50+i*23
        f.text(294,y,35,21,label,9,BLUE,True)
        for j,item in enumerate([["0","1","2"],["u","x","–"],["v","–","–"]][i]):
            x=334+44*j
            f.box(x,y,42,21,WHITE if i==0 else MINT if item!="–" else PALE)
            f.text(x,y,42,21,item,10,TEAL if i else GREY,i>0)
    f.line(378,121,461,121,BLUE)
    f.line(378,117,378,121,BLUE)
    f.line(461,117,461,121,BLUE)
    f.text(294,136,172,27,"Either B slot works for x.\nRobot p₁ serves u and x.",9)
    return f.save()


def pricing():
    f=Exhibit("fig3_architecture",236)
    f.header(2,464,"(a)   Before cuts, four mutually conflicting tasks with slot fees 0, 0, 1 and 3")
    for k,(label,bnd,caption) in enumerate([("Two pairs",0,"Each pair uses both free slots"),("Triple and singleton",1,"The triple needs a paid slot"),("One block",4,"Four distinct slots are needed")]):
        x=3+157*k
        f.text(x,22,146,17,label,9,BLUE,True)
        for j in range(4):
            y=42+11*j
            f.text(x,y,24,11,"abcd"[j],9,BLUE,True,italic=True)
            prob=[[.5,.5,0,0],[1/3,1/3,1/3,0],[.25]*4][k if not(k==1 and j==3) else 0]
            for i,z in enumerate(prob):
                shade=MINT if z and i<2 else SAND if z else PALE
                f.box(x+26+i*26,y,25,10,shade)
                f.text(x+26+i*26,y,25,10,{0:"–",.5:"½",1/3:"⅓",.25:"¼"}[z],8.5,INK)
        for row,count in [[(0,2),(2,2)],[(0,3),(3,1)],[(0,4)]][k]:
            f.line(x+22,43+row*11,x+22,40+(row+count)*11,BLUE,2)
        f.text(x,88,146,15,caption,8.5)
        f.text(x,104,146,14,"Level %d     Bound %d"%(k,bnd),9.5,TEAL,True)
    f.line(155,25,155,115,LIGHT,.6)
    f.line(312,25,312,115,LIGHT,.6)
    f.text(2,125,464,17,"(b)   Pricing and branching at level 1",10,BLUE,True,left=True)
    f.line(2,144,466,144,LIGHT,.75)
    modules=[]
    for x,w,title,line in [(3,100,"Restricted master","Seat and clique rows"),(166,114,"Exact block pricing","Check rational bound"),(338,127,"Branch on a collision","Ban the seat in block i or j")]:
        modules.append(f.box(x,161,w,39,MINT if x==166 else PALE))
        f.text(x,163,w,16,title,9,BLUE,True)
        f.text(x,180,w,16,line,8.5,INK)
    for j,(x,end,lab) in enumerate([(103,166,"Dual prices"),(280,338,"If needed")]):
        arrow=f.line(x,180.5,end,180.5,BLUE,1,True)
        arrow.begin_connect(modules[j],3)
        arrow.end_connect(modules[j+1],1)
        f.text(x,159,end-x,16,lab,8,GREY)
    f.line(223,200,223,223,TEAL,1).begin_connect(modules[1],2)
    f.line(223,223,53,223,TEAL,1)
    f.line(53,223,53,200,TEAL,1,True).end_connect(modules[0],2)
    f.text(58,203,161,17,"Improving schedule columns",8.5,TEAL)
    f.text(253,207,211,16,"Prune if the bound rules out improvement.",8.5,GREY)
    return f.save()


def outage():
    f=Exhibit("fig4_resilience",141)
    for j,title in enumerate(["(a)   One persistent loss","(b)   A separate loss in each shift"]):
        x=j*240+2
        f.header(x,224,title)
        for i,t in enumerate(["Robot","Morning","Evening"]):
            f.text(x+68*i+7,23,66,18,t,9,BLUE,True)
        for row in range(2):
            y=43+26*row
            f.text(x+7,y,66,24,["p₁","p₂"][row],10,INK,True)
            for col in range(2):
                xx=x+75+68*col
                failed=(row==0) if not j else (col==row)
                f.box(xx,y,66,24,PALE if failed else MINT)
                f.text(xx,y,66,24,str(1 if col==row else 5),11,GREY if failed else TEAL,not failed)
                if failed:
                    f.line(xx+9,y+19,xx+57,y+5,RUST,1.4)
        f.text(x,98,224,20,["5 + 1 = 6","5 + 5 = 10"][j],12,[TEAL,RUST][j],True)
        f.text(x,120,224,15,["Losing p₂ instead gives 1 + 5 = 6.","The failed identity changes at midday."][j],9,INK)
    return f.save()


if __name__ == "__main__":
    decks=[choice(),forest(),pricing(),outage()]
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([os.environ.get("SOFFICE_BIN","soffice"),
            "-env:UserInstallation="+Path(d).as_uri(),"--headless","--convert-to",
            "pdf:impress_pdf_Export:"+json.dumps({
                "ReduceImageResolution":{"type":"boolean","value":"false"},
                "UseLosslessCompression":{"type":"boolean","value":"true"}
            }, separators=(",",":")),"--outdir",str(OUT),*map(str,decks)],check=True)
    for p in decks:
        if not (OUT/(p.stem+".pdf")).is_file():
            raise RuntimeError(f"Missing PDF for {p.name}")
