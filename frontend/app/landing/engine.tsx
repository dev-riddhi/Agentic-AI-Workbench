"use client";

import { useEffect, useRef, useState } from "react";
import { Layers, Pause, Play } from "lucide-react";
import styles from "./site.module.css";

// Orthographic projection of a rounded square plate rotated about its vertical axis.
// Split the perimeter at the two tangent points to draw only the visible edge.
function project(yaw: number, slope: number, radius = 36, half = 173, depth = 32) {
  const a = Math.cos(yaw), b = Math.sin(yaw);
  const height = depth * Math.sqrt(1 - slope ** 2);
  const flat = half - radius;
  const points: string[] = [];
  for (let i = 0; i < 3; i++) {
    const start = [Math.PI - yaw, Math.PI / 2, 0][i];
    const end = [Math.PI / 2, 0, -yaw][i];
    for (let j = 0; j <= 10; j++) {
      const angle = start + (end - start) * j / 10;
      const x = (i === 0 ? -flat : flat) + radius * Math.cos(angle);
      const z = (i === 2 ? -flat : flat) + radius * Math.sin(angle);
      points.push(`${(a*x - b*z).toFixed(2)},${((b*x + a*z)*slope).toFixed(2)}`);
    }
  }
  const edge = "M" + points.join("L");
  const bottom = [...points].reverse().map(p => {
    const [x,y] = p.split(",");
    return x + "," + (Number(y) + height).toFixed(2);
  });
  return {
    face: `matrix(${a} ${b*slope} ${-b} ${a*slope} 0 0)`,
    front: `matrix(${a} ${b*slope} 0 ${height/depth} ${-b*half} ${a*slope*half})`,
    right: `matrix(${b} ${-a*slope} 0 ${height/depth} ${a*half} ${b*slope*half})`,
    edge, side: edge + "L" + bottom.join("L") + "Z",
  };
}

const materials = [
  ["graphite", "#375258", "#0e272c", "#39565c", "#071c20", "#284248"],
  ["aqua", "#00b6ac", "#0b837d", "#76fff3", "#00ae9e", "#58efde"],
  ["porcelain", "#eff5f5", "#bdcaca", "#fff", "#97aaae", "#dbe8e8"],
];

function Finishes() {
  return <defs>
    {materials.map(([id, left, front, glint, right, end]) =>
      <linearGradient key={id} id={id}>
        <stop stopColor={left}/><stop offset=".04" stopColor={glint}/>
        <stop offset=".12" stopColor={left}/><stop offset=".49" stopColor={front}/>
        <stop offset=".55" stopColor={glint}/><stop offset=".63" stopColor={right}/>
        <stop offset=".93" stopColor={end}/><stop offset=".98" stopColor={glint}/>
        <stop offset="1" stopColor={front}/>
      </linearGradient>)}
    <linearGradient id="enamel" x1=".1" y1="0" x2=".9" y2="1">
      <stop stopColor="#e3eeef"/><stop offset=".5" stopColor="white"/><stop offset="1" stopColor="#e8eeeb"/>
    </linearGradient>
    <linearGradient id="ink" x2="1" y2="1">
      <stop stopColor="#1eb8a5"/><stop offset=".65" stopColor="#006964"/><stop offset="1" stopColor="#04494b"/>
    </linearGradient>
    <radialGradient id="circuit">
      <stop stopColor="#064740"/><stop offset=".7" stopColor="#00a799"/><stop offset="1" stopColor="#6fffe9"/>
    </radialGradient>
    <radialGradient id="shade">
      <stop stopColor="#032528" stopOpacity=".55"/><stop offset="1" stopColor="#032528" stopOpacity="0"/>
    </radialGradient>
    <pattern id="knurl" width="6" height="32" patternUnits="userSpaceOnUse">
      <rect width="3" y="7" height="18" rx="1.5" fill="#021518"/>
      <path d="M3 9V24" stroke="#5b777a" strokeWidth=".8"/>
    </pattern>
    <pattern id="ruler" width="10" height="12" patternUnits="userSpaceOnUse">
      <path d="M1 0V11 M6 0V6" stroke="#fff" strokeWidth="1.25"/>
    </pattern>
    <pattern id="PCB" width="40" height="40" patternUnits="userSpaceOnUse">
      <path d="M0 0H40V40M0 20H20V40" fill="none" stroke="#cefff6" strokeWidth=".9" opacity=".55"/>
      <circle r="3" cx="20" cy="20" fill="#cffffc"/>
    </pattern>
  </defs>;
}

