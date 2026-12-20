import React from "react";
import {
  AbsoluteFill,
  Audio,
  Composition,
  Img,
  Sequence,
  Still,
  interpolate,
  registerRoot,
  staticFile,
  useVideoConfig,
  useCurrentFrame,
} from "remotion";
import "@fontsource/source-serif-4/latin-400.css";
import "@fontsource/source-serif-4/latin-400-italic.css";
import "@fontsource/inter-tight/latin-500.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import nib from "../docs/nib.png";

const ink = "#0a211f",
  paper = "#fff5df",
  gold = "#ffca79",
  red = "#ad3928",
  mint = "#80d9bc";
const pos = (left, top) => ({ position: "absolute", left, top });
const serif = "Source Serif 4",
  sans = "Inter Tight",
  mono = "IBM Plex Mono";
const rise = (f, start = 0, d = 20) =>
  1 -
  (1 -
    interpolate(f, [start, start + d], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })) **
    4;

function Type({
  x,
  y,
  size,
  color,
  children,
  font = serif,
  delay,
  italic = false,
}) {
  const f = useCurrentFrame();
  const p = delay === undefined ? 1 : rise(f, delay, 24);
  return (
    <div
      style={{
        ...pos(x, y + 32 * (1 - p)),
        opacity: p,
        fontFamily: font,
        fontSize: size,
        color,
        lineHeight: 1.15,
        fontStyle: italic ? "italic" : "normal",
        letterSpacing: font === mono ? 3 : font === serif ? -size * 0.042 : 0,
        whiteSpace: "nowrap",
      }}
    >
      {children}
    </div>
  );
}

function Photo({ banner = false }) {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: "#020d0c", color: paper }}>
      <Img
        src={nib}
        style={{
          ...pos(0, banner ? -378 : 0),
          width: 1920,
          transform: "scale(" + (1.01 + 0.00042 * f) + ")",
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(90deg,#041818 1%,rgba(3,19,18,.88) 32%,transparent 76%)",
        }}
      />
      <Type x={110} y={banner ? 82 : 115} size={35} color={gold} font={mono}>
        PEER REVIEW / v0.1.3
      </Type>
      <Type x={95} y={banner ? 125 : 250} size={banner ? 237 : 244}>
        Veridex
      </Type>
      <Type x={114} y={banner ? 436 : 601} size={banner ? 58 : 67} font={sans}>
        Trace each claim to its evidence.
      </Type>
      {!banner && (
        <Type x={116} y={887} size={38} color={gold} font={mono} delay={15}>
          A FICTIONAL STUDY IN 30 SECONDS
        </Type>
      )}
    </AbsoluteFill>
  );
}

function Plate({ label, children, dark = false }) {
  const { durationInFrames } = useVideoConfig();
  const f = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{ background: dark ? ink : paper, color: dark ? paper : ink }}
    >
      <Type x={112} y={80} size={36} font={mono} color={dark ? gold : red}>
        {label}
      </Type>
      <Type x={1635} y={65} size={50} italic>
        Veridex
      </Type>
      <div
        style={{
          ...pos(112, 158),
          height: 2,
          width: 1696,
          background: "currentColor",
          opacity: 0.38,
        }}
      />
      {children}
      <div
        style={{
          ...pos(0, 1070),
          height: 10,
          width: (1920 * f) / (durationInFrames - 1),
          background: dark ? gold : red,
        }}
      />
    </AbsoluteFill>
  );
}

function Rates() {
  const f = useCurrentFrame();
  return (
    <Plate label="01   /   TABLE 1" dark>
      <Type x={107} y={213} size={107}>
        How can both rates be right?
      </Type>
      <svg width="650" height="570" style={pos(112, 397)}>
        {Array.from({ length: 100 }, (_, i) => {
          const p = rise(f, 4 + (i % 10) * 1.6 + Math.floor(i / 10), 15);
          return (
            <circle
              key={i}
              cx={33 + (i % 10) * 59}
              cy={28 + Math.floor(i / 10) * 55}
              r={19 * p}
              fill={i < 32 ? gold : i < 78 ? mint : "none"}
              stroke={i < 32 ? gold : i < 78 ? mint : paper}
              strokeWidth="3"
            />
          );
        })}
      </svg>
      <Type x={843} y={402} size={48} font={sans} color={mint}>
        Among 78 who completed the study
      </Type>
      <Type x={836} y={454} size={122} delay={9}>
        32 ÷ 78 ≈ 41%
      </Type>
      <Type x={843} y={671} size={48} font={sans} delay={39}>
        Among all 100 enrolled
      </Type>
      <Type x={836} y={728} size={122} delay={45}>
        32 ÷ 100 = 32%
      </Type>
      <Type x={842} y={921} size={49} color={gold} font={sans} delay={67}>
        Same 32 responders. Different groups.
      </Type>
    </Plate>
  );
}

