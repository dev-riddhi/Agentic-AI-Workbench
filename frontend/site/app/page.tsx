import Home, { metadata } from "../../app/page";

export { metadata };

const site = process.env.DESKLOOM_STATIC_SITE!;
const project = {
  "@context": "https://schema.org",
  "@type": "SoftwareSourceCode",
  name: "DeskLoom",
  description: metadata.description,
  url: site,
  image: site + "deskloom.png",
  codeRepository: "https://github.com/dev-riddhi/Agentic-AI-Workbench",
  programmingLanguage: ["Python", "TypeScript"],
};

export default function PublicHome() {
  return <>
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(project).replace(/</g, "\\u003c") }}/>
    <Home/>
  </>;
}
