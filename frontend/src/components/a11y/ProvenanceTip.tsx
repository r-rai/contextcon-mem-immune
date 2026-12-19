"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";

export interface ProvenanceTipProps {
  tip: string;
  children: ReactNode;
  className?: string;
}

export function ProvenanceTip({ tip, children, className }: ProvenanceTipProps) {
  const tooltipId = useId();
  const [isOpen, setIsOpen] = useState(false);
  const [alignRight, setAlignRight] = useState(false);
  const dismissedRef = useRef(false);
  const containerRef = useRef<HTMLSpanElement>(null);
  const tooltipRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        dismissedRef.current = true;
        setIsOpen(false);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  useLayoutEffect(() => {
    if (!isOpen || !tooltipRef.current || !containerRef.current) return;
    const containerRect = containerRef.current.getBoundingClientRect();
    const tooltipRect = tooltipRef.current.getBoundingClientRect();
    const overflowsRight = containerRect.left + tooltipRect.width > window.innerWidth - 16;
    setAlignRight(overflowsRight);
  }, [isOpen]);

  function handleMouseEnter() {
    if (!dismissedRef.current) {
      setIsOpen(true);
    }
  }

  function handleMouseLeave() {
    dismissedRef.current = false;
    setIsOpen(false);
  }

  function handleFocus() {
    dismissedRef.current = false;
    setIsOpen(true);
  }

  function handleBlur(event: React.FocusEvent<HTMLSpanElement>) {
    if (!containerRef.current?.contains(event.relatedTarget as Node | null)) {
      dismissedRef.current = false;
      setIsOpen(false);
    }
  }

  function handleButtonKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "Escape" && isOpen) {
      event.stopPropagation();
      dismissedRef.current = true;
      setIsOpen(false);
    }
  }

  return (
    <span
      ref={containerRef}
      className="relative inline"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onBlur={handleBlur}
    >
      <button
        type="button"
        aria-describedby={tooltipId}
        onFocus={handleFocus}
        onKeyDown={handleButtonKeyDown}
        onClick={() => {
          dismissedRef.current = false;
          setIsOpen((prev) => !prev);
        }}
        className={
          className ??
          "a11y-focus-ring inline cursor-help rounded-sm border-0 bg-transparent p-0 text-left font-inherit text-inherit underline decoration-dotted decoration-sky-400/70 underline-offset-4"
        }
      >
        {children}
      </button>
      <span
        ref={tooltipRef}
        id={tooltipId}
        role="tooltip"
        hidden={!isOpen}
        className={`${
          isOpen ? "block" : "hidden"
        } absolute top-full z-50 w-max max-w-[min(18rem,calc(100vw-2rem))] pt-1.5 ${
          alignRight ? "right-0" : "left-0"
        }`}
      >
        <span className="block whitespace-normal rounded-md border border-slate-500 bg-slate-900 px-2.5 py-1.5 text-left text-[11px] font-normal leading-snug text-slate-100 shadow-lg">
          {tip}
        </span>
      </span>
    </span>
  );
}
