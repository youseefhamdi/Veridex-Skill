"""Regenerate the README's self-contained SVG illustrations with Python 3."""
from pathlib import Path
from html import escape

docs = Path(__file__).resolve().parents[1] / "docs"
ink, paper, mint, gold, red = "#0a211f", "#fff5df", "#80d9bc", "#ffca79", "#a83726"
serif, sans, mono = "Georgia,serif", "Arial,sans-serif", "monospace"


class Figure:
    def __init__(self, h, section, title, description, dark=False):
        self.fg, self.bg, self.accent = (paper, ink, gold) if dark else (ink, paper, red)
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{h}" viewBox="0 0 1200 {h}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
            f'<rect width="1200" height="{h}" fill="{self.bg}"/>',
        ]
        self.text(58, 59, section, 23, self.accent, mono)
        self.text(1140, 59, "Veridex", 33, self.fg, serif, "end")
        self.line(83)
        self.text(55, 157, title, 54, self.fg, serif)

    def text(self, x, y, s, size=29, color=None, font=sans, anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" fill="{color or self.fg}" font-family="{font}" font-size="{size}" text-anchor="{anchor}">{escape(s)}</text>')

    def line(self, y):
        self.parts.append(f'<path d="M58 {y}H1142" stroke="{self.fg}" opacity=".35" stroke-width="2"/>')

    def save(self, name):
        (docs / (name + ".svg")).write_text("\n".join(self.parts + ["</svg>", ""]), encoding="utf8")


f = Figure(602, "01   /   FICTIONAL STUDY", "Which response rate is right?",
           "32 responders out of 78 completers or 100 enrolled. The abstract needs a denominator.", True)
for i in range(100):
    color = gold if i < 32 else mint if i < 78 else paper
    f.parts.append(f'<circle cx="{76+36*(i%10)}" cy="{204+34*(i//10)}" r="11" stroke="{color}" stroke-width="2" fill="{color if i<78 else ink}"/>')
for i, (label, value) in enumerate([("ABSTRACT  /  COMPLETERS", "32 ÷ 78 ≈ 41%"), ("TABLE 1  /  ALL ENROLLED", "32 ÷ 100 = 32%")]):
    f.text(495, 226+i*142, label, 23, mint if not i else paper, mono)
    f.text(492, 300+i*142, value, 69, paper, serif)
f.text(494, 517, "Same 32 responders. Name both groups.", 32, gold)
f.save("evidence-trail")

f = Figure(754, "02   /   REVIEW PROCESS", "From venue choice to a review",
           "Choose the venue and permissions. Trace claims, check evidence, challenge objections and proofread the report.")
rows = [
    ("Set the scope", "The author selects a venue. Check its policies", "and agree on what the agent may access."),
    ("Trace the claim", "Follow each claim through the text, tables and", "figure panels. Mark anything unreadable."),
    ("Repeat the check", "Verify quotes, units, denominators and arithmetic", "against the cited source."),
    ("Challenge the finding", "Look for evidence that resolves the objection.", "Withdraw it if the paper already answers it."),
    ("Deliver the report", "Explain the judgment, cite the evidence and", "proofread the report before export."),
]
f.parts.append(f'<path d="M86 225V653" stroke="{red}" stroke-width="3"/>')
for i,(name,a,b) in enumerate(rows):
    y = 231+i*107
    f.parts.append(f'<circle cx="86" cy="{y-5}" r="27" fill="{ink}"/>')
    f.text(86,y+3,str(i+1),24,gold,mono,"middle")
    f.text(139,y+6,name,35,ink,serif)
    f.text(543,y-9,a,26)
    f.text(543,y+26,b,26)
f.save("veridex-architecture")

f = Figure(830, "03   /   v0.1.3     •     REPLAY RESULTS", "What the checks measured",
           "The compact trial detected nine planted errors with zero false alerts. Biomedical recall was 95.27% and precision was 48.10%. Whole-paper performance remains unknown.", True)
f.text(58,220,"24 SYNTHETIC COMMENTS   /   COMPACT PACKAGE",25,gold,mono)
for x,val,label in [(58,"9 / 9","planted errors found"),(454,"0 / 9","false alerts on controls"),(878,"6 / 6","requests excluded")]:
    f.text(x,311,val,78,paper,serif)
    f.text(x,357,label,28)
f.line(396)
f.text(58,453,"375 BIOMEDICAL ABSTRACTS   /   PRIMARY SCREEN",25,gold,mono)
for i,(label,rate,count,den,desc) in enumerate([("Recall","95.27%",544,571,"annotated claims found"),("Precision","48.10%",544,1131,"flags matched a claim")]):
    y = 531+112*i
    f.text(58,y,label,36)
    f.text(1142,y,rate,46,paper,serif,"end")
    f.parts.append(f'<path d="M272 {y-12}h650" stroke="#36514c" stroke-width="24"/><path d="M272 {y-12}h{650*count/den:.2f}" stroke="{mint if not i else gold}" stroke-width="24"/>')
    f.text(272,y+35,f"{count} of {den:,} {desc}",26)
f.line(726)
f.text(58,787,"Whole-paper accuracy and precision remain unknown.",32,gold)
f.save("veridex-evaluation")

f = Figure(694,"04   /   STATISTICAL CHECK", "Can the reported p-value be right?",
           "For t(50) = 0.83 the two-sided p-value is about .41. The study reports .002. Request the original output.")
def point(t):
    return f"{599+125*t:.2f},{433-210*(1+t*t/50)**-25.5:.2f}"

def curve(a,b):
    return " ".join(point(a+(b-a)*i/100) for i in range(101))

for a,b in [(-4,-.83),(.83,4)]:
    f.parts.append(f'<polygon points="{599+125*a},433 {curve(a,b)} {599+125*b},433" fill="{gold}"/>')
f.parts.append(f'<polyline points="{curve(-4,4)}" stroke="{ink}" stroke-width="5" fill="none"/>')
f.line(433)
for t in [-.83,0,.83]:
    f.text(599+125*t,474,str(t),24,ink,mono,"middle")
f.text(74,264,"REPORTED",23,red,mono)
f.text(72,326,"p = .002",53,red,serif)
f.text(871,264,"TWO TAILS",23,ink,mono)
f.text(869,326,"p ≈ .41",53,ink,serif)
f.text(58,553,"With 50 degrees of freedom, t = 0.83 gives p ≈ .41.",39,ink,serif)
f.text(58,620,"Ask for the original output to see which value needs correction.",29,red)
f.save("veridex-notes")

f = Figure(594, "05   /   HISTORICAL RECORD     •     3.0.0", "Three checks with different scopes",
           "The legacy release passed 188 software tests. The visual trial scored 24 claims. A separate manuscript trial found five of eight injected changes.",True)
for i,(value,name,detail) in enumerate([
    ("188","Software tests passed","Clean checkout of the standalone 3.0.0 release"),
    ("24 / 24","Correct visual verdicts","Two versions of one synthetic paper"),
    ("5 / 8","Seeded changes found","Two modified papers, text only, without clean controls"),
]):
    y=244+131*i
    f.text(60,y+22,value,65,gold,serif)
    f.text(335,y,name,39,paper,serif)
    f.text(336,y+42,detail,27)
    if i<2:
        f.line(y+75)
f.save("veridex-release")