function Review() {
  const f = useCurrentFrame();
  return (
    <Plate label="02   /   ABSTRACT">
      <Type x={100} y={236} size={102} italic>
        “The response rate was 41%.”
      </Type>
      <svg width="1740" height="110" style={pos(105, 349)}>
        <path
          d="M20 48 Q560 24 1250 45"
          fill="none"
          stroke={red}
          strokeWidth="7"
          pathLength="1"
          strokeDasharray="1"
          strokeDashoffset={1 - rise(f, 4, 26)}
        />
      </svg>
      <Type x={111} y={509} size={47} font={mono} color={red} delay={15}>
        REVIEWER’S NOTE
      </Type>
      <Type x={104} y={596} size={92} delay={20}>
        Name the group behind each rate.
      </Type>
      <Type x={110} y={790} size={58} font={sans} delay={34}>
        Lead with the primary result, 32 of 100 enrolled.
      </Type>
    </Plate>
  );
}

function Test() {
  const f = useCurrentFrame();
  const point = (t) => [840 + 193 * t, 355 - 313 * (1 + (t * t) / 50) ** -25.5];
  const curve = (a, b) =>
    Array.from({ length: 181 }, (_, i) =>
      point(a + ((b - a) * i) / 180).join(","),
    ).join(" ");
  return (
    <Plate label="03   /   TWO-SIDED TEST" dark>
      <Type x={106} y={207} size={99}>
        Does t(50) = 0.83 give p = .002?
      </Type>
      <svg width="1690" height="440" style={pos(112, 348)}>
        {[
          [-4, -0.83],
          [0.83, 4],
        ].map(([a, b]) => (
          <polygon
            key={a}
            points={
              point(a)[0] + ",355 " + curve(a, b) + " " + point(b)[0] + ",355"
            }
            fill={gold}
            opacity={rise(f, 12, 30)}
          />
        ))}
        <polyline
          points={curve(-4, 4)}
          fill="none"
          stroke={paper}
          strokeWidth="6"
        />
        <path d="M30 355 H1650" stroke={paper} strokeWidth="2" />
        {[-0.83, 0.83].map((t) => (
          <text
            key={t}
            x={point(t)[0]}
            y="415"
            fontSize="39"
            fontFamily={mono}
            textAnchor="middle"
            fill={gold}
          >
            {t}
          </text>
        ))}
      </svg>
      <Type x={107} y={810} size={80} color={gold} delay={18}>
        The two tails give p ≈ .41.
      </Type>
      <Type x={111} y={926} size={49} font={sans} delay={42}>
        Ask for the original output before changing either value.
      </Type>
    </Plate>
  );
}

function Trial() {
  const f = useCurrentFrame();
  return (
    <Plate label="04   /   COMPACT PACKAGE     +     SYNTHETIC REPLAY">
      <Type x={106} y={210} size={104}>
        24 short reviewer comments
      </Type>
      {[
        [9, "planted errors detected", 9],
        [0, "false alerts on controls", 9],
        [6, "requests left unscored", 6],
      ].map(([n, title, total], i) => (
        <React.Fragment key={title}>
          <Type
            x={112}
            y={405 + i * 144}
            size={88}
            color={i === 1 ? red : ink}
            delay={5 + i * 12}
          >
            {n} / {total}
          </Type>
          <Type x={403} y={434 + i * 144} size={54} font={sans}>
            {title}
          </Type>
          <svg width="665" height="90" style={pos(1180, 429 + i * 144)}>
            {Array.from({ length: total }, (_, j) => (
              <rect
                key={j}
                x={4 + j * 69}
                y="9"
                width="48"
                height="51"
                rx="5"
                stroke={i === 1 ? red : ink}
                strokeWidth="4"
                opacity={rise(f, 6 + i * 12 + j * 1.6)}
                fill={i === 1 ? "none" : i === 2 ? "#eeb15c" : ink}
              />
            ))}
          </svg>
        </React.Fragment>
      ))}
      <Type x={110} y={906} size={54} color={red} font={sans} delay={40}>
        Whole-paper accuracy and precision remain unknown.
      </Type>
    </Plate>
  );
}

function Film() {
  return (
    <AbsoluteFill>
      <Audio src={staticFile("score.wav")} />
      {[
        [0, 5, Photo],
        [5, 11, Rates],
        [11, 16, Review],
        [16, 23, Test],
        [23, 30, Trial],
      ].map(([start, end, Scene]) => (
        <Sequence
          key={start}
          name={Scene.name}
          from={start * 24}
          durationInFrames={(end - start) * 24}
        >
          <Scene />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
}
const Banner = () => <Photo banner />;
registerRoot(() => (
  <>
    <Composition
      id="Veridex"
      component={Film}
      durationInFrames={720}
      fps={24}
      width={1920}
      height={1080}
    />
    <Still id="Cover" component={Banner} width={1920} height={600} />
  </>
));
