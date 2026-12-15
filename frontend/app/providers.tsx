"use client";

import * as React from "react";
import { useSelectedLayoutSegment } from "next/navigation";
import { AuthProvider } from "@/context/auth-context";
import { ToastProvider } from "@/context/toast-context";
import { NotificationProvider } from "@/context/notification-context";
import { NavigationShell } from "@/components/layout/navigation-shell";
import { ThemeProvider as NextThemesProvider } from "next-themes";

export function Providers({ children }: { children: React.ReactNode }) {
  // The public homepage and sample workspace work even without the API.
  const segment = useSelectedLayoutSegment();
  const publicPage = segment === null || segment === "demo";
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="system"
      enableSystem={true}
      disableTransitionOnChange={false}
    >
      {publicPage ? children : (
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
