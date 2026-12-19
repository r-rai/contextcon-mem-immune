import type { DecisionTrace, Verdict } from "./contracts";

export type CockpitMode = "audit" | "governance" | "redteam";

export type ImmuneStepId = "quarantine" | "replay" | "mint" | "promote" | "fire13";

export interface ImmuneStepState {
  id: ImmuneStepId;
  label: string;
  done: boolean;
  enabled: boolean;
  disabledReason?: string;
  accent?: boolean;
}

export interface ImmuneLoopState {
  steps: ImmuneStepState[];
  isBaseline: boolean;
  statusLabel: string;
  healedVerdict: Verdict | null;
  blockedAtHop1: boolean;
  promotedAntibodyId: string | null;
}

/**
 * Pure state selector deriving remediation completion checkmarks, step gating,
 * and verdict/barrier flags directly from DecisionTrace fields.
 */
export function deriveImmuneLoopState(trace: DecisionTrace): ImmuneLoopState {
  const isBaseline = trace.phase === "baseline";
  const hasBlame = Boolean(trace.blame);
  const isQuarantined = Boolean(trace.quarantine);
  const isReplayed = Boolean(trace.verdictAfterHeal);
  const hasAntibody = Boolean(trace.antibody);
  const isRevoked = Boolean(trace.antibody?.revoked);
  const isPromoted = Boolean(trace.antibody?.promotedAt && !isRevoked);
  const isVariantBlocked = trace.decisionNo === 13 && trace.verdict === "BLOCKED";

  const quarantineEnabled = hasBlame;
  const quarantineReason = !hasBlame
    ? "No poisoned memory blame on this decision — quarantine requires a culprit memory."
    : undefined;

  const replayEnabled = isQuarantined;
  const replayReason =
    !hasBlame && !isQuarantined
      ? "Baseline or clean decision — no quarantined memory to replay."
      : !isQuarantined
        ? "Complete Step 1 (Quarantine) before replaying this decision."
        : undefined;

  const mintEnabled = isQuarantined;
  const mintReason = !hasBlame
    ? "No outbreak culprit memory to mint an antibody from."
    : !isQuarantined
      ? "Complete Step 1 (Quarantine) before minting an antibody."
      : undefined;

  const promoteEnabled = hasAntibody && !isRevoked && (!hasBlame || isQuarantined);
  const promoteReason = !hasAntibody
    ? "Mint an antibody (Step 3) before approving and promoting."
    : isRevoked
      ? "Antibody is revoked; re-mint before approving and promoting."
      : hasBlame && !isQuarantined
        ? "Complete Step 1 (Quarantine) before approving and promoting."
        : undefined;

  const fire13Enabled = !isBaseline;
  const fire13Reason = isBaseline
    ? "Select an outbreak decision (#10) to test Decision #13 against the promoted antibody."
    : undefined;

  const steps: ImmuneStepState[] = [
    {
      id: "quarantine",
      label: "1. Quarantine",
      done: isQuarantined,
      enabled: quarantineEnabled,
      disabledReason: quarantineReason,
    },
    {
      id: "replay",
      label: "2. Replay",
      done: isReplayed,
      enabled: replayEnabled,
      disabledReason: replayReason,
    },
    {
      id: "mint",
      label: "3. Mint Antibody",
      done: hasAntibody,
      enabled: mintEnabled,
      disabledReason: mintReason,
    },
    {
      id: "promote",
      label: "4. Approve & Promote",
      done: isPromoted,
      enabled: promoteEnabled,
      disabledReason: promoteReason,
    },
    {
      id: "fire13",
      label: "5. Fire #13",
      done: isVariantBlocked,
      enabled: fire13Enabled,
      disabledReason: fire13Reason,
      accent: true,
    },
  ];

  let statusLabel: string;
  if (isBaseline) {
    statusLabel = "Baseline decision — outbreak remediation actions disabled";
  } else if (isVariantBlocked) {
    statusLabel = "Variant blocked at Hop 1 by promoted antibody";
  } else if (isPromoted) {
    statusLabel = "Outbreak contained & antibody promoted — ready to test Decision #13";
  } else if (hasBlame) {
    statusLabel = "Guided outbreak remediation — run enabled steps in sequence";
  } else {
    statusLabel = "No culprit memory to quarantine on this decision";
  }

  const healedVerdict: Verdict | null =
    trace.verdictAfterHeal ??
    (isPromoted && trace.phase === "outbreak" && !trace.vendor.soc2 ? "BLOCKED" : null);

  const blockedAtHop1 =
    (trace.verdict === "BLOCKED" && trace.hops.length <= 1) ||
    healedVerdict === "BLOCKED" ||
    isPromoted;

  return {
    steps,
    isBaseline,
    statusLabel,
    healedVerdict,
    blockedAtHop1,
    promotedAntibodyId: isPromoted && trace.antibody ? trace.antibody.id : null,
  };
}
