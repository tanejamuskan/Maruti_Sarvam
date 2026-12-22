"use client";

import { useLocalParticipant, useTranscriptions } from "@livekit/components-react";
import { useEffect, useRef } from "react";

export function Transcript() {
  const transcriptions = useTranscriptions();
  const { localParticipant } = useLocalParticipant();
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [transcriptions]);

  if (transcriptions.length === 0) {
    return <div className="p-6 text-center text-sm text-white/50">The live transcript will appear here.</div>;
  }

  return (
    <div className="flex flex-col gap-3 p-4">
      {transcriptions.map((t) => {
        const isUser = t.participantInfo.identity === localParticipant.identity;
        return (
          <div key={t.streamInfo.id} className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed ${
                isUser ? "rounded-br-sm bg-brand-500 text-white" : "rounded-bl-sm bg-white/10 text-white/90"
              }`}
            >
              <div className="mb-0.5 text-[11px] font-medium uppercase tracking-wide opacity-60">
                {isUser ? "You" : "Riya"}
              </div>
              {t.text}
            </div>
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
