"use client";

import { useRef, useState } from "react";
import { CirclePlay, X } from "lucide-react";
import s from "./walkthrough.module.css";

export function Film({ root }: { root: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [loaded, setLoaded] = useState(false);

  return <>
    <button className={s.watch} onClick={() => {
      setLoaded(true);
      dialog.current?.showModal();
    }}><CirclePlay size={20}/>Watch walkthrough</button>
    <dialog className={s.film} ref={dialog} aria-label="DeskLoom walkthrough" onClose={() => setLoaded(false)}>
      <div className={s.bar}>
        <strong>Inside DeskLoom</strong>
        <button onClick={() => dialog.current?.close()}><X size={18}/>Close video</button>
      </div>
      {loaded && <video controls autoPlay muted playsInline preload="metadata" width={1366} height={900}
        aria-label="Screen recording of the sample workspace" poster={root + "tour/agents.webp"}>
        <source src={root + "tour/deskloom.mp4"} type="video/mp4"/>
        <track default kind="captions" srcLang="en" label="English" src={root + "tour/deskloom.vtt"}/>
      </video>}
      <p>Silent screen recording with sample data and simulated services.{" "}
        <a href={root + "tour/deskloom.mp4"} download="DeskLoom.mp4">Download MP4 (2 MB)</a>
      </p>
      <details>
        <summary>Read the walkthrough</summary>
        <p>Open Agents and create a morning briefing. Ask for sources, then set a daily schedule in UTC.
          Select a calendar and a GitHub repository and confirm the combined access.
          Compare the preview with the sample events and pull requests.</p>
        <p>For research, find the approval deadline in the travel policy. In Workspaces, create a shared launch editor.
          Finally, try the browser demo, run a sample agent and review the draft. Approval sends nothing.</p>
      </details>
    </dialog>
  </>;
}
