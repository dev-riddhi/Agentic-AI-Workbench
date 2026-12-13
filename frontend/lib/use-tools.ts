import { useEffect, useState } from "react";
import { agentsApi } from "./api/agents";
import { TOOL_CATEGORIES, WORKBENCH_TOOLS } from "./constants/tools";

export function useTools() {
  const [names, setNames] = useState<Set<string>>();
  useEffect(() => {
    let active = true;
    agentsApi.getTools().then(items => {
      if (active) setNames(new Set(items.map(item => item.name)));
    }).catch(() => { if (active) setNames(new Set()); });
    return () => { active = false; };
  }, []);
  const tools = WORKBENCH_TOOLS.filter(tool => names?.has(tool.name));
  const categories = TOOL_CATEGORIES.map(category => ({
    ...category, tools: tools.filter(tool => tool.category === category.id),
  })).filter(category => category.tools.length);
  return { tools, categories, loadingTools: !names };
}
