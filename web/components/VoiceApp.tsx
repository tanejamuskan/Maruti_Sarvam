"use client";

import {
  BarVisualizer,
  RoomAudioRenderer,
  RoomContext,
  StartAudio,
  useDataChannel,
  useTrackToggle,
  useVoiceAssistant,
} from "@livekit/components-react";
import { Room, RoomEvent, Track } from "livekit-client";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { ActivityPanel } from "@/components/ActivityPanel";
import { CloseIcon, MicIcon, MicOffIcon, MinimizeIcon, PhoneDownIcon } from "@/components/icons";
import { Hero, OtherWays, PopularQuestions, QuickHelp, RiyaAvatar, SiteFooter, SiteHeader } from "@/components/Site";
import { Transcript } from "@/components/Transcript";
import { PREVIEW_ITEMS, PREVIEW_TRANSCRIPT } from "@/lib/preview";
import type { ActivityItem, UiEvent } from "@/lib/types";

const MAX_CALL_SECONDS = Number(process.env.NEXT_PUBLIC_MAX_CALL_SECONDS ?? 600);

type Phase = "idle" | "live" | "ended";
type Sheet = "closed" | "open" | "minimized";

const STATE_LABEL: Record<string, string> = {
  disconnected: "Connecting…",
  connecting: "Connecting…",
  "pre-connect-buffering": "Connecting…",
  initializing: "Riya is joining…",
  idle: "Riya is listening",
  listening: "Riya is listening",
  thinking: "Riya is thinking…",
  speaking: "Riya is speaking",
  failed: "Riya is unavailable right now",
};

