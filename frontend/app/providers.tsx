"use client";

import * as React from "react";
import { useSelectedLayoutSegment } from "next/navigation";
import { AuthProvider } from "@/context/auth-context";
import { ToastProvider } from "@/context/toast-context";
import { NotificationProvider } from "@/context/notification-context";
import { NavigationShell } from "@/components/layout/navigation-shell";
import { ThemeProvider as NextThemesProvider } from "next-themes";

export function Providers({ children }: { children: React.ReactNode }) {
  // Only the public demo lives in this segment. Never initialize a real session there.
  const demo = useSelectedLayoutSegment() === "demo";
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="system"
      enableSystem={true}
      disableTransitionOnChange={false}
    >
      {demo ? children : (
        <AuthProvider>
          <ToastProvider>
            <NotificationProvider>
              <NavigationShell>{children}</NavigationShell>
            </NotificationProvider>
          </ToastProvider>
        </AuthProvider>
      )}
    </NextThemesProvider>
  );
}
