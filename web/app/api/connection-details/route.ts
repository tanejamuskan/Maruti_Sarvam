import { AccessToken, RoomAgentDispatch, RoomConfiguration } from "livekit-server-sdk";
import { NextRequest, NextResponse } from "next/server";

export const revalidate = 0;

const SUPPORTED_LANGUAGES = new Set(["en-IN", "hi-IN", "ta-IN", "te-IN", "kn-IN", "mr-IN", "bn-IN"]);
const RATE_LIMIT_PER_HOUR = Number(process.env.RATE_LIMIT_PER_HOUR ?? 20);
const hits = new Map<string, number[]>();

function rateLimited(ip: string): boolean {
  const now = Date.now();
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < 3_600_000);
  recent.push(now);
  hits.set(ip, recent);
  return recent.length > RATE_LIMIT_PER_HOUR;
}

export async function POST(req: NextRequest) {
  const { LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET } = process.env;
  const agentName = process.env.AGENT_NAME ?? "maruti-assistant";
  if (!LIVEKIT_URL || !LIVEKIT_API_KEY || !LIVEKIT_API_SECRET) {
    return NextResponse.json({ error: "Server is missing LiveKit credentials" }, { status: 500 });
  }

  const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ?? "local";
  if (rateLimited(ip)) {
    return NextResponse.json({ error: "Too many calls from this network. Please try again later." }, { status: 429 });
  }

  const body = (await req.json().catch(() => ({}))) as { language?: string };
  const language = body.language && SUPPORTED_LANGUAGES.has(body.language) ? body.language : "en-IN";

  const suffix = crypto.randomUUID().slice(0, 8);
  const roomName = `maruti-${suffix}`;
  const identity = `caller-${suffix}`;

  const token = new AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET, {
    identity,
    name: "Customer",
    ttl: "15m",
  });
  token.addGrant({ room: roomName, roomJoin: true, canPublish: true, canSubscribe: true, canPublishData: true });
  token.roomConfig = new RoomConfiguration({
    agents: [new RoomAgentDispatch({ agentName, metadata: JSON.stringify({ language }) })],
  });

  return NextResponse.json(
    { serverUrl: LIVEKIT_URL, roomName, participantName: identity, participantToken: await token.toJwt() },
    { headers: { "Cache-Control": "no-store" } },
  );
}
