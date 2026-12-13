import { useEffect, useState } from "react";
import { ChevronRight, FileText, Folder, FolderPlus, X } from "lucide-react";
import { drive, type DrivePage, type Entry } from "@/lib/api/drive";
import { accountError, type Selected } from "@/lib/api/account";
import { useToast } from "@/context/toast-context";

const limit = 6;
const fileId = (entry: Selected) => entry.ref.split("/").pop();

export function DrivePicker({ id, selected, change }: {
  id: string; selected: Selected[]; change: (entries: Selected[]) => void;
}) {
  const [path, setPath] = useState([{ id: "root", name: "My Drive" }]);
  const [cursors, setCursors] = useState<string[]>([]);
  const [listing, setListing] = useState<DrivePage>();
  const [error, setError] = useState("");
  const { toast } = useToast();
  const current = path[path.length - 1];
  const cursor = cursors.at(-1);

  useEffect(() => {
    const request = new AbortController();
    drive.files(id, current.id, cursor, request.signal)
      .then(value => { if (!request.signal.aborted) setListing(value); })
      .catch(err => { if (!request.signal.aborted) setError(accountError(err)); });
    return () => request.abort();
  }, [id, current.id, cursor]);

  function open(next: typeof path, pages: string[] = []) {
    setListing(undefined);
    setError("");
    setPath(next);
    setCursors(pages);
  }

  const files = listing?.entries.filter(entry => entry.kind !== "folder") ?? [];
  function addFolder() {
    const existing = selected.filter(item => !files.some(file => file.id === fileId(item)));
    if (existing.length + files.length > limit) {
      toast.warning("This folder exceeds the six-file limit. Choose individual files.");
      return;
    }
    change([...existing, ...files.map(file => ({ ref: current.id + "/" + file.id, name: file.name }))]);
  }

  function toggle(entry: Entry, checked: boolean) {
    change(checked ? selected.filter(item => fileId(item) !== entry.id) :
      [...selected, { ref: entry.id, name: entry.name }]);
  }

  return <div className="space-y-3">
    <div className="flex justify-between items-center gap-3">
      <h3 className="font-medium">Files and folders</h3>
      <span className="text-xs wb-muted">{selected.length} of {limit} selected</span>
    </div>
    <div className="rounded-xl border border-[var(--line)] overflow-hidden">
      <div className="flex gap-2 flex-wrap items-center justify-between px-4 py-3 bg-[var(--canvas)]">
        <nav aria-label="Drive location" className="flex flex-wrap items-center gap-1">
          {path.map((folder, i) => <span key={folder.id} className="flex gap-1 items-center min-w-0">
            {!!i && <ChevronRight className="wb-muted shrink-0" size={14}/>}
            {i === path.length - 1 ? <span className="font-medium">{folder.name}</span> :
              <button className="wb-link" onClick={() => open(path.slice(0, i + 1))}>{folder.name}</button>}
          </span>)}
        </nav>
        {current.id !== "root" && !!files.length && !cursor && !listing?.next_cursor &&
          <button className="wb-button" onClick={addFolder}><FolderPlus size={15}/>Add this folder</button>}
      </div>
      {!listing ? <p className="p-4 wb-muted" role="status">{error || "Loading files…"}</p> : <>
        <div className="max-h-56 overflow-auto">
          {!listing.entries.length && <p className="p-4 wb-muted">No supported files on this page.</p>}
          {listing.entries.map(entry => {
            const checked = selected.some(item => fileId(item) === entry.id);
            const row = "flex items-center gap-3 w-full text-left px-4 py-3 border-t border-[var(--line)]";
            return entry.kind === "folder" ?
              <button key={entry.id} className={row + " hover:bg-[var(--canvas)]"} onClick={() => open([...path, entry])}>
                <Folder size={17} className="shrink-0 text-[var(--accent)]"/>{entry.name}
                <ChevronRight size={15} className="ml-auto wb-muted shrink-0"/>
              </button> :
              <label key={entry.id} className={row + " cursor-pointer has-checked:bg-[var(--tint)]"}>
                <input type="checkbox" className="size-4 shrink-0 accent-teal-700" checked={checked}
                  disabled={!checked && selected.length >= limit} onChange={() => toggle(entry, checked)}/>
                <FileText size={16} className="wb-muted shrink-0"/>{entry.name}
                <span className="wb-muted ml-auto text-xs shrink-0">{entry.kind === "doc" ? "Google Docs" : "Text"}</span>
              </label>;
          })}
        </div>
        {(!!cursor || !!listing.next_cursor) && <div className="flex items-center justify-between p-3 border-t border-[var(--line)]">
          <button className="wb-button" disabled={!cursor} onClick={() => open(path, cursors.slice(0, -1))}>Previous</button>
          <button className="wb-button" disabled={!listing.next_cursor} onClick={() => open(path, [...cursors, listing.next_cursor!])}>Next</button>
        </div>}
        {listing.skipped && <p className="wb-muted px-4 pb-3 text-xs">Some results were unavailable or too large.</p>}
      </>}
    </div>
    {!!selected.length && <div className="flex flex-wrap gap-2">
      {selected.map(item => <button className="wb-button text-xs max-w-full" key={item.ref}
        aria-label={`Remove ${item.name ?? "unavailable file"}`} onClick={() => change(selected.filter(other => other !== item))}>
        {item.ref.includes("/") && <Folder size={14} className="shrink-0"/>}
        <span className="truncate">{item.name ?? "Unavailable file"}</span><X size={14} className="shrink-0"/>
      </button>)}
    </div>}
  </div>;
}
