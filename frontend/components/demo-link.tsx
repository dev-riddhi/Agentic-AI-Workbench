import { Play } from "lucide-react";

export function DemoLink() {
  // A new document applies the demo's own response policy and releases live streams.
  return (
    <a href="/demo" className="wb-button"><Play size={15}/>Try the demo</a>
  );
}
