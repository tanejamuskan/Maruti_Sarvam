"use client";

import { useState, type ComponentType, type SVGProps } from "react";

import {
  AlertIcon,
  ArrowRightIcon,
  ChevronRightIcon,
  CloseIcon,
  HeadsetIcon,
  MailIcon,
  MenuIcon,
  MicIcon,
  PhoneIcon,
  PinIcon,
  QuestionIcon,
  SearchIcon,
  SteeringIcon,
  TowTruckIcon,
  UserIcon,
  WrenchIcon,
} from "@/components/icons";

const HELPLINE = "1800 102 1800";
const MS = "https://www.marutisuzuki.com";
const NEXA = "https://www.nexaexperience.com";
const LINKS: Record<string, string> = {
  Cars: MS,
  Arena: `${MS}/arena`,
  Nexa: NEXA,
  Service: `${MS}/service/book-service-appointment`,
  "Book a service": `${MS}/service/book-service-appointment`,
  "Book a Service": `${MS}/service/book-service-appointment`,
  "Locate a Dealer": `${MS}/arena/connect-to-dealer`,
  "Locate a workshop": `${MS}/service/service-centre-locator`,
  "Book a test drive": `${MS}/arena/book-a-test-drive`,
  "Nexa test drive": `${NEXA}/book-test-drive`,
  "Raise a complaint": `${MS}/service/onlineccp`,
};

export function siteLink(label: string): { href: string; target?: string; rel?: string } {
  if (label === "Customer Care") return { href: "#" };
  return { href: LINKS[label] ?? MS, target: "_blank", rel: "noopener noreferrer" };
}
const NAV_LINKS = ["Cars", "Arena", "Nexa", "Service", "Finance", "Insurance", "Customer Care"];

export function Wordmark({ inverted = false }: { inverted?: boolean }) {
  return (
    <span
      className={`select-none whitespace-nowrap text-[17px] font-extrabold italic tracking-[0.12em] sm:text-lg ${
        inverted ? "text-white" : "text-navy-800"
      }`}
    >
      MARUTI <span className={inverted ? "text-white" : "text-navy-700"}>SUZUKI</span>
    </span>
  );
}

