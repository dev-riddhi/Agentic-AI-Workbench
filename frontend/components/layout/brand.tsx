/** A folded D crossed by a second strand. Shared by the wordmark and the 3D lid. */
export function Weave({ ink = "#eafff9", thread = "#54efc5" }: { ink?: string; thread?: string }) {
  return <g fill="none" strokeWidth="8" strokeLinejoin="round">
    <path stroke={ink} d="M13 31V12h17a20 20 0 0 1 0 40H13V41"/>
    <path className="loom-thread" stroke={thread} d="M9 41h8q5 0 8-5l5-8q3-5 8-5h13"/>
    <path stroke={ink} d="M33 12a20 20 0 0 1 15 11"/>
  </g>;
}

export function Brand({ compact = false }: { compact?: boolean }) {
  return <div className="loom-brand flex items-center gap-2.5 font-semibold text-[20px] tracking-[-.045em]">
    <svg width="36" height="36" viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#07383b"/>
      <Weave/>
    </svg>
    {compact ? <span className="sr-only">DeskLoom</span> : "DeskLoom"}
  </div>;
}