function Surface({ index }: { index: number }) {
  return <>
    <rect x="-173" y="-173" width="346" height="346" rx="36"
      stroke={index === 0 ? "#668789" : "#fff"} strokeWidth="2"
      fill={["#143b3c", "url(#circuit)", "url(#enamel)"][index]}/>
    <rect x="-164" y="-164" width="328" height="328" rx="29"
      fill={index === 2 ? "none" : "url(#PCB)"} stroke={index === 2 ? "#c6d5d4" : "#79fff3"}/>
    {index === 2 ? <>
      <g fill="url(#ink)" transform="rotate(-90)">
        <rect x="-54" y="-54" width="108" height="108" rx="12"/>
        <path d="M-77 -40v100q0 17 17 17H40M-99 -15v94q0 20 20 20H15"
          fill="none" stroke="#00625e" strokeWidth="10" strokeLinecap="round"/>
      </g>
      <path d="M-42 -40H40V42" stroke="#5edccc" strokeWidth="2" opacity=".65" fill="none"/>
      <path d="M-142 -92v-47h47M142 92v47H95" fill="none" stroke="#abbab9" strokeWidth="2"/>
    </> : <rect x="-153" y="-153" width="306" height="306" rx="24" fill="url(#shade)"/>}
    {[0,90,180,270].map(deg => <g key={deg} transform={`rotate(${deg}) translate(130 130)`}>
      <circle r="7" fill={index === 2 ? "#92aaa9" : "#edb470"} stroke="white" strokeWidth="2"/>
      <circle r="5" fill={index === 2 ? "#e1e9e8" : "#8a5209"}/>
      <path d="M-3 0h6" stroke="#587173" strokeWidth="1.5"/>
    </g>)}
  </>;
}

function Ports({ index }: { index: number }) {
  if (index === 1) return <>
    <rect x="-136" width="272" y="11" height="12" fill="url(#ruler)" opacity=".6"/>
    <path d="M-135 6H135" stroke="#bffff7" strokeWidth="2"/>
  </>;
  if (index === 2) return <>
    <text x="-128" y="21" fontSize="15" fontWeight="650" letterSpacing=".4" fill="#20393a">Workbench</text>
    <rect x="78" y="12" width="54" height="9" rx="4" fill="#1b3135"/>
    <rect x="81" y="14" width="31" height="5" rx="2" fill="#68ffe6"/>
  </>;
  return <>
    <rect x="-136" width="170" height="32" fill="url(#knurl)"/>
    {[65,85,105].map(x => <circle key={x} cx={x} cy="16" r="4" stroke="#112528" fill={x === 105 ? "#f7ae52" : "#69f9d8"}/>)}
  </>;
}

const surfaces = materials.map(([id], index) => <Surface key={id} index={index}/>);
const ports = materials.map(([id], index) => <Ports key={id} index={index}/>);
const initial = { yaw: .68, slope: .51, gap: 114, lift: 0 };

