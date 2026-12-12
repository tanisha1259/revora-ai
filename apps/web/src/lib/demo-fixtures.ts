/**
 * Deterministic synthetic fixtures for the public demo.
 *
 * Nothing here touches the API, database, model artifacts, or the LLM. The
 * demo is a self-contained simulation and every value is labelled as such.
 */

export type DemoStatus = "confirmed" | "checked_in" | "checked_out" | "cancelled" | "no_show";

export type DemoReservation = {
  id: string;
  externalId: string;
  arrival: string;
  departure: string;
  status: DemoStatus;
  rooms: number;
  adr: number;
  segment: string;
  roomType: string;
  channel: string;
};

export type DemoKpis = {
  realizedOccupancy: number;
  bookedOccupancy: number;
  realizedAdr: number;
  bookedAdr: number;
  realizedRevpar: number;
  bookedRevpar: number;
  realizedRevenue: number;
  bookedRevenue: number;
  bookedRoomNights: number;
  cancellationRate: number;
  averageLeadTime: number;
};

export const DEMO_HOTEL = {
  name: "Harbor & Vine Hotel",
  location: "Lisbon, Portugal",
  currency: "EUR",
  roomCapacity: 120,
  timezone: "Europe/Lisbon",
  windowStart: "2026-06-01",
  windowEnd: "2026-06-30",
};

export const DEMO_RESERVATIONS: DemoReservation[] = [
  {
    id: "demo-1",
    externalId: "HV-1001",
    arrival: "2026-06-01",
    departure: "2026-06-04",
    status: "checked_out",
    rooms: 3,
    adr: 189,
    segment: "Corporate",
    roomType: "Deluxe",
    channel: "Direct",
  },
  {
    id: "demo-2",
    externalId: "HV-1002",
    arrival: "2026-06-02",
    departure: "2026-06-06",
    status: "checked_out",
    rooms: 2,
    adr: 164,
    segment: "Leisure",
    roomType: "Standard",
    channel: "Booking.com",
  },
  {
    id: "demo-3",
    externalId: "HV-1003",
    arrival: "2026-06-03",
    departure: "2026-06-07",
    status: "checked_out",
    rooms: 4,
    adr: 201,
    segment: "Group",
    roomType: "Suite",
    channel: "Direct",
  },
  {
    id: "demo-4",
    externalId: "HV-1004",
    arrival: "2026-06-05",
    departure: "2026-06-08",
    status: "checked_in",
    rooms: 2,
    adr: 176,
    segment: "Leisure",
    roomType: "Deluxe",
    channel: "Expedia",
  },
  {
    id: "demo-5",
    externalId: "HV-1005",
    arrival: "2026-06-08",
    departure: "2026-06-12",
    status: "confirmed",
    rooms: 5,
    adr: 212,
    segment: "Corporate",
    roomType: "Deluxe",
    channel: "Direct",
  },
  {
    id: "demo-6",
    externalId: "HV-1006",
    arrival: "2026-06-10",
    departure: "2026-06-14",
    status: "confirmed",
    rooms: 1,
    adr: 149,
    segment: "Leisure",
    roomType: "Standard",
    channel: "Booking.com",
  },
  {
    id: "demo-7",
    externalId: "HV-1007",
    arrival: "2026-06-12",
    departure: "2026-06-15",
    status: "confirmed",
    rooms: 3,
    adr: 194,
    segment: "Group",
    roomType: "Suite",
    channel: "Direct",
  },
  {
    id: "demo-8",
    externalId: "HV-1008",
    arrival: "2026-06-15",
    departure: "2026-06-19",
    status: "confirmed",
    rooms: 2,
    adr: 168,
    segment: "Leisure",
    roomType: "Standard",
    channel: "Expedia",
  },
  {
    id: "demo-9",
    externalId: "HV-1009",
    arrival: "2026-06-18",
    departure: "2026-06-21",
    status: "cancelled",
    rooms: 2,
    adr: 183,
    segment: "Corporate",
    roomType: "Deluxe",
    channel: "Direct",
  },
  {
    id: "demo-10",
    externalId: "HV-1010",
    arrival: "2026-06-22",
    departure: "2026-06-26",
    status: "confirmed",
    rooms: 4,
    adr: 221,
    segment: "Group",
    roomType: "Suite",
    channel: "Direct",
  },
  {
    id: "demo-11",
    externalId: "HV-1011",
    arrival: "2026-06-24",
    departure: "2026-06-27",
    status: "no_show",
    rooms: 1,
    adr: 155,
    segment: "Leisure",
    roomType: "Standard",
    channel: "Booking.com",
  },
  {
    id: "demo-12",
    externalId: "HV-1012",
    arrival: "2026-06-26",
    departure: "2026-06-30",
    status: "confirmed",
    rooms: 3,
    adr: 205,
    segment: "Corporate",
    roomType: "Deluxe",
    channel: "Direct",
  },
];

export const DEMO_FORECAST = [
  { date: "2026-06-01", forecast: 0.78, baseline: 0.71 },
  { date: "2026-06-02", forecast: 0.8, baseline: 0.72 },
  { date: "2026-06-03", forecast: 0.84, baseline: 0.74 },
  { date: "2026-06-04", forecast: 0.81, baseline: 0.73 },
  { date: "2026-06-05", forecast: 0.86, baseline: 0.76 },
  { date: "2026-06-06", forecast: 0.88, baseline: 0.77 },
  { date: "2026-06-07", forecast: 0.83, baseline: 0.75 },
  { date: "2026-06-08", forecast: 0.79, baseline: 0.72 },
  { date: "2026-06-09", forecast: 0.82, baseline: 0.74 },
  { date: "2026-06-10", forecast: 0.87, baseline: 0.78 },
  { date: "2026-06-11", forecast: 0.9, baseline: 0.8 },
  { date: "2026-06-12", forecast: 0.92, baseline: 0.81 },
  { date: "2026-06-13", forecast: 0.89, baseline: 0.79 },
  { date: "2026-06-14", forecast: 0.85, baseline: 0.77 },
];

