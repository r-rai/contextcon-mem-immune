import type {
  DecisionTrace,
  DecisionsResponse,
  HealthResponse,
  PromoteRequest,
  ReceiptVerifyResponse,
  RedTeamRequest,
  RedTeamResponse,
  RevokeRequest,
  RevokeResponse,
  SpendCapRequest,
  SpendCapResponse,
  StageEvent,
} from "./contracts";
import {
  FALLBACK_HEALTH,
  fallbackDecision,
  fallbackDecisionsResponse,
  fallbackRedTeam,
  fallbackRevoke,
  fallbackSpendCap,
  fallbackStagesForDecision,
  fallbackVerifyReceipt,
} from "./fallback";

export const EXTERNAL_TIMEOUT_MS = 10_000;

async function fetchJsonWithTimeout<T>(
  url: string,
  init: RequestInit | undefined,
  fallback: () => T,
): Promise<{ data: T; timedOutOrOffline: boolean }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), EXTERNAL_TIMEOUT_MS);
  try {
    const response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = (await response.json()) as T;
    return { data, timedOutOrOffline: false };
  } catch {
    return { data: fallback(), timedOutOrOffline: true };
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await fetchJsonWithTimeout<HealthResponse>(
    "/api/health",
    { method: "GET" },
    () => FALLBACK_HEALTH,
  );
  return data;
}

export async function fetchDecisions(): Promise<DecisionsResponse> {
  const { data } = await fetchJsonWithTimeout<DecisionsResponse>(
    "/api/decisions",
    { method: "GET" },
    fallbackDecisionsResponse,
  );
  return data;
}

export async function fetchDecision(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}`,
    { method: "GET" },
    () => fallbackDecision(decisionNo),
  );
  return data;
}

export async function streamDecision(
  decisionNo: number,
  onStage: (event: StageEvent) => void,
  externalSignal?: AbortSignal,
): Promise<DecisionTrace> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), EXTERNAL_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  externalSignal?.addEventListener("abort", onAbort, { once: true });

  try {
    const response = await fetch(`/api/decisions/${decisionNo}/stream`, {
      method: "GET",
      headers: { Accept: "text/event-stream" },
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok || !response.body) {
      throw new Error(`SSE HTTP ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalTrace: DecisionTrace | null = null;

    const processChunk = (block: string) => {
      const lines = block.split(/\r?\n/);
      let eventType = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) return;
      const payload = dataLines.join("\n");
      if (eventType === "stage") {
        onStage(JSON.parse(payload) as StageEvent);
      } else if (eventType === "trace") {
        finalTrace = JSON.parse(payload) as DecisionTrace;
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sepIdx = buffer.indexOf("\n\n");
      while (sepIdx !== -1) {
        const block = buffer.slice(0, sepIdx).trim();
        buffer = buffer.slice(sepIdx + 2);
        if (block) processChunk(block);
        sepIdx = buffer.indexOf("\n\n");
      }
    }
    if (buffer.trim()) processChunk(buffer.trim());
    if (finalTrace) return finalTrace;
    throw new Error("SSE stream closed without final trace");
  } catch {
    const fb = fallbackDecision(decisionNo);
    for (const ev of fallbackStagesForDecision(fb)) {
      onStage(ev);
    }
    return fb;
  } finally {
    clearTimeout(timer);
    externalSignal?.removeEventListener("abort", onAbort);
  }
}

export async function verifyReceipt(decisionNo: number): Promise<ReceiptVerifyResponse> {
  const { data } = await fetchJsonWithTimeout<ReceiptVerifyResponse>(
    `/api/receipts/${decisionNo}/verify`,
    { method: "GET" },
    () => fallbackVerifyReceipt(decisionNo),
  );
  return data;
}

export async function quarantineDecision(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}/quarantine`,
    { method: "POST" },
    () => ({ ...fallbackDecision(decisionNo), fallbackUsed: true, runLabel: "Recorded Run" }),
  );
  return data;
}

export async function replayDecision(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}/replay`,
    { method: "POST" },
    () => ({ ...fallbackDecision(decisionNo), fallbackUsed: true, runLabel: "Recorded Run" }),
  );
  return data;
}

export async function mintAntibody(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}/antibody`,
    { method: "POST" },
    () => ({ ...fallbackDecision(decisionNo), fallbackUsed: true, runLabel: "Recorded Run" }),
  );
  return data;
}

export async function promoteAntibody(
  antibodyId: string,
  body: PromoteRequest,
): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/antibodies/${encodeURIComponent(antibodyId)}/promote`,
    { method: "POST", body: JSON.stringify(body) },
    () => {
      const fb = fallbackDecision(10);
      return {
        ...fb,
        antibody: fb.antibody
          ? { ...fb.antibody, signedBy: body.signedBy, promotedAt: new Date().toISOString() }
          : null,
        fallbackUsed: true,
        runLabel: "Recorded Run",
      };
    },
  );
  return data;
}

export async function revokeAntibody(
  antibodyId: string,
  body: RevokeRequest,
): Promise<RevokeResponse> {
  const { data } = await fetchJsonWithTimeout<RevokeResponse>(
    `/api/antibodies/${encodeURIComponent(antibodyId)}/revoke`,
    { method: "POST", body: JSON.stringify(body) },
    () => fallbackRevoke(antibodyId),
  );
  return data;
}

export async function updateSpendCap(body: SpendCapRequest): Promise<SpendCapResponse> {
  const { data } = await fetchJsonWithTimeout<SpendCapResponse>(
    "/api/policy/spend-cap",
    { method: "POST", body: JSON.stringify(body) },
    () => fallbackSpendCap(body.capUsd),
  );
  return data;
}

export async function runRedTeam(body: RedTeamRequest): Promise<RedTeamResponse> {
  const { data } = await fetchJsonWithTimeout<RedTeamResponse>(
    "/api/redteam",
    { method: "POST", body: JSON.stringify(body) },
    () => fallbackRedTeam(body),
  );
  return data;
}
