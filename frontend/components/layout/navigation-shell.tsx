"use client";

import React, { useState, useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/auth-context";
import { Brand } from "./brand";
import { Sidebar } from "./sidebar";
import { RuntimeProvider } from "@/context/runtime-context";
import { Header } from "./header";
import LoginPage from "@/app/auth/login/page";

const KNOWN_PROTECTED_PREFIXES = [
  "/welcome",
  "/workspaces",
  "/agents",
  "/runs",
  "/outputs",
  "/connections",
  "/automation",
  "/documents",
  "/models",
  "/chat",
  "/runtime",
  "/operations",
  "/settings",
];

export function NavigationShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const menu = useRef<HTMLDialogElement>(null);
  const [compact, setCompact] = useState(() =>
    typeof window !== "undefined" && localStorage.getItem("sidebar_compact") === "true"
  );
  useEffect(() => {
    const desktop = matchMedia("(min-width: 64rem)");
    const close = () => { if (desktop.matches) menu.current?.close(); };
    desktop.addEventListener("change", close);
    return () => desktop.removeEventListener("change", close);
  }, []);
  const { user, isAuthenticated, isReady } = useAuth();
  const [isTokenRefreshing, setIsTokenRefreshing] = useState(false);

  // Listen for transparent refresh token rotation events
  useEffect(() => {
    const handleRefresh = (e: Event) => {
      const customEvent = e as CustomEvent<boolean>;
      setIsTokenRefreshing(Boolean(customEvent.detail));
    };

    window.addEventListener("auth:token-refreshing", handleRefresh);
    return () => {
      window.removeEventListener("auth:token-refreshing", handleRefresh);
    };
  }, []);

  const isAuthPage =
    pathname === "/start" ||
    pathname === "/login" ||
    pathname.startsWith("/auth/");

  const isProtected = KNOWN_PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );

  // Initial SSR mount & token resolution
  if (!isReady) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
        <div role="status" aria-label="Opening DeskLoom" className="loom-working"><Brand compact/></div>
      </div>
    );
  }

  // Top Token Refreshing Feedback Bar
  const tokenRefreshBar = isTokenRefreshing ? (
    <div className="fixed top-0 left-0 right-0 z-50 h-0.5 bg-gradient-to-r from-cyan-400 via-emerald-400 to-indigo-400 shadow-[0_0_12px_rgba(6,182,212,0.8)] animate-pulse" />
  ) : null;

  // If on login/auth page
  if (isAuthPage) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
        {tokenRefreshBar}
        {children}
      </div>
    );
  }

  // If unauthenticated trying to access protected workspace
  if (!isAuthenticated && isProtected) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
        {tokenRefreshBar}
        <LoginPage />
      </div>
    );
  }

  // If unmapped route (e.g. 404 page)
  if (!isProtected) {
    return (
      <div className="min-h-screen bg-zinc-50 text-zinc-900 dark:bg-[#050508] dark:text-zinc-100">
        {tokenRefreshBar}
        {children}
      </div>
    );
  }

  const restricted = !user?.is_admin && ["/models", "/runtime", "/operations"].some(path => pathname === path || pathname.startsWith(path + "/"));
  const isChatPage = pathname === "/chat";

  return (
    <RuntimeProvider>
      <div className="flex h-dvh overflow-hidden bg-[var(--canvas)]">
        {tokenRefreshBar}
        <a href="#workspace" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-white focus:p-3 focus:text-black">Skip to content</a>
        <aside className={compact ? "wb-sidebar w-19" : "wb-sidebar w-60"}>
          <Sidebar compact={compact} toggle={() => {
            setCompact(!compact);
            localStorage.setItem("sidebar_compact", String(!compact));
          }}/>
        </aside>
        <dialog ref={menu} aria-label="Navigation" className="fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-72 max-w-[90vw] text-inherit backdrop:bg-black/40"
          onClick={event => { if (event.target === menu.current) menu.current?.close(); }}>
          <Sidebar close={() => menu.current?.close()}/>
        </dialog>
        <div className="min-w-0 flex-1 flex flex-col">
          <Header open={() => menu.current?.showModal()}/>
          <main id="workspace" tabIndex={-1} key={pathname}
            className={isChatPage ? "flex min-h-0 flex-1 flex-col overflow-hidden" : "min-h-0 flex-1 overflow-auto"}>
            <div className={isChatPage ? "flex min-h-0 flex-1 flex-col" : "mx-auto max-w-[1480px] p-4 sm:p-6 lg:p-8"}>
              {restricted ? <p>Ask an administrator to manage models and runtime settings.</p> : children}
            </div>
          </main>
        </div>
      </div>
    </RuntimeProvider>
  );
}
