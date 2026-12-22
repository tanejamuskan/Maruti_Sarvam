"use client";

import {
  BarVisualizer,
  RoomAudioRenderer,
  RoomContext,
  StartAudio,
  TrackToggle,
  useDataChannel,
  useVoiceAssistant,
} from "@livekit/components-react";
import { Room, RoomEvent, Track } from "livekit-client";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ActivityPanel } from "@/components/ActivityPanel";
import { Transcript } from "@/components/Transcript";
import { PREVIEW_ITEMS } from "@/lib/preview";
import { LANGUAGES, LANGUAGE_NAMES, type ActivityItem, type UiEvent } from "@/lib/types";

const MAX_CALL_SECONDS = Number(process.env.NEXT_PUBLIC_MAX_CALL_SECONDS ?? 600);

const SUGGESTIONS = [
  "I'd like a test drive of the Fronx in Bengaluru this Saturday",
  "मेरी स्विफ्ट की सर्विस बुक करनी है",
  "My car's AC is not cooling properly",
  "How many free services do I get?",
  "What's the difference between Arena and Nexa?",
  "Brezza CNG ki mileage kitni hai?",
];

const STATE_LABEL: Record<string, string> = {
  disconnected: "Disconnected",
  connecting: "Connecting…",
  "pre-connect-buffering": "Connecting…",
  initializing: "Riya is joining…",
  idle: "Ready",
  listening: "Listening",
  thinking: "Thinking…",
  speaking: "Speaking",
  failed: "Agent unavailable",
};

export default function VoiceApp() {
  const room = useMemo(() => new Room({ adaptiveStream: true, dynacast: true }), []);
  const [phase, setPhase] = useState<"idle" | "live" | "ended">("idle");
  const [callId, setCallId] = useState(0);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [language, setLanguage] = useState<string>("en-IN");
  const [preview, setPreview] = useState(false);

  useEffect(() => {
    setPreview(new URLSearchParams(window.location.search).has("preview"));
  }, []);

  useEffect(() => {
    const onDisconnected = () => setPhase((p) => (p === "live" ? "ended" : p));
    room.on(RoomEvent.Disconnected, onDisconnected);
    return () => {
      room.off(RoomEvent.Disconnected, onDisconnected);
      room.disconnect();
    };
  }, [room]);

  const startCall = useCallback(async () => {
    setError(null);
    setConnecting(true);
    try {
      const res = await fetch("/api/connection-details", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language }),
      });
      const details = await res.json();
      if (!res.ok) throw new Error(details.error ?? "Could not start the call");
      await room.connect(details.serverUrl, details.participantToken);
      await room.localParticipant.setMicrophoneEnabled(true, undefined, { preConnectBuffer: true });
      setCallId((n) => n + 1);
      setPhase("live");
    } catch (e) {
      room.disconnect();
      const msg = e instanceof Error ? e.message : String(e);
      setError(
        msg.toLowerCase().includes("permission")
          ? "Microphone access was blocked. Please allow the microphone and try again."
          : msg,
      );
    } finally {
      setConnecting(false);
    }
  }, [language, room]);

  return (
    <RoomContext.Provider value={room}>
      <main className="mx-auto flex min-h-dvh max-w-7xl flex-col px-4 pb-6 pt-5 sm:px-6">
        <Header />
        {phase !== "idle" || preview ? (
          <CallView
            key={callId}
            ended={phase === "ended"}
            onEnd={() => (preview ? setPreview(false) : room.disconnect())}
            onNewCall={() => setPhase("idle")}
            initialItems={preview ? PREVIEW_ITEMS : []}
          />
        ) : (
          <Landing
            language={language}
            setLanguage={setLanguage}
            onStart={startCall}
            connecting={connecting}
            error={error}
          />
        )}
        <Footer />
      </main>
      <RoomAudioRenderer />
      <StartAudio label="Click to enable audio" className="fixed bottom-4 left-1/2 -translate-x-1/2 rounded-full bg-white px-4 py-2 text-sm font-medium text-brand-900" />
    </RoomContext.Provider>
  );
}

