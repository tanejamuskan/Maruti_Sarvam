export type Booking = {
  booking_id: string;
  kind: "test_drive" | "service" | "callback";
  name: string;
  phone: string;
  model: string;
  city: string;
  outlet_name: string;
  outlet_address: string;
  date: string;
  slot: string;
  status: string;
  details: Record<string, string | boolean | null>;
};

export type TroubleshootingGuide = {
  guide_id: string;
  title: string;
  severity: "low" | "medium" | "high" | "critical";
  steps: string[];
  escalate_if: string;
  recommended_service: string;
  roadside_assistance: string;
};

export type OutletList = {
  purpose: "buy" | "test_drive" | "service";
  region?: string;
  cities: string[];
  hours: string;
  outlets: { outlet_id: string; name: string; city: string; address: string; sells?: string }[];
};

export type FaqAnswer = { id: string; question: string; answer: string };

export type CarInfo = {
  model: string;
  sold_at: string;
  body_type: string;
  fuel_options: string[];
  indicative_ex_showroom_price: string;
  seats: number;
  mileage: string;
  highlights: string;
};

export type UiEvent =
  | { type: "booking"; data: Booking }
  | { type: "troubleshooting"; data: TroubleshootingGuide }
  | { type: "faq"; data: FaqAnswer }
  | { type: "outlets"; data: OutletList }
  | { type: "car_info"; data: CarInfo }
  | { type: "handoff"; data: { reason: string } }
  | { type: "language"; data: { code: string } }
  | { type: "call_ended"; data: Record<string, never> }
  | { type: "latency"; data: { e2e_latency?: number; llm_node_ttft?: number; tts_node_ttfb?: number } };

export type ActivityItem = Exclude<UiEvent, { type: "language" } | { type: "latency" } | { type: "call_ended" }> & { id: string; at: number };

export const LANGUAGES = [
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "हिंदी" },
  { code: "ta-IN", label: "தமிழ்" },
  { code: "te-IN", label: "తెలుగు" },
  { code: "kn-IN", label: "ಕನ್ನಡ" },
  { code: "mr-IN", label: "मराठी" },
  { code: "bn-IN", label: "বাংলা" },
] as const;

export const LANGUAGE_NAMES: Record<string, string> = {
  "en-IN": "English",
  "hi-IN": "Hindi",
  "ta-IN": "Tamil",
  "te-IN": "Telugu",
  "kn-IN": "Kannada",
  "mr-IN": "Marathi",
  "bn-IN": "Bengali",
  "gu-IN": "Gujarati",
  "ml-IN": "Malayalam",
  "pa-IN": "Punjabi",
  "od-IN": "Odia",
};
