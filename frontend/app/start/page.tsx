"use client";

import { redirect } from "next/navigation";
import { useAuth } from "@/context/auth-context";

export default function StartPage() {
  const { isAuthenticated, isReady } = useAuth();
  if (!isReady) return null;

  // Finish gateway routing before the form takes over post-login navigation.
  redirect(isAuthenticated ? "/agents" : "/login");
}
