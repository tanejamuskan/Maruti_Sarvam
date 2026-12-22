import type { ActivityItem } from "@/lib/types";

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
          "name": "Arena Demo Motors, Andheri",
          "city": "Mumbai",
          "address": "Andheri Kurla Road, Andheri East, Mumbai",
          "sells": "Arena models"
        },
        {
          "outlet_id": "MUM-N1",
          "name": "Nexa Demo Lounge, Worli",
          "city": "Mumbai",
          "address": "Dr Annie Besant Road, Worli, Mumbai",
          "sells": "Nexa models"
        },
        {
          "outlet_id": "PUN-A1",
          "name": "Arena Demo Motors, Wakad",
          "city": "Pune",
          "address": "Wakad, Pune",
          "sells": "Arena models"
        },
        {
          "outlet_id": "PUN-N1",
          "name": "Nexa Demo Lounge, Baner",
          "city": "Pune",
          "address": "Baner Road, Pune",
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
      kind: "test_drive",
      name: "Muskan",
      phone: "98XXXXXX10",
      model: "Fronx",
      city: "Bengaluru",
      outlet_name: "Nexa Demo Lounge, Whitefield",
      outlet_address: "ITPL Main Road, Whitefield, Bengaluru",
      date: "2026-12-26",
      slot: "11:00",
      status: "confirmed",
      details: { home_test_drive: true, fuel_preference: "Petrol" },
    },
  },
];