export default function VoiceApp() {
  const room = useMemo(() => new Room({ adaptiveStream: true, dynacast: true }), []);
  const [phase, setPhase] = useState<Phase>("idle");
  const [sheet, setSheet] = useState<Sheet>("closed");
  const [callId, setCallId] = useState(0);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState(false);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("preview")) {
      setPreview(true);
      setSheet("open");
    }
  }, []);

  useEffect(() => {
    const onDisconnected = () => {
      setPhase((p) => (p === "live" ? "ended" : p));
      setSheet((s) => (s === "minimized" ? "open" : s));
    };
    room.on(RoomEvent.Disconnected, onDisconnected);
    return () => {
      room.off(RoomEvent.Disconnected, onDisconnected);
      room.disconnect();
    };
  }, [room]);

  const startCall = useCallback(async () => {
    setPreview(false);
    setError(null);
    setConnecting(true);
    setPhase("idle");
    setSheet("open");
    setCallId((n) => n + 1);
    try {
      const res = await fetch("/api/connection-details", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const details = await res.json();
      if (!res.ok) throw new Error(details.error ?? "We couldn't connect you to Riya.");
      await room.connect(details.serverUrl, details.participantToken);
      await room.localParticipant.setMicrophoneEnabled(true, undefined, { preConnectBuffer: true });
      setPhase("live");
    } catch (e) {
      room.disconnect();
      const msg = e instanceof Error ? e.message : String(e);
      setError(
        msg.toLowerCase().includes("permission")
          ? "Microphone access was blocked. Please allow microphone access in your browser and try again."
          : msg,
      );
    } finally {
      setConnecting(false);
    }
  }, [room]);

  const endCall = useCallback(() => {
    if (preview) {
      setPreview(false);
      setSheet("closed");
      return;
    }
    room.disconnect();
  }, [preview, room]);

  const closeSheet = useCallback(() => {
    if (phase === "live") {
      setSheet("minimized");
      return;
    }
    if (connecting) return;
    setSheet("closed");
    setPreview(false);
    setError(null);
    if (phase === "ended") setPhase("idle");
  }, [connecting, phase]);

  const onLauncher = useCallback(() => {
    if (phase === "live" || sheet === "minimized") setSheet("open");
    else void startCall();
  }, [phase, sheet, startCall]);

  const sheetOpen = sheet === "open";
  useEffect(() => {
    if (!sheetOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [sheetOpen]);

  return (
    <RoomContext.Provider value={room}>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-navy-800 focus:shadow"
      >
        Skip to content
      </a>
      <SiteHeader />
      <main id="main">
        <Hero onTalk={startCall} busy={connecting} />
        <QuickHelp onTalk={startCall} busy={connecting} />
        <PopularQuestions onTalk={startCall} />
        <OtherWays />
      </main>
      <SiteFooter />

      {sheet !== "open" && <Launcher onCall={phase === "live"} busy={connecting} onClick={onLauncher} />}

      {sheet !== "closed" && (
        <CallSheet hidden={sheet === "minimized"} onClose={closeSheet} live={phase === "live"} animate={!preview}>
          {phase === "idle" && !preview ? (
            <ConnectState connecting={connecting} error={error} onRetry={startCall} onClose={closeSheet} />
          ) : (
            <CallView
              key={callId}
              preview={preview}
              ended={phase === "ended"}
              onEnd={endCall}
              onNewCall={startCall}
              onClose={closeSheet}
              initialItems={preview ? PREVIEW_ITEMS : []}
            />
          )}
        </CallSheet>
      )}

      <RoomAudioRenderer />
      <StartAudio
        label="Tap to enable Riya's audio"
        className="fixed bottom-24 left-1/2 z-[60] -translate-x-1/2 rounded-full bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white shadow-lg"
      />
    </RoomContext.Provider>
  );
}

function Launcher({ onCall, busy, onClick }: { onCall: boolean; busy: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      aria-label={onCall ? "Return to your call with Riya" : "Talk to Riya, our voice assistant"}
      className="fixed bottom-5 right-4 z-40 flex h-14 items-center gap-3 rounded-full bg-navy-800 pl-2 pr-5 text-sm font-semibold text-white shadow-[0_12px_30px_-8px_rgba(18,31,82,0.6)] transition hover:bg-navy-700 disabled:cursor-wait sm:bottom-6 sm:right-6"
    >
      <span className="relative flex h-10 w-10 items-center justify-center rounded-full bg-white/15">
        {busy ? (
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
        ) : (
          <MicIcon className="h-5 w-5" />
        )}
        <span
          className={`absolute right-0.5 top-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-navy-800 ${onCall ? "animate-pulse bg-emerald-400" : "bg-accent-500"}`}
        />
      </span>
      {onCall ? "Return to call" : "Talk to Riya"}
    </button>
  );
}

function CallSheet({
  hidden,
  live,
  animate,
  onClose,
  children,
}: {
  hidden: boolean;
  live: boolean;
  animate: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (hidden) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    panelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previouslyFocused?.focus?.();
    };
  }, [hidden, onClose]);

  return (
    <div className={hidden ? "hidden" : "fixed inset-0 z-50"}>
      <div className="absolute inset-0 bg-navy-950/45 backdrop-blur-[2px]" onClick={onClose} aria-hidden="true" />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="riya-title"
        tabIndex={-1}
        className={`${animate ? "sheet-in" : ""} absolute inset-y-0 right-0 flex w-full flex-col bg-white shadow-2xl outline-none lg:w-[min(1000px,calc(100vw-48px))]`}
      >
        <header className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-slate-200 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <RiyaAvatar size="sm" />
            <div className="min-w-0">
              <h2 id="riya-title" className="truncate text-[15px] font-semibold text-slate-900">
                Riya
              </h2>
              <p className="truncate text-xs text-slate-500">Maruti Suzuki Customer Care</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={live ? "Minimise. Your call will continue" : "Close"}
            title={live ? "Minimise" : "Close"}
            className="flex h-10 w-10 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            {live ? <MinimizeIcon className="h-5 w-5" /> : <CloseIcon className="h-5 w-5" />}
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}

function ConnectState({
  connecting,
  error,
  onRetry,
  onClose,
}: {
  connecting: boolean;
  error: string | null;
  onRetry: () => void;
  onClose: () => void;
}) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
      <Orb>
        {error ? (
          <MicOffIcon className="h-12 w-12 text-white/90" />
        ) : (
          <span className="h-10 w-10 animate-spin rounded-full border-[3px] border-white/30 border-t-white" />
        )}
      </Orb>
      {error ? (
        <>
          <h3 className="mt-8 text-lg font-semibold text-slate-900">We couldn&apos;t connect your call</h3>
          <p role="alert" className="mt-2 max-w-sm text-sm text-slate-600">{error}</p>
          <div className="mt-6 flex gap-3">
            <button
              type="button"
              onClick={onClose}
              className="h-11 rounded-full border border-slate-300 px-5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Close
            </button>
            <button
              type="button"
              onClick={onRetry}
              className="h-11 rounded-full bg-accent-500 px-6 text-sm font-semibold text-white hover:bg-accent-600"
            >
              Try again
            </button>
          </div>
        </>
      ) : (
        <>
          <h3 className="mt-8 text-lg font-semibold text-slate-900">{connecting ? "Connecting you to Riya…" : "Starting your call…"}</h3>
          <p className="mt-2 max-w-sm text-sm text-slate-600">
            Please allow microphone access if your browser asks. You can speak in English, Hindi or your own language.
          </p>
        </>
      )}
    </div>
  );
}

