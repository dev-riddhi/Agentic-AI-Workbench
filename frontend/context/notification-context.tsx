"use client";

import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useRef,
  useMemo,
} from "react";
import { apiClient } from "@/lib/api/client";
import { useAuth } from "./auth-context";
import { useToast, ToastType } from "./toast-context";

export interface SystemNotificationItem {
  id: string;
  title: string;
  message: string;
  type: ToastType;
  timestamp: string;
  read?: boolean;
  metadata?: Record<string, unknown>;
}

interface NotificationContextType {
  notifications: SystemNotificationItem[];
  unreadCount: number;
  isConnected: boolean;
  markAllAsRead: () => void;
  markAsRead: (id: string) => void;
  clearNotifications: () => Promise<void>;
  sendNotification: (
    message: string,
    title?: string,
    type?: ToastType
  ) => Promise<SystemNotificationItem | null>;
}

const NotificationContext = createContext<NotificationContextType | undefined>(undefined);

export function NotificationProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  return (
    <AccountNotifications key={user?.id ?? "signed-out"} signedIn={!!user}>
      {children}
    </AccountNotifications>
  );
}

function AccountNotifications({ children, signedIn }: { children: React.ReactNode; signedIn: boolean }) {
  const { showToast } = useToast();
  const [notifications, setNotifications] = useState<SystemNotificationItem[]>([]);
  const [isConnected, setIsConnected] = useState(false);
  const seen = useRef(new Set<string>());

  const receive = useCallback((item: SystemNotificationItem) => {
    if (!item.id || seen.current.has(item.id)) return;
    seen.current.add(item.id);
    setNotifications(previous => [item, ...previous].slice(0, 50));
    showToast(item.message, item.type, item.title);
  }, [showToast]);

  useEffect(() => {
    if (!signedIn) return;
    const controller = new AbortController();
    const { signal } = controller;
    let retry: ReturnType<typeof setTimeout>;

    async function connect() {
      try {
        const { data } = await apiClient.get<ReadableStream<Uint8Array>>("/notifications/stream", {
          adapter: "fetch", responseType: "stream", timeout: 0, signal,
        });
        const reader = data.getReader();
        const decoder = new TextDecoder();
        try {
          // Subscribe first so a notification arriving during the snapshot stays queued.
          const snapshot = await apiClient.get<SystemNotificationItem[]>("/notifications", { signal });
          if (signal.aborted) return;
          seen.current = new Set(snapshot.data.map(item => item.id));
          setNotifications(snapshot.data);
          setIsConnected(true);
          let buffer = "";
          while (!signal.aborted) {
            const { value, done } = await reader.read();
            if (done || signal.aborted) break;
            const lines = (buffer + decoder.decode(value, { stream: true })).split("\n");
            buffer = lines.pop() ?? "";
            for (const line of lines) {
              if (line.startsWith("data: ")) receive(JSON.parse(line.slice(6)));
            }
          }
        } finally {
          await reader.cancel();
        }
      } catch {
        // Reconnect with the current credentials after a network interruption.
      } finally {
        if (!signal.aborted) {
          setIsConnected(false);
          retry = setTimeout(connect, 3000);
        }
      }
    }

    void connect();
    return () => {
      controller.abort();
      clearTimeout(retry);
    };
  }, [signedIn, receive]);

  const unreadCount = notifications.filter(item => !item.read).length;
  const markAllAsRead = useCallback(async () => {
    try {
      await apiClient.post("/notifications/mark-all-read");
      setNotifications(items => items.map(item => ({ ...item, read: true })));
    } catch {
      showToast("Could not mark notifications as read", "error");
    }
  }, [showToast]);

  const markAsRead = useCallback(async (id: string) => {
    try {
      await apiClient.patch("/notifications/" + id + "/read");
      setNotifications(items => items.map(item => item.id === id ? { ...item, read: true } : item));
    } catch {
      showToast("Could not mark notification as read", "error");
    }
  }, [showToast]);

  const clearNotifications = useCallback(async () => {
    try {
      await apiClient.delete("/notifications");
      setNotifications([]);
    } catch {
      showToast("Could not clear notifications", "error");
    }
  }, [showToast]);

  const sendNotification = useCallback(async (message: string, title?: string, type?: ToastType) => {
    try {
      const { data } = await apiClient.post<SystemNotificationItem>("/notifications", { message, title, type });
      receive(data);
      return data;
    } catch {
      showToast("Could not send notification", "error");
      return null;
    }
  }, [receive, showToast]);

  const value = useMemo(
    () => ({
      notifications,
      unreadCount,
      isConnected,
      markAllAsRead,
      markAsRead,
      clearNotifications,
      sendNotification,
    }),
    [
      notifications,
      unreadCount,
      isConnected,
      markAllAsRead,
      markAsRead,
      clearNotifications,
      sendNotification,
    ]
  );

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  const context = useContext(NotificationContext);
  if (!context) {
    throw new Error("useNotifications must be used within a NotificationProvider");
  }
  return context;
}