function Stack({ yaw, slope, gap, lift }: typeof initial) {
  const { face, side, edge, front, right } = project(yaw, slope);
  return <g transform={`translate(330 ${281 + lift})`}>
    {materials.map(([id], index) => <g key={id} transform={`translate(0 ${(1-index)*gap})`}>
      <path d={edge} transform="translate(0 29)" stroke="#0a2b2e" opacity=".32" strokeWidth="4" fill="none"/>
      <path d={side} fill={`url(#${id})`}/>
      <path d={edge} transform="translate(0 25)" stroke={index === 1 ? "#affff1" : "#001f24"} opacity=".35" strokeWidth="1.4" fill="none"/>
      <g transform={front}>{ports[index]}</g>
      <g transform={right}>
        {index === 1 ? ports[index] : <rect x="-132" width={index === 2 ? 145 : 266} height="32" fill="url(#knurl)"/>}
        {index === 2 && <text x="58" y="19" fontFamily="monospace" fontSize="11" fill="#243c40">WB / 01</text>}
      </g>
      <g transform={face}>{surfaces[index]}</g>
      {index < 2 && [-126,126].map(x => <g key={x} transform={face}>
        <path d={`M${x} -130V130`} stroke="#94fff2" strokeWidth="3" strokeDasharray="9 10"/>
      </g>)}
    </g>)}
  </g>;
}

export function Engine() {
  const box = useRef<HTMLDivElement>(null);
  const aim = useRef({ x: 0, y: 0 });
  const [pose, setPose] = useState(initial);
  const [compact, setCompact] = useState(false);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    const preference = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setPaused(preference.matches);
    sync();
    preference.addEventListener("change", sync);
    return () => preference.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    if (paused || !box.current) return;
    let task = 0;
    let last = 0;
    function draw(now: number) {
      if (now - last >= 32) {
        last = now;
        const t = now / 1000;
        const { x, y } = aim.current;
        setPose(p => ({
          yaw: p.yaw + (.68 + .105*Math.sin(t*.76) + x*.32 - p.yaw)*.1,
          slope: p.slope + (.51 + y*.09 - p.slope)*.1,
          gap: p.gap + ((compact ? 36 : 114 + 9*Math.sin(t*1.4)) - p.gap)*.12,
          lift: 6*Math.sin(t*1.4),
        }));
      }
      task = requestAnimationFrame(draw);
    }
    const observer = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(task);
      if (entry.isIntersecting) task = requestAnimationFrame(draw);
    });
    observer.observe(box.current);
    return () => { observer.disconnect(); cancelAnimationFrame(task); };
  }, [compact, paused]);

  return <div className={styles.engine} ref={box}>
    <svg viewBox="0 0 660 580" role="img" aria-label="A three-dimensional Workbench stack with a circuit board between two machined plates"
      onPointerMove={event => {
        const rect = event.currentTarget.getBoundingClientRect();
        aim.current = { x: (event.clientX - rect.left)/rect.width*2 - 1, y: (event.clientY - rect.top)/rect.height*2 - 1 };
      }}
      onPointerLeave={() => { aim.current = { x: 0, y: 0 }; }}>
      <Finishes/>
      <ellipse cx="330" cy={395 + pose.gap} rx="275" ry="68" fill="url(#shade)" opacity=".55"/>
      <g fill="none" stroke="#529b94" strokeWidth="1" opacity=".55">
        <path d="M26 315 330 145 634 315 330 485Z" strokeDasharray="3 6"/>
        <path d="M45 225V118H160 M500 470H615V364 M16 301v28m-14-14h28 M644 301v28m-14-14h28"/>
        <circle cx="45" cy="118" r="5" fill="#007c72"/>
        <circle cx="615" cy="470" r="5" fill="#007c72"/>
      </g>
      <Stack {...pose}/>
    </svg>
    <div className={styles.controls}>
      <button onClick={() => {
        if (paused) setPose(p => ({ ...p, gap: compact ? 114 : 36 }));
        setCompact(!compact);
      }}><Layers size={16}/>{compact ? "Expand layers" : "Stack layers"}</button>
      <button aria-label={paused ? "Play motion" : "Pause motion"} onClick={() => setPaused(!paused)}>
        {paused ? <Play size={15}/> : <Pause size={15}/>}
      </button>
    </div>
  </div>;
}
