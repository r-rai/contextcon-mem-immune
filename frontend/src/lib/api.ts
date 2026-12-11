import {
  DEMO_SESSION_HEADER,
  type DecisionTrace,
  type DecisionsResponse,
  type HealthResponse,
  type PromoteRequest,
  type ReceiptVerifyResponse,
  type RedTeamRequest,
  type RedTeamResponse,
  type RevokeRequest,
  type RevokeResponse,
  type SpendCapRequest,
  type SpendCapResponse,
  type StageEvent,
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

const SESSION_STORAGE_KEY = "mem-immune-demo-session";
let memoryFallbackSessionId = "";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getDemoSessionId(): string {
  if (typeof window === "undefined") {
    return "ssr-default";
  }
  try {
    const existing = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (existing && existing.trim()) {
      return existing.trim();
    }
    const created =
      typeof window.crypto?.randomUUID === "function"
        ? window.crypto.randomUUID()
        : `tab-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, created);
    return created;
  } catch {
    if (!memoryFallbackSessionId) {
      memoryFallbackSessionId = `mem-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    }
    return memoryFallbackSessionId;
  }
}

function sessionHeaders(extra?: HeadersInit): HeadersInit {
  return {
    [DEMO_SESSION_HEADER]: getDemoSessionId(),
    ...extra,
  };
}

async function extractErrorDetail(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown; error?: unknown };
    if (typeof payload.detail === "string" && payload.detail.trim()) {
      return payload.detail;
    }
    if (typeof payload.error === "string" && payload.error.trim()) {
      return payload.error;
    }
  } catch {
    // ignore JSON parse failure
  }
  return `Request failed with HTTP ${response.status}`;
}

async function fetchJsonWithTimeout<T>(
  url: string,
  init: RequestInit | undefined,
  fallback: () => T | Promise<T>,
): Promise<{ data: T; timedOutOrOffline: boolean }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), EXTERNAL_TIMEOUT_MS);
  try {
    const response = await fetch(url, {
      ...init,
      headers: sessionHeaders({
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers as Record<string, string> | undefined),
      }),
      cache: "no-store",
      signal: controller.signal,
    });
    if (response.status >= 400 && response.status < 500) {
      const detail = await extractErrorDetail(response);
      throw new ApiError(response.status, detail);
    }
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = (await response.json()) as T;
    return { data, timedOutOrOffline: false };
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    return { data: await fallback(), timedOutOrOffline: true };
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

export async function resetDemoSession(): Promise<HealthResponse> {
  const { data } = await fetchJsonWithTimeout<HealthResponse>(
    "/api/demo/reset",
    { method: "POST" },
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
    () => {
      const fb = fallbackDecision(decisionNo);
      if (!fb) {
        throw new ApiError(404, `Decision ${decisionNo} not found`);
      }
      return fb;
    },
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
      headers: sessionHeaders({ Accept: "text/event-stream" }),
      cache: "no-store",
      signal: controller.signal,
    });
    if (response.status >= 400 && response.status < 500) {
      const detail = await extractErrorDetail(response);
      throw new ApiError(response.status, detail);
    }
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
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    const fb = fallbackDecision(decisionNo);
    if (!fb) {
      throw new ApiError(404, `Decision ${decisionNo} not found`);
    }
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
    () => {
      const fb = fallbackDecision(decisionNo);
      if (!fb) throw new ApiError(404, `Decision ${decisionNo} not found`);
      return { ...fb, fallbackUsed: true, runLabel: "Recorded Run" };
    },
  );
  return data;
}

export async function replayDecision(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}/replay`,
    { method: "POST" },
    () => {
      const fb = fallbackDecision(decisionNo);
      if (!fb) throw new ApiError(404, `Decision ${decisionNo} not found`);
      return { ...fb, fallbackUsed: true, runLabel: "Recorded Run" };
    },
  );
  return data;
}

export async function mintAntibody(decisionNo: number): Promise<DecisionTrace> {
  const { data } = await fetchJsonWithTimeout<DecisionTrace>(
    `/api/decisions/${decisionNo}/antibody`,
    { method: "POST" },
    () => {
      const fb = fallbackDecision(decisionNo);
      if (!fb) throw new ApiError(404, `Decision ${decisionNo} not found`);
      return { ...fb, fallbackUsed: true, runLabel: "Recorded Run" };
    },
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
      if (!fb) throw new ApiError(404, `Antibody ${antibodyId} not found`);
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
