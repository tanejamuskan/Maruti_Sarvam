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
    text: "Of course. I've booked a home test drive of the Fronx for Saturday, 26 December at 11 AM with Nexa Whitefield. Your booking ID is TD-7F3A21.",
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
      "cities": [
        "Mumbai",
        "Pune"
      ],
      "hours": "10 AM to 8 PM, all 7 days",
      "outlets": [
        {
          "outlet_id": "MUM-A1",
          "name": "Maruti Suzuki Arena Sai Service, Andheri East",
          "city": "Mumbai",
          "address": "Arvind Chambers, Western Express Highway, Opposite Bisleri Factory, Andheri East, Mumbai",
          "sells": "Arena models"
        },
        {
          "outlet_id": "MUM-N1",
          "name": "Nexa Sai Service, Lower Parel",
          "city": "Mumbai",
          "address": "Phoenix Mill Compound, Next To Big Bazar, 462, Senapati Bapat Marg, Lower Parel, Mumbai",
          "sells": "Nexa models"
        },
        {
          "outlet_id": "PUN-A1",
          "name": "Maruti Suzuki Arena My Car, Wakad",
          "city": "Pune",
          "address": "Sr No. 131, Mbi - Blr Highway, Near Wakad Police Station, Pune",
          "sells": "Arena models"
        },
        {
          "outlet_id": "PUN-N1",
          "name": "Nexa Excell Autovista, Baner",
          "city": "Pune",
          "address": "Survey No.98/2/A, Mauje Baner, Taluka Haveli, Pune",
          "sells": "Nexa models"
        }
      ],
      "region": "Maharashtra",
      "purpose": "buy"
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
      outlet_name: "Nexa, Whitefield",
      outlet_address: "ITPL Main Road, Whitefield, Bengaluru",
      date: "2026-12-26",
      slot: "11:00",
      status: "confirmed",
      details: { home_test_drive: true, home_address: "Flat 402, Prestige Apartments, Whitefield", fuel_preference: "Petrol" },
    },
  },
];
