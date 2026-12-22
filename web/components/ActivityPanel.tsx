"use client";

import type { ActivityItem, Booking, CarInfo, FaqAnswer, OutletList, TroubleshootingGuide } from "@/lib/types";

const SEVERITY_STYLES: Record<TroubleshootingGuide["severity"], string> = {
  low: "bg-emerald-500/15 text-emerald-300 border-emerald-400/30",
  medium: "bg-amber-500/15 text-amber-300 border-amber-400/30",
  high: "bg-orange-500/15 text-orange-300 border-orange-400/30",
  critical: "bg-red-500/20 text-red-300 border-red-400/40",
};

function formatDate(iso: string) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}

function formatSlot(slot: string) {
  const [h, m] = slot.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${suffix}`;
}

function BookingCard({ b }: { b: Booking }) {
  const isService = b.kind === "service";
  const isCallback = b.kind === "callback";
  const cancelled = b.status === "cancelled";
  return (
    <div className="rounded-2xl border border-white/10 bg-gradient-to-br from-brand-600/40 to-brand-800/60 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-blue-200">
          {isCallback ? "Sales callback" : isService ? "Service booking" : "Test drive"}
        </span>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            cancelled ? "bg-white/10 text-white/60" : "bg-emerald-500/20 text-emerald-300"
          }`}
        >
          {cancelled ? "Cancelled" : isCallback ? "Requested" : "Confirmed"}
        </span>
      </div>
      <div className="mt-2 font-mono text-2xl font-bold tracking-widest">{b.booking_id}</div>
      <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <Field label="Customer" value={b.name} />
        <Field label="Mobile" value={b.phone} />
        <Field label="Car" value={b.model} />
        <Field
          label={isCallback ? "Call me" : "When"}
          value={isCallback ? b.slot : `${formatDate(b.date)}, ${formatSlot(b.slot)}`}
        />
        {isService && <Field label="Reg. no." value={String(b.details.registration_number ?? "")} />}
        {isService && <Field label="Service" value={String(b.details.service_type ?? "")} />}
        {isService && b.details.pickup_drop && <Field label="Pick-up" value="Doorstep pick-up & drop" />}
        {isCallback && b.details.notes && <Field label="Notes" value={String(b.details.notes)} />}
        {!isService && b.details.home_test_drive && <Field label="Where" value="At your home / office" />}
        {b.details.reminder_channel && <Field label="Reminders" value={String(b.details.reminder_channel)} />}
      </div>
      <div className="mt-3 border-t border-white/10 pt-3 text-sm">
        <div className="font-medium">{b.outlet_name}</div>
        <div className="text-white/60">{b.outlet_address}</div>
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-white/50">{label}</div>
      <div className="font-medium">{value}</div>
    </div>
  );
}

function GuideCard({ g }: { g: TroubleshootingGuide }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-white/60">Troubleshooting</span>
        <span className={`rounded-full border px-2 py-0.5 text-xs font-medium capitalize ${SEVERITY_STYLES[g.severity]}`}>
          {g.severity}
        </span>
      </div>
      <div className="mt-1 text-lg font-semibold">{g.title}</div>
      {g.severity === "critical" && (
        <div className="mt-2 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-200">
          Stop driving. Roadside assistance: <span className="font-semibold">{g.roadside_assistance}</span>
        </div>
      )}
      <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sm text-white/85">
        {g.steps.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      <div className="mt-3 text-xs text-white/55">
        Get help if {g.escalate_if} Suggested: {g.recommended_service}.
      </div>
    </div>
  );
}

const OUTLET_TITLES: Record<OutletList["purpose"], string> = {
  buy: "Showrooms",
  test_drive: "Showrooms for a test drive",
  service: "Service workshops",
};

function OutletsCard({ o }: { o: OutletList }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-white/60">{OUTLET_TITLES[o.purpose]}</span>
        <span className="text-xs text-white/50">{o.region ?? o.cities.join(", ")}</span>
      </div>
      <ul className="mt-2 space-y-2.5">
        {o.outlets.map((x) => (
          <li key={x.outlet_id} className="text-sm">
            <div className="font-medium">
              {x.name}
              {x.sells && <span className="ml-2 text-xs font-normal text-blue-200">{x.sells}</span>}
            </div>
            <div className="text-white/60">{x.address}</div>
          </li>
        ))}
      </ul>
      <div className="mt-3 text-xs text-white/55">Open {o.hours}</div>
    </div>
  );
}

function FaqCard({ f }: { f: FaqAnswer }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <span className="text-xs font-semibold uppercase tracking-wider text-white/60">From the knowledge base</span>
      <div className="mt-1 font-semibold">{f.question}</div>
      <p className="mt-1.5 text-sm text-white/80">{f.answer}</p>
    </div>
  );
}

function CarCard({ c }: { c: CarInfo }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-white/60">{c.sold_at}</span>
        <span className="text-xs text-white/50">{c.body_type}</span>
      </div>
      <div className="mt-1 text-xl font-semibold">{c.model}</div>
      <div className="mt-1 text-sm text-blue-200">₹ {c.indicative_ex_showroom_price} · indicative ex-showroom</div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
        <Field label="Fuel" value={c.fuel_options.join(", ")} />
        <Field label="Seats" value={String(c.seats)} />
      </div>
      <div className="mt-2 text-sm text-white/70">{c.mileage}</div>
      <div className="mt-1 text-sm text-white/70">{c.highlights}</div>
    </div>
  );
}

export function ActivityPanel({ items }: { items: ActivityItem[] }) {
  if (items.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-sm text-white/50">
        <svg viewBox="0 0 24 24" className="h-8 w-8 text-white/30" fill="none" stroke="currentColor" strokeWidth="1.5">
          <rect x="4" y="3" width="16" height="18" rx="2" />
          <path d="M8 8h8M8 12h8M8 16h5" strokeLinecap="round" />
        </svg>
        Bookings, troubleshooting guides and answers will appear here as you talk.
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3 p-4">
      {[...items].reverse().map((item) => (
        <div key={item.id} className="fade-up">
          {item.type === "booking" && <BookingCard b={item.data} />}
          {item.type === "troubleshooting" && <GuideCard g={item.data} />}
          {item.type === "faq" && <FaqCard f={item.data} />}
          {item.type === "outlets" && <OutletsCard o={item.data} />}
          {item.type === "car_info" && <CarCard c={item.data} />}
          {item.type === "handoff" && (
            <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 p-4 text-sm">
              <div className="font-semibold text-amber-200">Escalated to a human advisor</div>
              <div className="text-white/70">{item.data.reason}</div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
