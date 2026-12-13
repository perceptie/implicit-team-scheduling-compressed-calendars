"""PowerPoint originals for Figs. 1--5. All dimensions are PDF points.

Keep geometry, labels and node states editable. Only the two views of
the inspection equipment are rendered layers, supplied by Blender.
"""
from pathlib import Path
import json
import os
import subprocess
import tempfile

from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.xmlchemy import OxmlElement

HERE = Path(__file__).resolve().parent
OUT = HERE / "pdf" if (HERE / "pdf").is_dir() else HERE
INK, BLUE, SEA, FIRE = "192C44", "305CA6", "007C72", "BE4F21"
DIM, FADE, LINE = "506075", "F0F3F8", "C3D0DF"
ICE, FOAM, ROSE, WHITE = "E0EAF9", "D1F0E9", "FCE2D1", "FFFFFF"
color = RGBColor.from_string


class Panel:
    def __init__(self, name, height, width=520):
        self.name = name
        self.deck = Presentation()
        self.deck.slide_width = Pt(width)
        self.deck.slide_height = Pt(height)
        self.deck.core_properties.author = "Zixi Wang and Weimin Wu"
        self.deck.core_properties.title = name.replace("_", " ")
        self.deck.core_properties.comments = ""
        self.slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])
        self.sh = self.slide.shapes

    def group(self, name):
        g = self.slide.shapes.add_group_shape()
        g.name = name
        g.shadow.inherit = False
        self.sh = g.shapes

    def label(self, x, y, txt, w=40, pt=9.5, c=INK, bold=False, math=False, sub=None):
        h = pt * 1.46
        obj = self.sh.add_textbox(Pt(x-w/2),Pt(y-h/2),Pt(w),Pt(h))
        obj.name = txt
        frame = obj.text_frame
        frame.word_wrap = False
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        p = frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        p.space_before = p.space_after = Pt(0)
        pieces = [txt] if sub is None else txt.partition(sub)
        for j, part in enumerate(pieces):
            r = p.add_run()
            r.text = part
            r.font.name = "Times New Roman" if math else "Arial"
            r.font.italic = math
            r.font.bold = bold
            r.font.size = Pt(pt)
            r.font.color.rgb = color(c)
            if j == 1:
                r._r.get_or_add_rPr().set("baseline", "-17500")
        return obj

    def title(self,x,w,title):
        self.label(x,9,title,w,10.5,INK,True)

    def tile(self, x, y, w, h, fill, stroke=None, lw=.7, disk=False):
        obj = self.sh.add_shape(MSO_SHAPE.OVAL if disk else MSO_SHAPE.RECTANGLE,
                                Pt(x-w/2),Pt(y-h/2),Pt(w),Pt(h))
        obj.shadow.inherit = False
        obj.fill.solid()
        obj.fill.fore_color.rgb = color(fill)
        if stroke:
            obj.line.width = Pt(lw)
            obj.line.color.rgb = color(stroke)
        else:
            obj.line.fill.background()
        return obj

    def line(self,x,y,X,Y,c=DIM,lw=1.1,tip=False,dash=False):
        ln = self.sh.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x),Pt(y),Pt(X),Pt(Y))
        ln.shadow.inherit = False
        ln.line.color.rgb = color(c)
        ln.line.width = Pt(lw)
        if dash:
            ln.line.dash_style = 4
        if tip:
            end = OxmlElement("a:tailEnd")
            end.set("type","triangle")
            ln.line._get_or_add_ln().append(end)

    def node(self,x,y,t,round_node=False,marked=False,size=20):
        fill,edge = (ROSE,FIRE) if marked else (FOAM,SEA) if round_node else (ICE,BLUE)
        self.tile(x,y,size,size,fill,edge,1,round_node)
        self.label(x,y-.4,t,size,12,edge,True,True)

    def save(self):
        p = HERE / (self.name+".pptx")
        for effect in self.slide._element.xpath(".//a:effectRef"):
            effect.set("idx", "0")
        # Use the English family aliases for the template's unused CJK fallbacks.
        for part in self.deck.part.package.iter_parts():
            if part.partname.endswith("/theme1.xml"):
                part.blob = (part.blob.decode("utf-8")
                             .replace("\u5b8b\u4f53", "SimSun")
                             .replace("\u65b0\u7d30\u660e\u9ad4", "PMingLiU").encode("utf-8"))
        self.deck.save(p)
        return p


def inspection():
    f = Panel("fig1_inspection",153)
    f.group("Skill requirements and feasible profiles")
    f.title(60,119,"(a)  Eligibility")
    for x,y,X,Y in [(26,47,26,99),(92,47,26,99),(92,47,92,99)]:
        f.line(x,y,X,Y,INK,1.4)
    for x,t,s,p,g in [(26,"u","a","p","a, b"),(92,"v","b","q","b")]:
        f.node(x,47,t,size=22)
        f.node(x,99,p,True,size=22)
        f.label(x,27,s,38,10,BLUE,False,True)
        f.label(x,120,g,42,10,SEA,False,True)
    f.label(59,140,"One slot",95,9.5,INK,True)
    for i,(file,title,t,c) in enumerate([
            ("fixed","(b)  Fixed teams","p₂  (K)",FIRE),
            ("joint","(c)  Joint schedule","q₁  (1)",SEA)]):
        f.group(title)
        left = 120 + i*201
        f.title(left+99,192,title)
        f.sh.add_picture(str(HERE/("inspection_"+file+".png")),Pt(left),Pt(13),width=Pt(198))
        f.label(left+52,140,"p₁  (0)",70,10.5,BLUE,True)
        f.label(left+145,140,t,70,10.5,c,True)
    return f.save()