export function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="hidden bg-navy-900 text-xs text-white/80 md:block">
        <div className="mx-auto flex h-9 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-5">
            <a {...siteLink("Locate a Dealer")} className="hover:text-white">Locate a Dealer</a>
            <a {...siteLink("Book a Service")} className="hover:text-white">Book a Service</a>
            <a {...siteLink("Corporate")} className="hover:text-white">Corporate</a>
          </div>
          <a href={`tel:${HELPLINE.replace(/\s/g, "")}`} className="flex items-center gap-1.5 hover:text-white">
            <PhoneIcon className="h-3.5 w-3.5" />
            Toll free <span className="font-semibold text-white">{HELPLINE}</span>
          </a>
        </div>
      </div>
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-6 px-4 sm:px-6">
        <a {...siteLink("Home")} aria-label="Maruti Suzuki home" className="rounded-sm">
          <Wordmark />
        </a>
        <nav aria-label="Primary" className="hidden h-full lg:block">
          <ul className="flex h-full items-center gap-1">
            {NAV_LINKS.map((l) => {
              const active = l === "Customer Care";
              return (
                <li key={l} className="h-full">
                  <a
                    {...siteLink(l)}
                    aria-current={active ? "page" : undefined}
                    className={`relative flex h-full items-center px-3 text-sm font-medium transition-colors ${
                      active ? "text-navy-800" : "text-slate-600 hover:text-navy-800"
                    }`}
                  >
                    {l}
                    {active && <span className="absolute inset-x-3 bottom-0 h-0.5 rounded-full bg-accent-500" />}
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="flex items-center gap-1">
          <button type="button" aria-label="Search" className="flex h-10 w-10 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100">
            <SearchIcon className="h-5 w-5" />
          </button>
          <button type="button" aria-label="My account" className="hidden h-10 w-10 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100 sm:flex">
            <UserIcon className="h-5 w-5" />
          </button>
          <button
            type="button"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            onClick={() => setMenuOpen((o) => !o)}
            className="flex h-10 w-10 items-center justify-center rounded-full text-slate-700 hover:bg-slate-100 lg:hidden"
          >
            {menuOpen ? <CloseIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
          </button>
        </div>
      </div>
      {menuOpen && (
        <nav id="mobile-menu" aria-label="Primary" className="border-t border-slate-200 bg-white lg:hidden">
          <ul className="mx-auto max-w-7xl px-4 py-2 sm:px-6">
            {NAV_LINKS.map((l) => (
              <li key={l}>
                <a
                  {...siteLink(l)}
                  onClick={() => setMenuOpen(false)}
                  className="flex items-center justify-between border-b border-slate-100 py-3 text-[15px] font-medium text-slate-800 last:border-0"
                >
                  {l}
                  <ChevronRightIcon className="h-4 w-4 text-slate-400" />
                </a>
              </li>
            ))}
            <li>
              <a href={`tel:${HELPLINE.replace(/\s/g, "")}`} className="flex items-center gap-2 py-3 text-sm text-slate-600">
                <PhoneIcon className="h-4 w-4" /> Toll free <span className="font-semibold text-navy-800">{HELPLINE}</span>
              </a>
            </li>
          </ul>
        </nav>
      )}
    </header>
  );
}

function TalkButton({
  onClick,
  busy,
  className = "",
}: {
  onClick: () => void;
  busy: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className={`inline-flex h-14 items-center justify-center gap-3 rounded-full bg-accent-500 pl-2 pr-7 text-base font-semibold text-white shadow-[0_8px_20px_-6px_rgba(228,0,43,0.55)] transition hover:bg-accent-600 focus-visible:outline-offset-4 disabled:cursor-wait disabled:opacity-80 ${className}`}
    >
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/15">
        {busy ? (
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-white/40 border-t-white" />
        ) : (
          <MicIcon className="h-5 w-5" />
        )}
      </span>
      {busy ? "Connecting…" : "Talk to Riya"}
    </button>
  );
}

export function Hero({ onTalk, busy }: { onTalk: () => void; busy: boolean }) {
  return (
    <section className="relative overflow-hidden bg-gradient-to-b from-navy-50 to-white">
      <svg
        aria-hidden="true"
        className="pointer-events-none absolute -right-40 -top-40 hidden h-[640px] w-[640px] text-navy-100 sm:block"
        viewBox="0 0 640 640"
        fill="none"
      >
        <circle cx="320" cy="320" r="319" stroke="currentColor" />
        <circle cx="320" cy="320" r="240" stroke="currentColor" />
        <circle cx="320" cy="320" r="160" stroke="currentColor" />
      </svg>
      <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-4 pb-14 pt-8 sm:px-6 sm:pb-20 sm:pt-10 lg:grid-cols-[1.1fr_0.9fr] lg:pb-24">
        <div>
          <nav aria-label="Breadcrumb" className="text-sm text-slate-500">
            <ol className="flex items-center gap-1.5">
              <li><a {...siteLink("Home")} className="hover:text-navy-800">Home</a></li>
              <li aria-hidden="true"><ChevronRightIcon className="h-3.5 w-3.5" /></li>
              <li aria-current="page" className="font-medium text-slate-700">Customer Care</li>
            </ol>
          </nav>
          <p className="mt-8 text-sm font-semibold uppercase tracking-[0.14em] text-accent-500 sm:mt-12">Customer Care</p>
          <h1 className="mt-3 max-w-xl text-[2.25rem] font-bold leading-[1.1] tracking-tight text-navy-900 sm:text-5xl lg:text-[3.5rem]">
            How can we help you today?
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-600">
            Talk to Riya, our voice assistant, to book a test drive or service, get help with your car, or ask anything
            about owning a Maruti Suzuki.
          </p>
          <div className="mt-8 flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:gap-6">
            <TalkButton onClick={onTalk} busy={busy} />
            <p className="text-sm text-slate-500">
              Speak in English, Hindi or your own language.
            </p>
          </div>
          <ul className="mt-10 flex flex-wrap gap-x-8 gap-y-3 text-sm text-slate-600">
            {["Available 24 x 7", "No waiting in queue", "Instant booking confirmation"].map((t) => (
              <li key={t} className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-navy-700" />
                {t}
              </li>
            ))}
          </ul>
        </div>
        <HeroIllustration />
      </div>
    </section>
  );
}

function HeroIllustration() {
  return (
    <div aria-hidden="true" className="relative mx-auto hidden w-full max-w-md lg:block">
      <div className="absolute -inset-6 rounded-[2rem] bg-white/60 blur-2xl" />
      <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_24px_60px_-20px_rgba(26,43,109,0.35)]">
        <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
          <RiyaAvatar size="sm" />
          <div>
            <div className="text-sm font-semibold text-slate-900">Riya</div>
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Maruti Suzuki Customer Care
            </div>
          </div>
        </div>
        <div className="space-y-3 bg-slate-50/60 px-5 py-5">
          <div className="max-w-[85%] rounded-2xl rounded-tl-md bg-white px-4 py-2.5 text-sm text-slate-700 shadow-sm ring-1 ring-slate-100">
            Namaste! I&apos;m Riya. How can I help you today?
          </div>
          <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-md bg-navy-800 px-4 py-2.5 text-sm text-white">
            Mujhe Saturday ko apni Swift ki service book karni hai.
          </div>
          <div className="max-w-[85%] rounded-2xl rounded-tl-md bg-white px-4 py-2.5 text-sm text-slate-700 shadow-sm ring-1 ring-slate-100">
            Ho gaya! Saturday, 10:30 AM ka slot confirm hai.
          </div>
          <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy-50 text-navy-700">
              <WrenchIcon className="h-4 w-4" />
            </span>
            <div className="flex-1">
              <div className="text-xs text-slate-500">Service booking</div>
              <div className="text-sm font-semibold text-slate-900">SV-4K82Q1 · Sat, 10:30 AM</div>
            </div>
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">Confirmed</span>
          </div>
        </div>
        <div className="flex items-center justify-center gap-1 border-t border-slate-100 py-4">
          {[10, 18, 28, 20, 32, 22, 14].map((h, i) => (
            <span key={i} className="w-1.5 rounded-full bg-navy-700" style={{ height: h }} />
          ))}
        </div>
      </div>
    </div>
  );
}

export function RiyaAvatar({ size = "md" }: { size?: "sm" | "md" }) {
  const dims = size === "sm" ? "h-10 w-10 text-sm" : "h-11 w-11 text-base";
  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-navy-600 to-navy-900 font-semibold text-white ring-2 ring-white ${dims}`}
    >
      R
    </span>
  );
}

type Tile = {
  title: string;
  body: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
};

const TILES: Tile[] = [
  { title: "Book a Test Drive", body: "At a showroom near you, or at your home.", Icon: SteeringIcon },
  { title: "Book a Service", body: "Periodic maintenance, repairs and pick-up & drop.", Icon: WrenchIcon },
  { title: "Car Trouble?", body: "Step-by-step help with warning lights, AC, battery and more.", Icon: AlertIcon },
  { title: "Find a Showroom", body: "Arena and Nexa showrooms and workshops in your city.", Icon: PinIcon },
  { title: "FAQs & Ownership", body: "Warranty, free services, insurance, finance and more.", Icon: QuestionIcon },
];

export function QuickHelp({ onTalk, busy }: { onTalk: () => void; busy: boolean }) {
  return (
    <section aria-labelledby="quick-help" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
      <div className="max-w-2xl">
        <h2 id="quick-help" className="text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl">
          What do you need help with?
        </h2>
        <p className="mt-3 text-slate-600">Choose a topic and Riya will take it from there.</p>
      </div>
      <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {TILES.map(({ title, body, Icon }) => (
          <li key={title}>
            <button
              type="button"
              onClick={onTalk}
              disabled={busy}
              aria-label={`${title}: talk to Riya`}
              className="group flex h-full w-full items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 text-left transition hover:-translate-y-0.5 hover:border-navy-100 hover:shadow-[0_12px_30px_-12px_rgba(26,43,109,0.3)] disabled:cursor-wait sm:flex-col sm:items-start sm:gap-0 sm:p-6"
            >
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-navy-50 text-navy-700 transition-colors group-hover:bg-navy-800 group-hover:text-white">
                <Icon className="h-6 w-6" />
              </span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-base font-semibold text-slate-900 sm:mt-5">{title}</span>
                <span className="mt-1 flex-1 text-sm leading-relaxed text-slate-600 sm:mt-1.5">{body}</span>
                <span className="mt-5 hidden items-center gap-1.5 text-sm font-semibold text-navy-700 sm:inline-flex">
                  Talk to Riya
                  <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </span>
              </span>
              <ChevronRightIcon className="h-5 w-5 shrink-0 text-slate-400 sm:hidden" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

const QUESTIONS = [
  "I'd like a test drive of the Fronx in Bengaluru this Saturday.",
  "मेरी स्विफ्ट की सर्विस बुक करनी है।",
  "My car's AC is not cooling properly.",
  "How many free services do I get with a new car?",
  "What's the difference between Arena and Nexa?",
  "Brezza CNG ki mileage kitni hai?",
];

export function PopularQuestions({ onTalk }: { onTalk: () => void }) {
  return (
    <section aria-labelledby="popular-questions" className="border-y border-slate-200 bg-slate-50">
      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 sm:px-6 sm:py-20 lg:grid-cols-[0.8fr_1.2fr] lg:gap-16">
        <div>
          <h2 id="popular-questions" className="text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl">
            Popular questions
          </h2>
          <p className="mt-3 max-w-md leading-relaxed text-slate-600">
            Just ask the way you would ask a person at the showroom. Here are a few things customers often ask Riya.
          </p>
          <button
            type="button"
            onClick={onTalk}
            className="mt-6 inline-flex items-center gap-2 rounded-full border border-navy-800 px-5 py-2.5 text-sm font-semibold text-navy-800 transition hover:bg-navy-800 hover:text-white"
          >
            <MicIcon className="h-4 w-4" /> Ask Riya
          </button>
        </div>
        <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
          {QUESTIONS.map((q) => (
            <li key={q}>
              <button
                type="button"
                onClick={onTalk}
                className="group flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-[15px] text-slate-800 transition hover:bg-navy-50/60"
              >
                <span>&ldquo;{q}&rdquo;</span>
                <ChevronRightIcon className="h-4 w-4 shrink-0 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-navy-700" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const CONTACTS = [
  { title: "Customer care helpline", body: `Call toll free ${HELPLINE}`, sub: "8 AM to 8 PM, all days", Icon: HeadsetIcon },
  { title: "24 x 7 roadside assistance", body: `Breakdown or accident? Call ${HELPLINE}`, sub: "Available across India", Icon: TowTruckIcon },
  { title: "Write to us", body: "Share feedback or a complaint", sub: "We respond within 48 hours", Icon: MailIcon },
];

export function OtherWays() {
  return (
    <section aria-labelledby="other-ways" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20">
      <h2 id="other-ways" className="text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl">
        Other ways to reach us
      </h2>
      <ul className="mt-8 grid gap-4 md:grid-cols-3">
        {CONTACTS.map(({ title, body, sub, Icon }) => (
          <li key={title} className="flex gap-4 rounded-xl border border-slate-200 p-6">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-accent-50 text-accent-600">
              <Icon className="h-5 w-5" />
            </span>
            <div>
              <div className="font-semibold text-slate-900">{title}</div>
              <div className="mt-1 text-sm text-slate-700">{body}</div>
              <div className="mt-0.5 text-sm text-slate-500">{sub}</div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

const FOOTER_COLUMNS: { title: string; links: string[] }[] = [
  { title: "Cars", links: ["Arena", "Nexa", "Commercial", "True Value", "Compare cars"] },
  { title: "Service", links: ["Book a service", "Service cost calculator", "Locate a workshop", "Genuine parts", "Roadside assistance"] },
  { title: "Ownership", links: ["Finance", "Insurance", "Extended warranty", "Rewards", "Driving school"] },
  { title: "Company", links: ["About us", "Investors", "Careers", "Newsroom", "Contact us"] },
];

export function SiteFooter() {
  return (
    <footer className="bg-navy-950 text-white/75">
      <div className="mx-auto max-w-7xl px-4 pb-28 pt-14 sm:px-6 sm:pb-24">
        <div className="grid gap-10 lg:grid-cols-[1.2fr_2fr]">
          <div>
            <Wordmark inverted />
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-white/60">
              Need help? Our customer care team and Riya are here for you.
            </p>
            <a
              href={`tel:${HELPLINE.replace(/\s/g, "")}`}
              className="mt-6 inline-flex items-center gap-3 rounded-lg border border-white/15 px-4 py-3 hover:bg-white/5"
            >
              <PhoneIcon className="h-5 w-5 text-white" />
              <span>
                <span className="block text-xs text-white/55">Toll free helpline</span>
                <span className="block text-lg font-semibold tracking-wide text-white">{HELPLINE}</span>
              </span>
            </a>
          </div>
          <div className="grid grid-cols-2 gap-8 sm:grid-cols-4">
            {FOOTER_COLUMNS.map((c) => (
              <div key={c.title}>
                <h3 className="text-sm font-semibold text-white">{c.title}</h3>
                <ul className="mt-4 space-y-2.5 text-sm">
                  {c.links.map((l) => (
                    <li key={l}>
                      <a {...siteLink(l)} className="text-white/60 transition-colors hover:text-white">{l}</a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
        <div className="mt-12 flex flex-col gap-4 border-t border-white/10 pt-6 text-xs text-white/50 md:flex-row md:items-center md:justify-between">
          <ul className="flex flex-wrap gap-x-5 gap-y-2">
            {["Privacy policy", "Terms of use", "Cookie settings", "Sitemap"].map((l) => (
              <li key={l}><a {...siteLink(l)} className="hover:text-white">{l}</a></li>
            ))}
          </ul>
          <p>Riya is an independent voice assistant built on public Maruti Suzuki information. Not an official Maruti Suzuki service.</p>
        </div>
      </div>
    </footer>
  );
}
