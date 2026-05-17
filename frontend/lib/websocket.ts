// lib/websocket.ts — WebSocket hook for real-time document status

"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";
const RECONNECT_DELAY_MS = 3000;
const MAX_RECONNECTS = 10;

export type WsStatus = "connecting" | "connected" | "disconnected" | "error";

export interface DocumentStatusEvent {
  type: "analysis_complete" | "analysis_failed" | "heartbeat" | string;
  document_id: string;
  status?: string;
  clause_count?: number;
  overall_risk_score?: number;
  error?: string;
}

export interface UseDocumentStatusReturn {
  wsStatus: WsStatus;
  lastEvent: DocumentStatusEvent | null;
  isComplete: boolean;
  isFailed: boolean;
}

function getToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("lexguard_token") ?? "";
}

/**
 * Hook that opens an authenticated WebSocket to /ws/{documentId}
 * and exposes the latest event. Auto-reconnects up to MAX_RECONNECTS times.
 */
export function useDocumentStatus(
  documentId: string | null
): UseDocumentStatusReturn {
  const [wsStatus, setWsStatus] = useState<WsStatus>("disconnected");
  const [lastEvent, setLastEvent] = useState<DocumentStatusEvent | null>(null);
  const [isComplete, setIsComplete] = useState(false);
  const [isFailed, setIsFailed] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectsRef = useRef(0);
  const unmountedRef = useRef(false);

  const connect = useCallback(() => {
    if (!documentId || unmountedRef.current) return;

    const token = getToken();
    const url = `${WS_BASE}/ws/${documentId}${token ? `?token=${token}` : ""}`;

    setWsStatus("connecting");
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (unmountedRef.current) { ws.close(); return; }
      setWsStatus("connected");
      reconnectsRef.current = 0;
    };

    ws.onmessage = (ev: MessageEvent) => {
      try {
        const event = JSON.parse(ev.data) as DocumentStatusEvent;
        setLastEvent(event);
        if (event.type === "analysis_complete") setIsComplete(true);
        if (event.type === "analysis_failed") setIsFailed(true);
      } catch {
        // ignore malformed frames
      }
    };

    ws.onerror = () => {
      if (!unmountedRef.current) setWsStatus("error");
    };

    ws.onclose = () => {
      if (unmountedRef.current) return;
      setWsStatus("disconnected");
      if (
        !isComplete &&
        !isFailed &&
        reconnectsRef.current < MAX_RECONNECTS
      ) {
        reconnectsRef.current += 1;
        setTimeout(connect, RECONNECT_DELAY_MS);
      }
    };
  }, [documentId, isComplete, isFailed]);

  useEffect(() => {
    unmountedRef.current = false;
    connect();
    return () => {
      unmountedRef.current = true;
      wsRef.current?.close();
    };
  }, [connect]);

  return { wsStatus, lastEvent, isComplete, isFailed };
}