function Header() {
  return (
    <header className="flex items-center justify-between">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white font-black italic text-brand-800">
          S
        </div>
        <div>
          <div className="text-sm font-semibold leading-tight">Maruti Suzuki · Voice Assistant</div>
          <div className="text-xs text-white/55">Prototype on sample data · not an official Maruti Suzuki service</div>
        </div>
      </div>
      <a
        href={process.env.NEXT_PUBLIC_REPO_URL ?? "#"}
        target="_blank"
        rel="noreferrer"
        className="hidden rounded-full border border-white/15 px-3 py-1.5 text-xs text-white/70 hover:bg-white/10 sm:block"
      >
        Architecture & code
      </a>
    </header>
  );
}

function Landing({
  language,
  setLanguage,
  onStart,
  connecting,
  error,
}: {
  language: string;
  setLanguage: (l: string) => void;
  onStart: () => void;
  connecting: boolean;
  error: string | null;
}) {
  return (
    <section className="flex flex-1 flex-col items-center justify-center py-10 text-center">
      <span className="rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs text-white/70">
        Speaks 10+ Indian languages · switches mid-call
      </span>
      <h1 className="mt-5 max-w-3xl text-4xl font-bold tracking-tight sm:text-6xl">
        Talk to <span className="text-accent-400">Riya</span>, your Maruti Suzuki assistant
      </h1>
      <p className="mt-4 max-w-2xl text-base text-white/70 sm:text-lg">
        Book a test drive or a service, troubleshoot a problem with your car, or ask anything about owning a Maruti
        Suzuki, by voice, in your language.
      </p>

      <div className="mt-8 flex flex-wrap justify-center gap-2" role="radiogroup" aria-label="Greeting language">
        {LANGUAGES.map((l) => (
          <button
            key={l.code}
            role="radio"
            aria-checked={language === l.code}
            onClick={() => setLanguage(l.code)}
            className={`rounded-full px-4 py-2 text-sm transition ${
              language === l.code ? "bg-white text-brand-900" : "border border-white/15 bg-white/5 hover:bg-white/10"
            }`}
          >
            {l.label}
          </button>
        ))}
      </div>

      <button
        onClick={onStart}
        disabled={connecting}
        className="pulse-ring relative mt-10 flex h-36 w-36 items-center justify-center rounded-full bg-gradient-to-br from-accent-400 to-accent-500 shadow-2xl shadow-red-900/40 transition hover:scale-105 disabled:opacity-70"
        aria-label="Start call"
      >
        {connecting ? (
          <span className="h-8 w-8 animate-spin rounded-full border-4 border-white/30 border-t-white" />
        ) : (
          <MicIcon className="h-12 w-12" />
        )}
      </button>
      <div className="mt-4 text-sm text-white/60">{connecting ? "Connecting…" : "Tap to start talking"}</div>
      {error && <div className="mt-4 max-w-md rounded-lg bg-red-500/15 px-4 py-2 text-sm text-red-200">{error}</div>}

      <div className="mt-12 w-full max-w-4xl">
        <div className="mb-3 text-xs uppercase tracking-wider text-white/45">Try saying</div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {SUGGESTIONS.map((s) => (
            <div key={s} className="glass rounded-xl px-4 py-3 text-left text-sm text-white/80">
              “{s}”
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function CallView({
  ended,
  onEnd,
  onNewCall,
  initialItems,
}: {
  ended: boolean;
  onEnd: () => void;
  onNewCall: () => void;
  initialItems: ActivityItem[];
}) {
  const { state, audioTrack } = useVoiceAssistant();
  const [items, setItems] = useState<ActivityItem[]>(initialItems);
  const [spokenLanguage, setSpokenLanguage] = useState<string | null>(null);
  const [latency, setLatency] = useState<number | null>(null);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (ended) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [ended]);

  useEffect(() => {
    if (elapsed >= MAX_CALL_SECONDS) onEnd();
  }, [elapsed, onEnd]);

  const onMessage = useCallback((msg: { payload: Uint8Array }) => {
    let event: UiEvent;
    try {
      event = JSON.parse(new TextDecoder().decode(msg.payload));
    } catch {
      return;
    }
    if (event.type === "language") return setSpokenLanguage(event.data.code);
    if (event.type === "call_ended") {
      setTimeout(onEnd, 800);
      return;
    }
    if (event.type === "latency") {
      if (event.data.e2e_latency) setLatency(event.data.e2e_latency);
      return;
    }
    setItems((prev) => {
      const next = { ...event, id: `${Date.now()}-${prev.length}`, at: Date.now() } as ActivityItem;
      if (event.type === "booking") {
        return [...prev.filter((p) => !(p.type === "booking" && p.data.booking_id === event.data.booking_id)), next];
      }
      return [...prev, next];
    });
  }, [onEnd]);
  useDataChannel("maruti.ui", onMessage);

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <section className="mt-6 grid flex-1 gap-4 lg:grid-cols-[1fr_1.1fr_1fr]">
      <div className="glass flex flex-col items-center justify-between rounded-3xl p-6">
        <div className="flex w-full items-center justify-between text-xs text-white/60">
          <span className="flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${ended ? "bg-white/40" : "animate-pulse bg-emerald-400"}`} />
            {ended ? "Ended" : "Live"} · {mm}:{ss}
          </span>
          {latency !== null && <span title="Time from end of your speech to Riya's first audio">Latency {latency} ms</span>}
        </div>

        <div className="flex flex-col items-center">
          <div className="relative flex h-56 w-56 items-center justify-center rounded-full bg-gradient-to-br from-brand-600/60 to-brand-900/80 ring-1 ring-white/10">
            <BarVisualizer
              state={state}
              barCount={7}
              track={audioTrack}
              className="h-24 w-40"
              options={{ minHeight: 12 }}
              style={{ ["--lk-va-bar-width" as string]: "14px", ["--lk-fg" as string]: "#ff3355" }}
            />
          </div>
          <div className="mt-5 text-lg font-semibold">{ended ? "Call ended" : (STATE_LABEL[state] ?? state)}</div>
          <div className="mt-1 h-5 text-sm text-white/55">
            {spokenLanguage ? `Replying in ${LANGUAGE_NAMES[spokenLanguage] ?? spokenLanguage}` : ""}
          </div>
        </div>

        {ended ? (
          <button onClick={onNewCall} className="h-12 rounded-full bg-white px-6 text-sm font-semibold text-brand-900 hover:bg-white/90">
            Start a new call
          </button>
        ) : (
        <div className="flex items-center gap-3">
          <TrackToggle
            source={Track.Source.Microphone}
            className="flex h-12 items-center gap-2 rounded-full border border-white/15 bg-white/5 px-5 text-sm hover:bg-white/10 data-[lk-enabled=false]:bg-white/80 data-[lk-enabled=false]:text-brand-900"
          >
            Mute
          </TrackToggle>
          <button onClick={onEnd} className="h-12 rounded-full bg-accent-500 px-6 text-sm font-semibold hover:bg-accent-400">
            End call
          </button>
        </div>
        )}
      </div>

      <div className="glass flex max-h-[70dvh] min-h-[420px] flex-col overflow-hidden rounded-3xl">
        <div className="border-b border-white/10 px-5 py-3 text-sm font-semibold">Live transcript</div>
        <div className="scrollbar-thin flex-1 overflow-y-auto">
          <Transcript />
        </div>
      </div>

      <div className="glass flex max-h-[70dvh] min-h-[420px] flex-col overflow-hidden rounded-3xl">
        <div className="border-b border-white/10 px-5 py-3 text-sm font-semibold">What Riya is doing</div>
        <div className="scrollbar-thin flex-1 overflow-y-auto">
          <ActivityPanel items={items} />
        </div>
      </div>
    </section>
  );
}

function Footer() {
  const stack = [
    ["Speech-to-text", "Sarvam Saaras"],
    ["Reasoning & tools", "Sarvam-105B"],
    ["Voice", "Sarvam Bulbul"],
    ["Realtime transport", "LiveKit WebRTC"],
  ];
  return (
    <footer className="mt-8 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-xs text-white/45">
      {stack.map(([k, v]) => (
        <span key={k}>
          {k}: <span className="text-white/70">{v}</span>
        </span>
      ))}
    </footer>
  );
}

function MicIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v4" strokeLinecap="round" />
    </svg>
  );
}
