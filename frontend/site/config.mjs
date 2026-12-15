// The default matches the repository's GitHub Pages project path.
const address = process.env.DESKLOOM_PUBLIC_URL || "https://dev-riddhi.github.io/Agentic-AI-Workbench/";
const url = new URL(address);
if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash ||
    !/^\/(?:[a-zA-Z0-9_.-]+\/)*[a-zA-Z0-9_.-]*$/.test(url.pathname)) {
  throw new Error("DESKLOOM_PUBLIC_URL must be a public HTTPS site root without credentials, query or fragment");
}
export const basePath = url.pathname.replace(/\/$/, "");
export const site = url.origin + basePath + "/";
