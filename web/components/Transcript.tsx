"use client";

import { useLocalParticipant, useTranscriptions } from "@livekit/components-react";
import { useEffect, useRef } from "react";

import type { TranscriptLine } from "@/lib/preview";

export function Transcript({ sample }: { sample?: TranscriptLine[] }) {
  const transcriptions = useTranscriptions();
  const { localParticipant } = useLocalParticipant();
  const endRef = useRef<HTMLLIElement>(null);

  const lines: TranscriptLine[] =
    sample ??
    transcriptions.map((t) => ({
      id: t.streamInfo.id,
      speaker: t.participantInfo.identity === localParticipant.identity ? "user" : "agent",
      text: t.text,
    }));

  useEffect(() => {
    if (!sample) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [transcriptions, sample]);

  if (lines.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-1 p-8 text-center">
        <div className="text-sm font-medium text-slate-700">Riya is listening</div>
        <div className="max-w-60 text-sm text-slate-500">Say hello and tell her what you need. Your conversation will appear here.</div>
      </div>
    );
  }

  return (
    <ol className="flex flex-col gap-4 p-4 sm:p-5" aria-live="polite" aria-label="Conversation">
      {lines.map((l) => {
        const isUser = l.speaker === "user";
        return (
          <li key={l.id} className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}>
            <span className="mb-1 px-1 text-xs font-medium text-slate-500">{isUser ? "You" : "Riya"}</span>
            <div
              className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed ${
                isUser ? "rounded-tr-md bg-navy-800 text-white" : "rounded-tl-md bg-slate-100 text-slate-800"
              }`}
            >
              {l.text}
            </div>
          </li>
        );
      })}
      <li ref={endRef} aria-hidden="true" />
    </ol>
  );
}