def messages():
    f = Panel("fig2_messages",135)
    f.group("Incidence graph and central task")
    f.title(76,151,"(a)  Reserve slot 0")
    for (x,y),(X,Y),cut in [((16,72),(66,72),False),((66,72),(131,36),True),
                            ((66,72),(84,110),False),((84,110),(146,95),False),
                            ((146,95),(131,36),True)]:
        f.line(x,y,X,Y,FIRE if cut else DIM,1.25,False,cut)
    for x,y,t in [(16,72,"u"),(66,72,"p"),(131,36,"v"),(84,110,"x"),(146,95,"q")]:
        f.node(x,y,t,t in "pq",t=="v")
    f.label(111,33,"A",20,9,BLUE,True)
    f.label(16,52,"A",20,9,BLUE,True)
    f.label(64,111,"B",18,9,BLUE,True)
    f.group("Conditional messages toward the root")
    f.title(254,168,"(b)  Subtree messages")
    for x,y,X,Y in [(191,98,245,98),(245,98,311,98),(191,98,191,40)]:
        f.line(x,y,X,Y,LINE,1.55)
    for x,y,t in [(191,40,"u"),(191,98,"p"),(245,98,"x"),(311,98,"q")]:
        f.node(x,y,t,t in "pq")
    f.line(191,52,191,85,BLUE,1.35,True)
    f.label(211,64,"0",16,10,BLUE,True)
    f.line(298,98,258,98,SEA,1.5,True)
    f.line(232,98,204,98,SEA,1.5,True)
    f.label(279,79,"(⊥, {v})",54,10.5,SEA,True)
    f.label(218,119,"(∗B, {v})",67,10.5,SEA,True,sub="B")
    f.node(311,40,"v",marked=True)
    f.line(311,52,311,85,FIRE,1.25,False,True)
    f.label(290,39,"0",18,10,FIRE,True)
    f.group("Physical assignment")
    f.title(434,160,"(c)  Physical slots")
    for j,(x,t) in enumerate([(396,"0"),(443,"1"),(490,"2")]):
        f.label(x,53,t,34,9.5,DIM,True)
        for k,y in enumerate([75,99]):
            v = [["u","x",""],["v","",""]][k][j]
            fill,edge = (ROSE,FIRE) if v=="v" else (ICE,BLUE) if v else (FADE,DIM)
            f.tile(x,y,45,22,fill)
            if v:
                f.label(x,y,v,24,12,edge,True,True)
    f.label(357,75,"p₁",23,10.5,BLUE,True)
    f.label(357,99,"q₁",23,10.5,SEA,True)
    for x,w,t in [(396,45,"A"),(466.5,92,"B")]:
        f.label(x,32,t,w,10,INK,True)
        f.line(x-w/2,42,x+w/2,42,DIM,.85)
    f.line(443,121,490,121,BLUE,1.25,True)
    f.line(490,121,443,121,BLUE,1.25,True)
    return f.save()


def hierarchy():
    f = Panel("fig3_partitions",146)
    for level,bound in enumerate([0,1,4]):
        x = 1 + 174*level
        f.group("Level "+str(level))
        f.title(x+84,162,["(a)   Pair and two singletons","(b)   Triple and singleton","(c)   All four tasks"][level])
        # Each drawn edge suppresses one distinct compulsory profile.
        pos=[(x+11,98),(x+38,38),(x+38,77),(x+65,98)]
        for i,(a,b) in enumerate(pos):
            for j in range(i+1,4):
                internal=j<level+2
                f.line(a,b,*pos[j],BLUE if internal else "9AAABA",
                       1.65 if internal else .85,False,not internal)
        for i,(a,b) in enumerate(pos):
            chosen=i<level+2
            f.tile(a,b,17,17,BLUE if chosen else WHITE,BLUE if chosen else DIM,1,True)
            f.label(a,b,str(i),15,9.5,WHITE if chosen else DIM,True)
        for j,(t,fee) in enumerate(zip([0,1,2,3],["0","0","1","3"])):
            a=x+94+19*j
            f.label(a,34,fee,16,9.5,INK,True)
            for k in range(4):
                n=level+2 if k<level+2 else 2
                f.tile(a,52+17*k,18,16,[ICE,ICE,FOAM,ROSE][j] if t<n else FADE)
                if t<n:
                    f.label(a,52+17*k,["½","⅓","¼"][n-2],17,11,INK,True)
        for i,j in [(0,level+1)]+[(k,k) for k in range(level+2,4)]:
            f.line(x+81,45+17*i,x+81,59+17*j,BLUE if i==0 else DIM,1.9)
        f.label(x+84,131,"LP = "+str(bound),96,11,BLUE if not level else SEA,True)
    return f.save()


