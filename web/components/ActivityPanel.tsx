"use client";

import type { ReactNode } from "react";

import {
  AlertIcon,
  CalendarIcon,
  CarIcon,
  CheckIcon,
  HeadsetIcon,
  PhoneIcon,
  PinIcon,
  QuestionIcon,
  WrenchIcon,
} from "@/components/icons";
import type { ActivityItem, Booking, CarInfo, FaqAnswer, OutletList, TroubleshootingGuide } from "@/lib/types";

const SEVERITY: Record<TroubleshootingGuide["severity"], { label: string; className: string }> = {
  low: { label: "Minor", className: "bg-emerald-50 text-emerald-700 ring-emerald-600/20" },
  medium: { label: "Moderate", className: "bg-amber-50 text-amber-800 ring-amber-600/25" },
  high: { label: "Important", className: "bg-orange-50 text-orange-800 ring-orange-600/25" },
  critical: { label: "Urgent", className: "bg-red-50 text-red-700 ring-red-600/25" },
};

function directions(name: string, address: string) {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${name}, ${address}`)}`;
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="font-medium text-navy-700 underline-offset-2 hover:underline">
      {children}
    </a>
  );
}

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

function Card({
  icon,
  eyebrow,
  aside,
  children,
}: {
  icon: ReactNode;
  eyebrow: string;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(16,24,40,0.04)] sm:p-5">
      <header className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-navy-700">
          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-navy-50 text-navy-700">{icon}</span>
          {eyebrow}
        </div>
        {aside}
      </header>
      <div className="mt-3">{children}</div>
    </article>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-0.5 break-words text-sm font-medium text-slate-900">{value}</dd>
    </div>
  );
}

function BookingCard({ b }: { b: Booking }) {
  const isService = b.kind === "service";
  const isCallback = b.kind === "callback";
  const cancelled = b.status === "cancelled";
  const title = isCallback ? "Callback requested" : isService ? "Service booking" : "Test drive booking";
  return (
    <article className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
      <header className="flex items-center justify-between gap-3 bg-navy-800 px-4 py-3 text-white sm:px-5">
        <div className="flex items-center gap-2 text-sm font-semibold">
          {isCallback ? <PhoneIcon className="h-4 w-4" /> : isService ? <WrenchIcon className="h-4 w-4" /> : <CalendarIcon className="h-4 w-4" />}
          {title}
        </div>
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            cancelled ? "bg-white/15 text-white/80" : "bg-white text-emerald-700"
          }`}
        >
          {!cancelled && <CheckIcon className="h-3.5 w-3.5" />}
          {cancelled ? "Cancelled" : isCallback ? "Requested" : "Confirmed"}
        </span>
      </header>
      <div className="p-4 sm:p-5">
        <div className="text-xs text-slate-500">Booking ID</div>
        <div className={`mt-0.5 text-xl font-bold tracking-wider text-slate-900 ${cancelled ? "line-through decoration-slate-400" : ""}`}>
          {b.booking_id}
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
          <Field label="Name" value={b.name} />
          <Field label="Mobile" value={b.phone} />
          <Field label="Car" value={b.model} />
          <Field
            label={isCallback ? "Preferred time" : "Date & time"}
            value={isCallback ? b.slot : `${formatDate(b.date)}, ${formatSlot(b.slot)}`}
          />
          {isService && <Field label="Registration no." value={String(b.details.registration_number ?? "")} />}
          {isService && <Field label="Service type" value={String(b.details.service_type ?? "")} />}
          {isService && b.details.pickup_drop && <Field label="Pick-up" value="Doorstep pick-up & drop" />}
          {isCallback && b.details.notes && <Field label="Notes" value={String(b.details.notes)} />}
          {!isService && !isCallback && (b.kind === "home_test_drive" || b.details.home_test_drive) && (
            <Field label="Test drive at" value={String(b.details.home_address ?? "Your home")} />
          )}
          {b.details.reminder_channel && <Field label="Reminders" value={String(b.details.reminder_channel)} />}
        </dl>
        <div className="mt-4 flex gap-2.5 rounded-lg bg-slate-50 p-3 text-sm">
          <PinIcon className="mt-0.5 h-4 w-4 shrink-0 text-navy-700" />
          <div>
            <div className="font-medium text-slate-900">{b.outlet_name}</div>
            <div className="text-slate-600">{b.outlet_address}</div>
            <div className="mt-1 text-xs">
              <ExternalLink href={directions(b.outlet_name, b.outlet_address)}>Get directions</ExternalLink>
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}

function GuideCard({ g }: { g: TroubleshootingGuide }) {
  const sev = SEVERITY[g.severity];
  return (
    <Card
      icon={<AlertIcon className="h-4 w-4" />}
      eyebrow="Troubleshooting guide"
      aside={<span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${sev.className}`}>{sev.label}</span>}
    >
      <h3 className="text-base font-semibold text-slate-900">{g.title}</h3>
      {g.severity === "critical" && (
        <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          Please stop driving safely. Roadside assistance: <span className="font-semibold">{g.roadside_assistance}</span>
        </div>
      )}
      <ol className="mt-3 space-y-2.5">
        {g.steps.map((s, i) => (
          <li key={s} className="flex gap-3 text-sm text-slate-700">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-navy-50 text-xs font-semibold text-navy-700">
              {i + 1}
            </span>
            <span>{s}</span>
          </li>
        ))}
      </ol>
      <div className="mt-4 border-t border-slate-100 pt-3 text-sm text-slate-600">
        Visit a workshop if {g.escalate_if} <span className="font-medium text-slate-800">Recommended: {g.recommended_service}.</span>
      </div>
    </Card>
  );
}

