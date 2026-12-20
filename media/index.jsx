import React from "react";
import {
  AbsoluteFill,
  Audio,
  Composition,
  Img,
  Sequence,
  registerRoot,
  staticFile,
  useCurrentFrame,
} from "remotion";
import "@fontsource/source-serif-4/latin-400.css";
import "@fontsource/source-serif-4/latin-400-italic.css";
import "@fontsource/inter-tight/latin-500.css";
import nib from "../docs/nib.png";

const ivory = "#fff1da",
  gold = "#e8bc82",
  ink = "#211910",
  wine = "#801e16";
const pos = (left, top) => ({ position: "absolute", left, top });
const label = {
  fontFamily: "Inter Tight",
  fontSize: 30,
  fontWeight: 500,
  letterSpacing: 6,
  textTransform: "uppercase",
};
const sans = {
  fontFamily: "Inter Tight",
  fontSize: 48,
  fontWeight: 500,
  letterSpacing: 0.2,
};
const ease = (f, a = 0, d = 24) =>
  Math.min(1, Math.max(0, (f - a) / d)) ** 2 *
  (3 - 2 * Math.min(1, Math.max(0, (f - a) / d)));
const reveal = (f, a = 0) => ({
  opacity: ease(f, a),
  transform: "translateY(" + 18 * (1 - ease(f, a)) + "px)",
});
function Light({ f }) {
  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        background:
          "radial-gradient(ellipse at " +
          (65 + f * 0.035) +
          "% 54%,transparent 27%,rgba(0,8,10,.18) 67%,rgba(0,5,7,.68))",
      }}
    >
      {Array.from({ length: 54 }, (_, i) => {
        const r = 1 + (i % 5);
        return (
          <div
            key={i}
            style={{
              ...pos(
                (i * 349.1 + f * (0.08 + (i % 4) * 0.075)) % 1920,
                (i * 133.7 + f * 0.18) % 1080,
              ),
              width: r,
              height: r,
              borderRadius: "50%",
              background: "#ffde99",
              boxShadow: "0 0 8px #ffd494",
              opacity: 0.24 + 0.17 * Math.sin(i + f / 27),
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
}
function Pen() {
  const f = useCurrentFrame();
  return (
    <>
      <Img
        src={nib}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(90deg,#000c0cec,rgba(4,12,12,.68) 36%,transparent 70%)",
        }}
      />
      <Light f={f} />
      <div style={{ ...pos(132, 295), width: 980 }}>
        <div style={{ ...label, color: gold }}>
          3.0   /   Synthetic example
        </div>

          <>
            <div
              style={{
                fontSize: 196,
                letterSpacing: -11,
                marginLeft: -6,
                marginTop: 11,
                lineHeight: 1.3,
              }}
            >
              Veridex
            </div>
            <div style={{ ...sans, fontSize: 50, ...reveal(f, 17) }}>
              Check the paper.
              <br />
              Challenge the criticism.
            </div>
          </>
      </div>
    </>
  );
}
function Mark({ f, start, x, y, w, h }) {
  return (
    <svg
      style={{ ...pos(x, y), overflow: "visible" }}
      width={w}
      height={h}
      viewBox="0 0 200 100"
      preserveAspectRatio="none"
    >
      <path
        d="M 166 10 C 101 -7 5 7 3 51 C 1 113 197 108 197 44 C 196 15 144 0 111 5"
        fill="none"
        stroke={wine}
        strokeWidth="5"
        vectorEffect="non-scaling-stroke"
        strokeLinecap="round"
        pathLength="1"
        strokeDasharray="1"
        strokeDashoffset={1 - ease(f, start, 23)}
      />
    </svg>
  );
}
function Paper({ f, children }) {
  return (
    <AbsoluteFill
      style={{
        perspective: 2100,
        background:
          "radial-gradient(ellipse at 60% 40%,#594332,#101716 66%,#050a0b)",
      }}
    >
      <div
        style={{
          ...pos(228, 110),
          width: 1460,
          height: 1030,
          transformStyle: "preserve-3d",
          transform:
            "translateZ(" +
            (-72 + f * 0.89) +
            "px) rotateX(" +
            (16 - f * 0.065) +
            "deg) rotateY(-6deg) rotateZ(" +
            (-5 + f * 0.021) +
            "deg)",
        }}
      >
        {[-3, -2, -1, 0].map((i) => (
          <div
            key={i}
            style={{
              ...pos(0, 0),
              width: "100%",
              height: "100%",
              transform:
                "translateZ(" +
                i * 10 +
                "px) rotate(" +
                (i === -3 ? -5 : i === -2 ? 6 : i === -1 ? 2 : 0) +
                "deg)",
              boxShadow: "0 9px 24px #070504bc",
              background: i
                ? "#b19a7c"
                : "linear-gradient(105deg,#b39670,#f8e1bd 38%,#faeacb 69%,#c8ac84)",
              color: ink,
            }}
          >
            {i === 0 && (
              <>
                <svg
                  width="100%"
                  height="100%"
                  style={{
                    ...pos(0, 0),
                    opacity: 0.24,
                    mixBlendMode: "multiply",
                  }}
                >
                  <filter id="fiber">
                    <feTurbulence
                      type="fractalNoise"
                      baseFrequency=".71"
                      numOctaves="3"
                      seed="32"
                    />
                  </filter>
                  <rect width="100%" height="100%" filter="url(#fiber)" />
                </svg>
                {children}
              </>
            )}
          </div>
        ))}
      </div>
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(116deg,rgba(0,12,16,.66),transparent " +
            (27 + f * 0.065) +
            "%,transparent 70%,rgba(8,12,11,.48)),linear-gradient(0deg,#040b0e 1%,transparent 36%)",
        }}
      />
      <Light f={f} />
    </AbsoluteFill>
  );
}
function Table() {
  const f = useCurrentFrame();
  return (
    <>
      <Paper f={f}>
        <div style={{ ...pos(112, 100), ...label }}>
          Table 1 &nbsp; / &nbsp; Response at week four
        </div>
        <div
          style={{
            ...pos(108, 196),
            width: 1240,
            borderTop: "4px solid",
            borderBottom: "3px solid",
          }}
        >
          {[
            ["Population", "Responders", "Rate"],
            ["All enrolled", "32 / 100", "32%"],
            ["Assessed", "32 / 78", "41%"],
          ].map((row, i) => (
            <div
              key={i}
              style={{
                display: "grid",
                gridTemplateColumns: "48% 34% 18%",
                alignItems: "center",
                fontSize: i ? 72 : 48,
                fontStyle: i ? "normal" : "italic",
                height: i ? 158 : 115,
                borderBottom: "2px solid #76654b",
              }}
            >
              {row.map((x) => (
                <span key={x}>{x}</span>
              ))}
            </div>
          ))}
          <Mark f={f} start={21} x={974} y={133} w={245} h={130} />
          <Mark f={f} start={62} x={974} y={288} w={245} h={130} />
        </div>
      </Paper>
      <div
        style={{
          ...pos(0, 881),
          width: "100%",
          textAlign: "center",
          fontSize: 68,
          textShadow: "0 3px 15px black",
          ...reveal(f, 10),
        }}
      >
        Same 32 responders. Different denominators.
      </div>
    </>
  );
}
const mint = "#94ddc5";
const faint = "#9faea9";
function Frame({section, title, children, note}) {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{background:"radial-gradient(ellipse at 85% 0%,#283b36,#091819 58%,#061111)"}}>
    <div style={{...pos(120,94),...label,color:gold}}>{section}</div>
    <div style={{position:"absolute",top:78,right:120,fontSize:52}}>Veridex <i style={{color:gold}}>3.0</i></div>
    <div style={{...pos(120,176),width:1680,height:2,background:"#5e6a5c"}}/>
    <div style={{...pos(112,215),fontSize:96,letterSpacing:-3,...reveal(f,0)}}>{title}</div>
    {children}
    <div style={{...pos(120,895),width:1680,borderTop:"2px solid #5e6a5c",paddingTop:28,...sans,fontSize:40,color:ivory,...reveal(f,36)}}>{note}</div>
  </AbsoluteFill>;
}
function Checks() {
  const f = useCurrentFrame();
  return <Frame section="01   /   Release checks" title="What stops a report?" note="The pilot holds the report until the reviewer resolves the issue.">
    {["A summary cites unrelated evidence","An appendix changes the comparison","An open question could reverse the score"].map((t,i)=>{
      const x=10+17*i;
      return <div key={t} style={{...pos(120,403+148*i), width:1680,display:"flex",alignItems:"center",gap:44,...reveal(f,x)}}>
        <div style={{...label,color:faint}}>0{i+1}</div>
        <span style={{...sans,fontSize:54,flex:1}}>{t}</span>
        <div style={{border:"2px solid "+gold,borderRadius:9,padding:"16px 28px",...label,fontSize:30,color:gold,opacity:ease(f,x+11,9),transform:"rotate(-3deg)"}}>Blocked</div>
      </div>})}
  </Frame>;
}
function VisualTrial(){
  const f=useCurrentFrame();
  return <Frame section="02   /   Synthetic visual test" title="One paper. Two versions of the figures." note="Both affected verdicts changed correctly. The other ten stayed the same.">
    <div style={{...pos(105,348),fontSize:218,letterSpacing:-9,color:mint,...reveal(f,9)}}>100%</div>
    <div style={{...pos(120,675),...sans,fontSize:47,...reveal(f,17)}}>accuracy · 24 of 24 correct</div>
    {["Original artwork","Changed artwork"].map((text,i)=>
      <div key={i} style={{...pos(902,400+214*i),width:880,...reveal(f,9+i*16)}}>
        <div style={{...sans,fontSize:46,display:"flex",justifyContent:"space-between"}}>{text}<span style={{color:mint}}>12 / 12</span></div>
        <div style={{display:"flex",gap:10,marginTop:30}}>
          {Array.from({length:12},(_,j)=><div key={j} style={{width:64,height:56,borderRadius:5,background:"#304442",overflow:"hidden"}}>
            <div style={{background:mint,height:56,width:64*ease(f,16+17*i+j*2,12)}}/>
          </div>)}
        </div>
      </div>)}
    <div style={{...pos(120,794),...sans,fontSize:43,color:gold,...reveal(f,33)}}>10 of 10 invalid claims detected · 0 false alarms</div>
  </Frame>;
}
function Biomedical(){
  const f=useCurrentFrame();
  return <Frame section="03   /   Biomedical claim screening" title="375 abstracts. 2,933 sentences." note="These tests measure specific tasks. Whole-paper accuracy remains unknown.">
    {[[544,571,"Recall","annotated sentences found"],[544,1146,"Precision","flagged sentences matched"]].map(([n,d,t,detail],i)=>
      <div key={t} style={{...pos(120,375+242*i),width:1680,...reveal(f,7+15*i)}}>
        <div style={{...sans,fontSize:48,display:"flex",justifyContent:"space-between"}}>{t}<span style={{fontSize:41,color:ivory}}>{n} of {d.toLocaleString("en-US")} {detail}</span></div>
        <div style={{...pos(0,66),fontSize:115,color:i?gold:mint,letterSpacing:-4}}>{(100*n/d).toFixed(2)}%</div>
        <div style={{...pos(410,122),width:1270,height:48,background:"#304442",borderRadius:5}}>
          <div style={{height:48,background:i?gold:mint,width:1270*n/d*ease(f,13+15*i,36),borderRadius:5}}/>
        </div>
      </div>)}
  </Frame>;
}
function Shot({ length, children }) {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        opacity:
          (1 - ease(f, length - 13, 13)) *
          (length === 120 && children.type === Pen ? 1 : ease(f, 0, 10)),
      }}
    >
      {children}
    </AbsoluteFill>
  );
}
function Film() {
  return (
    <AbsoluteFill
      style={{
        background: "#030909",
        fontFamily: "Source Serif 4",
        fontWeight: 400,
        color: ivory,
      }}
    >
      <Audio src={staticFile("score.wav")} />
      <Sequence durationInFrames={120}>
        <Shot length={120}>
          <Pen />
        </Shot>
      </Sequence>
      <Sequence from={120} durationInFrames={144}>
        <Shot length={144}>
          <Table />
        </Shot>
      </Sequence>
      <Sequence from={264} durationInFrames={120}>
        <Shot length={120}>
          <Checks />
        </Shot>
      </Sequence>
      <Sequence from={384} durationInFrames={168}>
        <Shot length={168}>
          <VisualTrial />
        </Shot>
      </Sequence>
      <Sequence from={552} durationInFrames={168}>
        <Shot length={168}>
          <Biomedical />
        </Shot>
      </Sequence>
    </AbsoluteFill>
  );
}
registerRoot(() => (
  <Composition
    id="Veridex"
    component={Film}
    width={1920}
    height={1080}
    fps={24}
    durationInFrames={720}
  />
));
