"use client";

import Image from "next/image";
import { useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Expand, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";
import s from "./walkthrough.module.css";

const steps = [
  ["agents", "Agents", "Start with your day", "See which agents are scheduled, when they last ran and what needs attention. Choose New agent to build a morning briefing.", 94, 13],
  ["create", "Instructions", "Give it a specific job", "Ask for today’s meetings and open pull requests. Tell the agent to include references and flag missing sources.", 48, 70],
  ["schedule", "Schedule", "Make it a routine", "Set the schedule in UTC and check the next run in your time zone. Keep the API, scheduler and model running for scheduled work.", 55, 87],
  ["connections", "Calendar", "Choose one calendar", "Grant read access to Team meetings. Leave Design studio and Release dates unchecked to keep them out of the briefing.", 39, 69],
  ["permission", "GitHub", "Review the combination", "Select a repository, then confirm that this agent can use Calendar and GitHub together. One provider alone cannot grant that permission.", 46, 79],
  ["briefing", "Briefing", "Check the result", "Try the built-in preview with fictional events and pull requests. Check the model’s citations against the original entries.", 77, 50],
  ["research", "Research", "Find the relevant line", "For a separate research task, search selected documents. The result shows where the approval deadline appears in the travel policy.", 61, 57],
  ["team", "Teams", "Share the instructions", "Create a team agent and choose who can run or edit it. Personal documents and connected accounts stay in your own workspace.", 67, 41],
] as const;

export function Walkthrough({ root }: { root: string }) {
  const [index, setIndex] = useState(0);
  const [zoom, setZoom] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [file, label, title, body, x, y] = steps[index];
  const last = index === steps.length - 1;
  function go(next: number) {
    setZoom(false);
    setIndex((next + steps.length) % steps.length);
  }

  const picture = <div className={s.screen}
    onTouchStart={event => {
      const point = event.touches[0];
      start.current = event.touches.length === 1 ? { x: point.clientX, y: point.clientY } : null;
    }}
    onTouchEnd={event => {
      if (!start.current) return;
      const point = event.changedTouches[0];
      const dx = point.clientX - start.current.x;
      if (Math.abs(dx) > 56 && Math.abs(dx) > 2 * Math.abs(point.clientY - start.current.y)) go(index + (dx < 0 ? 1 : -1));
      start.current = null;
    }}>
    <Image key={file} src={`${root}tour/${file}.webp`} alt={`DeskLoom ${label} screen with fictional workspace data`}
      unoptimized width={1366} height={900} style={{ transformOrigin: `${x}% ${y}%` }}
      className={zoom ? s.zoom : ""}/>
    <button className={s.spot} aria-label={zoom ? "Zoom out" : "Zoom in on " + label}
      style={{ left: (index === 0 ? 80 : x) + "%", top: y + "%" }} onClick={() => setZoom(!zoom)}>
      {zoom ? <ZoomOut size={20}/> : <ZoomIn size={20}/>}
    </button>
  </div>;

  const navigation = <div className={s.arrows}>
    <button aria-label="Previous screen" onClick={() => go(index - 1)}><ArrowLeft size={18}/></button>
    <button onClick={() => go(index + 1)}>{last ? <>Replay tour <RotateCcw size={16}/></> : <>Next screen <ArrowRight size={17}/></>}</button>
  </div>;

  return <div className={s.tour}>
    <div role="group" aria-label="Workspace screens">
      {steps.map(([id, name], i) => <button key={id} aria-pressed={index === i} onClick={() => go(i)}>{name}</button>)}
    </div>
    <div className={s.layout}>
      <div>
        {picture}
        <div className={s.bar}>
          <span>Real interface · Sample data</span>
          <button onClick={() => dialog.current?.showModal()}><Expand size={16}/>Full screen</button>
        </div>
      </div>
      <div className={s.notes}>
        <div aria-live="polite">
          <small>0{index + 1} / 0{steps.length}</small>
          <h3>{title}</h3>
          <p>{body}</p>
        </div>
        {navigation}
      </div>
    </div>
    <dialog ref={dialog} className={s.dialog} aria-label="Full screen tour"
      onKeyDown={event => {
        if (event.key === "ArrowRight") go(index + 1);
        if (event.key === "ArrowLeft") go(index - 1);
      }}>
      <div className={s.bar}>
        <strong aria-live="polite">{title}</strong>
        <button onClick={() => dialog.current?.close()}><X size={18}/>Close</button>
      </div>
      {picture}
      <div className={s.bar}>{navigation}</div>
    </dialog>
  </div>;
}
