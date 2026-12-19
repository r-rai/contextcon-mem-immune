"use client";

import type { HTMLAttributes, ReactNode } from "react";

export type LiveRegionMode = "status" | "alert" | "log";
export type LiveRegionElement = "div" | "span" | "section" | "p";

export interface LiveRegionProps extends HTMLAttributes<HTMLElement> {
  mode?: LiveRegionMode;
  as?: LiveRegionElement;
  atomic?: boolean;
  relevant?: HTMLAttributes<HTMLElement>["aria-relevant"];
  children?: ReactNode;
}

const MODE_DEFAULTS: Record<
  LiveRegionMode,
  {
    role: LiveRegionMode;
    ariaLive: "polite" | "assertive";
    atomic: boolean;
    relevant?: HTMLAttributes<HTMLElement>["aria-relevant"];
  }
> = {
  status: {
    role: "status",
    ariaLive: "polite",
    atomic: true,
  },
  alert: {
    role: "alert",
    ariaLive: "assertive",
    atomic: true,
  },
  log: {
    role: "log",
    ariaLive: "polite",
    atomic: false,
    relevant: "additions text",
  },
};

export function LiveRegion({
  mode = "status",
  as: Component = "div",
  atomic,
  relevant,
  children,
  ...rest
}: LiveRegionProps) {
  const defaults = MODE_DEFAULTS[mode];

  return (
    <Component
      role={defaults.role}
      aria-live={defaults.ariaLive}
      aria-atomic={atomic ?? defaults.atomic}
      aria-relevant={relevant ?? defaults.relevant}
      {...rest}
    >
      {children}
    </Component>
  );
}
