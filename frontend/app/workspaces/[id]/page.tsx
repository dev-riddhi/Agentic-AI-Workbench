import { notFound } from "next/navigation";
import { TeamConsole } from "../team-console";

export default async function Workspace({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id)) notFound();
  return <TeamConsole key={id} id={id}/>;
}