def search():
    f = Panel("fig4_pricing",134)
    f.group("Master and exact repricing")
    f.title(129,245,"(a)  Generating columns")
    for j in range(5):
        for k in range(5):
            on=(k+j*2)%5<2
            f.tile(20+j*10,49+10*k,9.2,9.2,BLUE if on else ICE)
    for k in range(5):
        f.tile(72,49+10*k,9.2,9.2,SEA if k in [1,4] else FOAM)
    f.label(45,109,"Restricted master",88,9,INK,True)
    f.line(81,48,156,48,BLUE,1.3,True)
    f.label(117,35,"π, μ",52,11,BLUE,True,True)
    f.line(156,90,81,90,SEA,1.3,True)
    f.label(118,104,"Columns",61,9.5,SEA,True)
    for y,c in [(44,BLUE),(95,SEA)]:
        for j in range(3):
            f.line(171+23*j,y+(-7 if j%2==0 else 7),194+23*j,y+(7 if j%2==0 else -7),c,1.15)
        for j in range(4):
            f.tile(171+23*j,y+(-7 if j%2==0 else 7),11,11,WHITE,c,1.35,j%2==1)
    f.label(205,69,"Exact pricing",85,9.5,INK,True)
    f.line(184,118,207,118,SEA,1.2,True)
    f.label(219,118,"L",20,12,SEA,True,True)
    f.line(264,23,264,127,LINE,.7)
    f.group("Conflicting tuple and two admissible bans")
    f.title(393,235,"(b)  Branching on a shared seat")
    def matrix(x,y,ban=None):
        for k in [0,1]:
            f.label(x-12,y+15*k,"ij"[k],17,11,INK,True,True)
            for j in range(5):
                a=x+17*j; b=y+15*k
                use = ban is None and (j==2 or j==k*4)
                f.tile(a,b,16,14,ROSE if j==2 and (use or ban==k) else ICE if use else FADE,
                       FIRE if j==2 and (use or ban==k) else None,.75)
                if use:
                    f.label(a,b,"1",14,9,FIRE if j==2 else BLUE,True)
                elif j==2 and ban==k:
                    f.line(a-5,b+5,a+5,b-5,FIRE,1.65)
                    f.line(a-5,b-5,a+5,b+5,FIRE,1.65)
    matrix(362,41)
    f.label(396,25,"(r, h)",50,10,FIRE,True,True)
    for x,k in [(334,0),(460,1)]:
        f.line(396,66,x,82,DIM,1.1,True)
        matrix(x-34,93,k)
        f.label(x,126,"Ban in "+("i" if not k else "j"),87,9,INK,True)
    return f.save()


def outage():
    f = Panel("fig5_outage",107,252)
    for idx,(x,title) in enumerate([(0,"(a)  Call price"),(127,"(b)  Total cost")]):
        f.group(title)
        f.title(x+59,115,title)
        for j in range(2):
            f.label(x+55+41*j,43,["AM","PM"][j] if not idx else ["p₁","p₂"][j],37,9,DIM,True)
            f.label(x+21,63+23*j,["p₁","p₂"][j],22,9.5,DIM,True)
            for k in range(2):
                a,b=x+55+41*k,63+23*j
                on = j==k
                val = ([[1,5],[5,1]],[[6,10],[2,6]])[idx][j][k]
                f.tile(a,b,39,21,(FOAM if on else ROSE if val==10 else FADE) if idx else
                       (ICE if on else FADE), SEA if idx and on else None,1.1)
                f.label(a,b,str(val),31,11,SEA if idx and on else FIRE if val==10 else INK,True)
        if idx:
            f.label(x+76,27,"PM loss",80,8.8,INK)
            f.label(x+19,43,"AM loss",39,8.8,INK)
        else:
            f.label(x+76,27,"Shift",77,8.8,INK)
    return f.save()


if __name__ == "__main__":
    files = [inspection(),messages(),hierarchy(),search(),outage()]
    with tempfile.TemporaryDirectory() as folder:
        options = {"ReduceImageResolution":{"type":"boolean","value":"false"},
                   "UseLosslessCompression":{"type":"boolean","value":"true"}}
        subprocess.run([os.environ.get("SOFFICE_BIN","soffice"),
            "-env:UserInstallation="+Path(folder).as_uri(),"--headless","--convert-to",
            "pdf:impress_pdf_Export:"+json.dumps(options,separators=(",",":")),
            "--outdir", folder, *map(str,files)],check=True)
        for p in files:
            pdf = Path(folder)/(p.stem+".pdf")
            if not pdf.is_file() or not pdf.stat().st_size:
                raise RuntimeError("Missing export: "+p.name)
        for p in files:
            name = p.stem+".pdf"
            (OUT/name).write_bytes((Path(folder)/name).read_bytes())
