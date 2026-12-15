"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/auth-context";
import LoginPage from "../auth/login/page";

export default function StartPage() {
  const { isAuthenticated, isReady } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isReady && isAuthenticated) {
      router.replace("/agents");
    }
  }, [isAuthenticated, isReady, router]);

  if (!isReady || isAuthenticated) return null;

  return <LoginPage />;
}
