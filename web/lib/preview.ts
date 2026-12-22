import type { ActivityItem } from "@/lib/types";

export type TranscriptLine = { id: string; speaker: "user" | "agent"; text: string };

export const PREVIEW_TRANSCRIPT: TranscriptLine[] = [
  { id: "t1", speaker: "agent", text: "Namaste! I'm Riya from Maruti Suzuki. How can I help you today?" },
  {
    id: "t2",
    speaker: "user",
    text: "Hi Riya, I'd like a test drive of the Fronx in Bengaluru this Saturday. Can someone bring it home?",
  },
  {
    id: "t3",
    speaker: "agent",
    text: "Of course. I've booked a home test drive of the Fronx for Saturday, 26 December at 11 AM with Nexa Varun Motors on White Field Road. Your booking ID is TD-7F3A21.",
  },
  { id: "t4", speaker: "user", text: "Thank you. Aur meri purani car ka AC theek se cool nahi kar raha, kya karun?" },
  {
    id: "t5",
    speaker: "agent",
    text: "Koi baat nahi. Pehle AC ka temperature sabse kam par set kijiye aur recirculation mode on kijiye. Maine poori guide aapki screen par bhej di hai.",
  },
];

export const PREVIEW_ITEMS: ActivityItem[] = [
  {
    id: "p0",
    at: -1,
    type: "outlets",
    data: {
      searched_near: "Whitefield, Bengaluru",
      cities: ["Bengaluru"],
      hours: "10 AM to 9 PM, all 7 days",
      outlets: [
        {
          outlet_id: "S-02NO-02-000A",
          name: "Nexa Varun Motors, White Field Road",
          city: "Bengaluru",
          address: "Plot No.2Ca Of Survey No.26, Doddanakkundi Industrial Area, Phase-2, White Field Road, Bangalore, Karnataka 560037",
          distance_km: 5.4,
          phone: "73378 34564",
          sells: "Nexa models",
        },
        {
          outlet_id: "S-02NC-02-000A",
          name: "Nexa Bimal Auto Agency, Doddanekkundi",
          city: "Bengaluru",
          address: "2, Mahadevpura, Outer Ring Road, Marathalli, Bangalore, Karnataka 560048",
          distance_km: 6.3,
          phone: "97422 69135",
          sells: "Nexa models",
        },
        {
          outlet_id: "S-02NK-02-000A",
          name: "Nexa Pratham Motors, Sarjapur Road",
          city: "Bengaluru",
          address: "119-120, Beside Indian Oil Petrol Bunk, Sarjapur Main Road, Carmelram, Bangalore, Karnataka 560035",
          distance_km: 9,
          phone: "90084 55550",
          sells: "Nexa models",
        },
      ],
      purpose: "test_drive",
    },
  },
  {
    id: "p1",
    at: 0,
    type: "car_info",
    data: {
      model: "Fronx",
      sold_at: "Nexa",
      body_type: "Crossover",
      fuel_options: ["Petrol", "Turbo Petrol", "CNG"],
      indicative_ex_showroom_price: "7.5 to 13.0 lakh rupees",
      seats: 5,
      mileage: "20-22 km/l petrol, ~28 km/kg CNG",
      highlights: "Coupe-SUV styling, 1.0L turbo Boosterjet option",
      page_url: "https://www.nexaexperience.com/fronx",
    },
  },
  {
    id: "p2",
    at: 1,
    type: "troubleshooting",
    data: {
      guide_id: "ac-not-cooling",
      title: "AC not cooling",
      severity: "low",
      steps: [
        "Make sure the AC button light is on and the temperature is set to the lowest.",
        "Switch to recirculation mode for faster cooling.",
        "Increase the fan speed; weak airflow usually means a clogged cabin air filter.",
      ],
      escalate_if: "the AC blows warm air even at full settings.",
      recommended_service: "AC service",
      roadside_assistance: "1800 102 1800",
    },
  },
  {
    id: "p3",
    at: 2,
    type: "booking",
    data: {
      booking_id: "TD-7F3A21",
      kind: "home_test_drive",
      name: "Muskan",
      phone: "98XXXXXX10",
      model: "Fronx",
      city: "Bengaluru",
      outlet_name: "Nexa Varun Motors, White Field Road",
      outlet_address: "Plot No.2Ca Of Survey No.26, Doddanakkundi Industrial Area, Phase-2, White Field Road, Bangalore, Karnataka 560037",
      date: "2026-12-26",
      slot: "11:00",
      status: "confirmed",
      details: { home_test_drive: true, home_address: "Flat 402, Prestige Apartments, Whitefield", fuel_preference: "Petrol" },
    },
  },
];