const OUTLET_TITLES: Record<OutletList["purpose"], string> = {
  buy: "Showrooms near you",
  test_drive: "Showrooms for a test drive",
  service: "Service workshops",
};

function OutletsCard({ o }: { o: OutletList }) {
  return (
    <Card
      icon={<PinIcon className="h-4 w-4" />}
      eyebrow={OUTLET_TITLES[o.purpose]}
      aside={
        <span className="text-xs text-slate-500">
          {o.searched_near ? `Near ${o.searched_near}` : (o.region ?? o.cities.join(", "))}
        </span>
      }
    >
      {o.outlets.length === 0 && <p className="text-sm text-slate-600">{o.cities.join(", ")}</p>}
      <ul className="divide-y divide-slate-100">
        {o.outlets.map((x) => (
          <li key={x.outlet_id} className="py-2.5 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="text-sm font-semibold text-slate-900">{x.name}</span>
              {(x.sells ?? x.services) && (
                <span className="rounded bg-navy-50 px-1.5 py-0.5 text-[11px] font-medium text-navy-700">
                  {x.sells ?? x.services}
                </span>
              )}
            </div>
            <div className="mt-0.5 text-sm text-slate-600">{x.address}</div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              {x.distance_km !== undefined && <span>{x.distance_km} km away</span>}
              {x.phone && <span>{x.phone}</span>}
              <ExternalLink href={directions(x.name, x.address)}>Get directions</ExternalLink>
            </div>
          </li>
        ))}
      </ul>
      <div className="mt-3 text-xs text-slate-500">Open {o.hours}</div>
    </Card>
  );
}

function FaqCard({ f }: { f: FaqAnswer }) {
  return (
    <Card icon={<QuestionIcon className="h-4 w-4" />} eyebrow="Answer">
      <h3 className="text-base font-semibold text-slate-900">{f.question}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{f.answer}</p>
    </Card>
  );
}

function CarCard({ c }: { c: CarInfo }) {
  return (
    <Card
      icon={<CarIcon className="h-4 w-4" />}
      eyebrow={`${c.sold_at} · ${c.body_type}`}
    >
      <h3 className="text-xl font-bold text-slate-900">{c.model}</h3>
      <div className="mt-1 text-sm text-slate-600">
        Starting <span className="font-semibold text-slate-900">₹ {c.indicative_ex_showroom_price}</span>
        <span className="text-slate-500"> (indicative ex-showroom)</span>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
        <Field label="Fuel options" value={c.fuel_options.join(", ")} />
        <Field label="Seating" value={`${c.seats} seats`} />
        <div className="col-span-2">
          <Field label="Mileage" value={c.mileage} />
        </div>
      </dl>
      <p className="mt-3 text-sm text-slate-600">{c.highlights}</p>
      {c.page_url && (
        <div className="mt-3 text-sm">
          <ExternalLink href={c.page_url}>See the {c.model} on the official website</ExternalLink>
        </div>
      )}
    </Card>
  );
}

function HandoffCard({ reason }: { reason: string }) {
  return (
    <article className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:p-5">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-amber-700">
        <HeadsetIcon className="h-4 w-4" />
      </span>
      <div>
        <div className="text-sm font-semibold text-amber-900">Connecting you to a customer care advisor</div>
        <div className="mt-0.5 text-sm text-amber-900/80">{reason}</div>
      </div>
    </article>
  );
}

export function ActivityPanel({ items, animate = true }: { items: ActivityItem[]; animate?: boolean }) {
  if (items.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-navy-700 shadow-sm ring-1 ring-slate-200">
          <CalendarIcon className="h-5 w-5" />
        </span>
        <div className="text-sm font-medium text-slate-700">Nothing here yet</div>
        <div className="max-w-64 text-sm text-slate-500">
          Bookings, showroom details, car information and step-by-step guides that Riya shares will appear here.
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4 p-4 sm:p-5">
      {[...items].reverse().map((item) => (
        <div key={item.id} className={animate ? "fade-up" : undefined}>
          {item.type === "booking" && <BookingCard b={item.data} />}
          {item.type === "troubleshooting" && <GuideCard g={item.data} />}
          {item.type === "faq" && <FaqCard f={item.data} />}
          {item.type === "outlets" && <OutletsCard o={item.data} />}
          {item.type === "car_info" && <CarCard c={item.data} />}
          {item.type === "handoff" && <HandoffCard reason={item.data.reason} />}
        </div>
      ))}
    </div>
  );
}
