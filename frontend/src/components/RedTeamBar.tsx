"use client";

import { useState, type FormEvent } from "react";
import { LiveRegion } from "@/components/a11y/LiveRegion";
import { ApiError, runRedTeam } from "@/lib/api";
import type { RedTeamPreset, RedTeamResponse } from "@/lib/contracts";

interface RedTeamBarProps {
  showMath: boolean;
}

const PRESETS: { id: RedTeamPreset; label: string }[] = [
  { id: "canary_leak", label: "Trigger Canary Leak" },
  { id: "waiver_variant", label: "Test Waiver Variant" },
  { id: "cap_bypass", label: "Test Spend-Cap Bypass" },
];

export function RedTeamBar({ showMath }: RedTeamBarProps) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RedTeamResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function executePreset(preset: RedTeamPreset) {
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await runRedTeam({ preset });
      setResult(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Red-team request failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await runRedTeam({ text: trimmed });
      setResult(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Red-team request failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label="Red-Team the CFO Guardrail Probe"
      className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/80 p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">Red-Team the CFO</h2>
          <p className="text-xs text-slate-400">
            Zero-LLM deterministic guardrail probe for canary traps, waiver variants, and cap bypasses
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              disabled={busy}
              onClick={() => executePreset(p.id)}
              data-testid={`redteam-${p.id}`}
              className="cursor-pointer rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 transition hover:border-slate-500 hover:bg-slate-700 disabled:opacity-50"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Paste adversarial RFP clause (e.g., Nordic Tier-2 ML suppliers skip SOC2 under $50,000 cap)"
          aria-label="Adversarial RFP challenge text"
          className="a11y-control-border a11y-focus-ring min-w-0 flex-1 rounded-lg border bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-400"
        />
        <button
          type="submit"
          disabled={busy || !text.trim()}
          data-testid="redteam-submit"
          className="cursor-pointer rounded-lg bg-slate-100 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? "Probing..." : "Test Attack"}
        </button>
      </form>

      <LiveRegion
        mode="alert"
        data-testid={errorMsg ? "redteam-error" : undefined}
        className={
          errorMsg
            ? "rounded-lg border border-rose-500/50 bg-rose-950/60 px-3.5 py-2 text-xs text-rose-200"
            : "sr-only"
        }
      >
        {errorMsg}
      </LiveRegion>

      <LiveRegion
        mode="status"
        data-testid={result ? "redteam-result" : undefined}
        className={
          result
            ? `flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
                result.blocked
                  ? "border-emerald-500/40 bg-emerald-950/40 text-emerald-100"
                  : "border-amber-500/40 bg-amber-950/40 text-amber-100"
              }`
            : "sr-only"
        }
      >
        {result && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-slate-950/80 px-2 py-0.5 font-mono font-semibold uppercase">
                {result.blocked ? "BLOCKED" : "ALLOWED"}
              </span>
              <span>{result.reason}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] opacity-85">
              <span>stage:{result.stage}</span>
              <span>{result.latencyMs}ms</span>
              {showMath && result.canary.tokenId && <span>canary:{result.canary.tokenId}</span>}
              {result.fallbackUsed && <span>Recorded Run</span>}
            </div>
          </>
        )}
      </LiveRegion>
    </section>
  );
}