function Orb({ children, active = false, small = false }: { children: ReactNode; active?: boolean; small?: boolean }) {
  return (
    <div
      className={`relative flex shrink-0 items-center justify-center rounded-full bg-gradient-to-b from-navy-600 to-navy-900 shadow-[0_18px_40px_-12px_rgba(26,43,109,0.6)] ${
        active ? "orb-pulse" : ""
      } ${small ? "h-20 w-20" : "h-36 w-36 sm:h-44 sm:w-44"}`}
    >
      <div className="absolute inset-[6%] rounded-full bg-gradient-to-b from-white/10 to-transparent" />
      {children}
    </div>
  );
}

function CallView({
  preview,
  ended,
  onEnd,
  onNewCall,
  onClose,
  initialItems,
}: {
  preview: boolean;
  ended: boolean;
  onEnd: () => void;
  onNewCall: () => void;
  onClose: () => void;
  initialItems: ActivityItem[];
}) {
  const { state: liveState, audioTrack } = useVoiceAssistant();
  const state = preview ? "listening" : liveState;
  const mic = useTrackToggle({ source: Track.Source.Microphone });
  const [previewMuted, setPreviewMuted] = useState(false);
  const muted = preview ? previewMuted : !mic.enabled;
  const [items, setItems] = useState<ActivityItem[]>(initialItems);
  const [elapsed, setElapsed] = useState(preview ? 94 : 0);
  const [tab, setTab] = useState<"conversation" | "details">(initialItems.length ? "details" : "conversation");

  useEffect(() => {
    if (ended || preview) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [ended, preview]);

  useEffect(() => {
    if (elapsed >= MAX_CALL_SECONDS) onEnd();
  }, [elapsed, onEnd]);

  const onMessage = useCallback(
    (msg: { payload: Uint8Array }) => {
      let event: UiEvent;
      try {
        event = JSON.parse(new TextDecoder().decode(msg.payload));
      } catch {
        return;
      }
      if (event.type === "language" || event.type === "latency") return;
      if (event.type === "call_ended") {
        setTimeout(onEnd, 800);
        return;
      }
      setTab("details");
      setItems((prev) => {
        const next = { ...event, id: `${Date.now()}-${prev.length}`, at: Date.now() } as ActivityItem;
        if (event.type === "booking") {
          return [...prev.filter((p) => !(p.type === "booking" && p.data.booking_id === event.data.booking_id)), next];
        }
        return [...prev, next];
      });
    },
    [onEnd],
  );
  useDataChannel("maruti.ui", onMessage);

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");
  const status = ended ? "Call ended" : muted ? "You're muted" : (STATE_LABEL[state] ?? "Connected");

  const toggleMute = () => (preview ? setPreviewMuted((m) => !m) : void mic.toggle());

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <div className="flex min-h-0 flex-1 flex-col border-slate-200 lg:max-w-[440px] lg:border-r">
        <div className="flex shrink-0 items-center gap-4 border-b border-slate-200 px-4 py-4 sm:px-6 lg:flex-col lg:gap-0 lg:px-8 lg:py-8">
          <div className="lg:hidden">
            <Orb small active={!ended && state === "speaking"}>
              <Visualizer state={ended ? "disconnected" : state} track={audioTrack} small />
            </Orb>
          </div>
          <div className="hidden lg:block">
            <Orb active={!ended && state === "speaking"}>
              <Visualizer state={ended ? "disconnected" : state} track={audioTrack} />
            </Orb>
          </div>
          <div className="min-w-0 flex-1 lg:mt-6 lg:flex-none lg:text-center">
            <div className="text-base font-semibold text-slate-900 lg:text-lg" aria-live="polite">
              {status}
            </div>
            <div className="mt-0.5 flex items-center gap-1.5 text-sm text-slate-500 lg:justify-center">
              <span className={`h-2 w-2 rounded-full ${ended ? "bg-slate-300" : "bg-emerald-500"}`} />
              <span className="tabular-nums">{ended ? `Duration ${mm}:${ss}` : `On call · ${mm}:${ss}`}</span>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2 lg:mt-6 lg:gap-3">
            {ended ? (
              <>
                <button
                  type="button"
                  onClick={onClose}
                  className="hidden h-11 rounded-full border border-slate-300 px-5 text-sm font-semibold text-slate-700 hover:bg-slate-50 lg:block"
                >
                  Close
                </button>
                <button
                  type="button"
                  onClick={onNewCall}
                  className="flex h-11 items-center gap-2 rounded-full bg-accent-500 px-5 text-sm font-semibold text-white hover:bg-accent-600"
                >
                  <MicIcon className="h-4 w-4" />
                  <span className="hidden sm:inline">Start a new call</span>
                  <span className="sm:hidden">New call</span>
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  onClick={toggleMute}
                  aria-pressed={muted}
                  aria-label={muted ? "Unmute microphone" : "Mute microphone"}
                  disabled={!preview && mic.pending}
                  className={`flex h-11 w-11 items-center justify-center gap-2 rounded-full border text-sm font-semibold transition lg:w-auto lg:px-5 ${
                    muted
                      ? "border-navy-800 bg-navy-800 text-white hover:bg-navy-700"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {muted ? <MicOffIcon className="h-5 w-5" /> : <MicIcon className="h-5 w-5" />}
                  <span className="hidden lg:inline">{muted ? "Unmute" : "Mute"}</span>
                </button>
                <button
                  type="button"
                  onClick={onEnd}
                  aria-label="End call"
                  className="flex h-11 w-11 items-center justify-center gap-2 rounded-full bg-accent-500 text-sm font-semibold text-white transition hover:bg-accent-600 lg:w-auto lg:px-5"
                >
                  <PhoneDownIcon className="h-5 w-5" />
                  <span className="hidden lg:inline">End call</span>
                </button>
              </>
            )}
          </div>
        </div>

        <div role="tablist" aria-label="Call details" className="flex shrink-0 border-b border-slate-200 px-2 lg:hidden">
          <TabButton selected={tab === "conversation"} onClick={() => setTab("conversation")} controls="panel-conversation">
            Conversation
          </TabButton>
          <TabButton selected={tab === "details"} onClick={() => setTab("details")} controls="panel-details">
            Your details
            {items.length > 0 && (
              <span className="ml-1.5 rounded-full bg-navy-800 px-1.5 py-px text-[11px] font-semibold text-white">{items.length}</span>
            )}
          </TabButton>
        </div>
        <div className="hidden shrink-0 px-6 pt-5 text-xs font-semibold uppercase tracking-wider text-slate-500 lg:block">
          Conversation
        </div>
        <div
          id="panel-conversation"
          role="tabpanel"
          className={`scrollbar-thin min-h-0 flex-1 overflow-y-auto lg:block ${tab === "conversation" ? "block" : "hidden"}`}
        >
          <Transcript sample={preview ? PREVIEW_TRANSCRIPT : undefined} />
        </div>
        <div
          id="panel-details"
          role="tabpanel"
          className={`scrollbar-thin min-h-0 flex-1 overflow-y-auto bg-slate-50 lg:hidden ${tab === "details" ? "block" : "hidden"}`}
        >
          <ActivityPanel items={items} animate={!preview} />
        </div>
      </div>

      <div className="hidden min-h-0 flex-1 flex-col bg-slate-50 lg:flex">
        <div className="flex shrink-0 items-baseline justify-between px-6 pt-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Your details</h3>
          {items.length > 0 && <span className="text-xs text-slate-500">{items.length} {items.length === 1 ? "item" : "items"}</span>}
        </div>
        <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
          <ActivityPanel items={items} animate={!preview} />
        </div>
      </div>
    </div>
  );
}

function TabButton({
  selected,
  onClick,
  controls,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  controls: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={selected}
      aria-controls={controls}
      onClick={onClick}
      className={`relative flex h-12 flex-1 items-center justify-center text-sm font-semibold transition-colors ${
        selected ? "text-navy-800" : "text-slate-500 hover:text-slate-700"
      }`}
    >
      {children}
      {selected && <span className="absolute inset-x-4 bottom-0 h-0.5 rounded-full bg-navy-800" />}
    </button>
  );
}

function Visualizer({
  state,
  track,
  small = false,
}: {
  state: ReturnType<typeof useVoiceAssistant>["state"];
  track: ReturnType<typeof useVoiceAssistant>["audioTrack"];
  small?: boolean;
}) {
  return (
    <BarVisualizer
      state={state}
      barCount={5}
      track={track}
      className={small ? "relative h-8 w-12" : "relative h-16 w-28"}
      options={{ minHeight: 14 }}
      style={{
        ["--lk-bg" as string]: "transparent",
        ["--lk-fg" as string]: "#ffffff",
        ["--lk-va-bar-bg" as string]: "rgba(255,255,255,0.35)",
        ["--lk-va-bar-width" as string]: small ? "5px" : "11px",
        ["--lk-va-bar-gap" as string]: small ? "3px" : "7px",
      }}
    />
  );
}