export const DEMO_CANCELLATION_RISK = [
  { booking: "HV-1006", arrival: "2026-06-10", risk: 0.42, band: "high" as const },
  { booking: "HV-1008", arrival: "2026-06-15", risk: 0.31, band: "medium" as const },
  { booking: "HV-1005", arrival: "2026-06-08", risk: 0.12, band: "low" as const },
  { booking: "HV-1010", arrival: "2026-06-22", risk: 0.09, band: "low" as const },
];

export const DEMO_PRICING = [
  {
    date: "2026-06-10",
    roomType: "Deluxe",
    baseline: 189,
    recommended: 206,
    reason: "Forecast occupancy 87% with 4 rooms of remaining capacity.",
  },
  {
    date: "2026-06-11",
    roomType: "Deluxe",
    baseline: 189,
    recommended: 212,
    reason: "Forecast occupancy 90%; competitor rate ceiling not assumed.",
  },
  {
    date: "2026-06-12",
    roomType: "Suite",
    baseline: 245,
    recommended: 262,
    reason: "Group demand adds 3 suite nights; capacity remains constrained.",
  },
  {
    date: "2026-06-13",
    roomType: "Standard",
    baseline: 145,
    recommended: 152,
    reason: "Moderate uplift while keeping the standard tier competitive.",
  },
];

export const DEMO_CONVERSATION = [
  {
    role: "user" as const,
    text: "What should we do about the second week of June?",
  },
  {
    role: "assistant" as const,
    text: "Demand is forecast above the seasonal baseline from 10–13 June. Recommended ADR rises to €206–€212 for Deluxe rooms, conditional on 4 rooms of remaining capacity. Two reservations carry elevated cancellation risk, so incremental revenue is shown separately from existing reservations.",
    evidence: [
      "Forecast run: simulated lightgbm_v1 on 2026-05-28",
      "Pricing run: simulated deterministic_v1 for 10–13 June",
      "Cancellation risk: simulated risk_v1 on 2026-05-28",
    ],
  },
  {
    role: "assistant" as const,
    text: "I can prepare a pricing recommendation run for review. It stays advisory until an owner or admin approves it.",
    approval: "Example approval: approved by Demo Owner · simulated",
  },
];

const DAY_MS = 24 * 60 * 60 * 1000;

function daysBetween(start: string, end: string) {
  return Math.round((Date.parse(end) - Date.parse(start)) / DAY_MS);
}

function nightsInWindow(reservation: DemoReservation, start: string, end: string) {
  const from = Math.max(Date.parse(reservation.arrival), Date.parse(start));
  const to = Math.min(Date.parse(reservation.departure), Date.parse(end));
  return Math.max(0, Math.round((to - from) / DAY_MS));
}

export function computeKpis(reservations: DemoReservation[]): DemoKpis {
  const { windowStart, windowEnd, roomCapacity } = DEMO_HOTEL;
  const days = daysBetween(windowStart, windowEnd);
  const available = days * roomCapacity;
  let realizedNights = 0;
  let realizedRevenue = 0;
  let bookedNights = 0;
  let bookedRevenue = 0;
  let cancellations = 0;
  let leadTime = 0;
  let leads = 0;

  for (const reservation of reservations) {
    if (reservation.status === "cancelled" || reservation.status === "no_show") {
      cancellations += 1;
      continue;
    }
    const nights = nightsInWindow(reservation, windowStart, windowEnd);
    const revenue = nights * reservation.rooms * reservation.adr;
    bookedNights += nights * reservation.rooms;
    bookedRevenue += revenue;
    if (reservation.status === "checked_in" || reservation.status === "checked_out") {
      realizedNights += nights * reservation.rooms;
      realizedRevenue += revenue;
    }
    const arrival = Date.parse(reservation.arrival);
    const lead = Math.round((arrival - Date.parse(windowStart)) / DAY_MS);
    if (lead >= 0) {
      leadTime += lead;
      leads += 1;
    }
  }

  const safe = (value: number) => (Number.isFinite(value) ? value : 0);
  return {
    realizedOccupancy: safe(realizedNights / available),
    bookedOccupancy: safe(bookedNights / available),
    realizedAdr: safe(realizedNights ? realizedRevenue / realizedNights : 0),
    bookedAdr: safe(bookedNights ? bookedRevenue / bookedNights : 0),
    realizedRevpar: safe(realizedRevenue / available),
    bookedRevpar: safe(bookedRevenue / available),
    realizedRevenue,
    bookedRevenue,
    bookedRoomNights: bookedNights,
    cancellationRate: safe(reservations.length ? cancellations / reservations.length : 0),
    averageLeadTime: safe(leads ? leadTime / leads : 0),
  };
}

export function nextDemoId(reservations: DemoReservation[]) {
  const highest = reservations.reduce((max, reservation) => {
    const value = Number.parseInt(reservation.externalId.replace(/\D/g, ""), 10);
    return Number.isFinite(value) ? Math.max(max, value) : max;
  }, 1000);
  return highest + 1;
}
