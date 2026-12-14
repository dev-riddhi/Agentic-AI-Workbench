import { useId, useState } from "react";
import { Eye, EyeOff } from "lucide-react";

export function PasswordField({ name, label, current = false }: { name: string; label: string; current?: boolean }) {
  const [visible, setVisible] = useState(false);
  const id = useId();
  return <div className="space-y-2">
    <label htmlFor={id} className="block font-medium">{label}</label>
    <div className="relative">
      <input id={id} name={name} required autoComplete={current ? "current-password" : "new-password"}
        type={visible ? "text" : "password"} minLength={current ? undefined : 15} maxLength={1024}
        className="wb-input h-12 pr-12" aria-describedby={current ? undefined : id + "-hint"}/>
      <button type="button" onClick={() => setVisible(v => !v)}
        aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
        className="wb-icon absolute top-1 right-1">{visible ? <EyeOff size={17}/> : <Eye size={17}/>}</button>
    </div>
    {!current && <p id={id + "-hint"} className="wb-muted text-xs">Use a unique passphrase of at least 15 characters.</p>}
  </div>;
}
