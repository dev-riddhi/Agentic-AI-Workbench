export function Brand({ compact = false }: { compact?: boolean }) {
  return <div className="flex items-center gap-2.5 font-semibold tracking-tight text-[19px]">
    <svg width="34" height="34" viewBox="0 0 36 36" aria-hidden="true">
      <rect width="36" height="36" rx="10" fill="#073e46" />
      <path d="m6 13 12-7 12 7-12 7z" fill="#68efe1"/>
      <path d="m6 18 12 7 12-7m-24 5 12 7 12-7" fill="none" stroke="#eefeff" strokeWidth="2.5" strokeLinejoin="round"/>
    </svg>
    {!compact && "Workbench"}
  </div>;
}
