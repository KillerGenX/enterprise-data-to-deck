"use client";

import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  motion,
  AnimatePresence,
  useSpring,
  useTransform,
} from "framer-motion";
import {
  X,
  Check,
  ChevronDown,
  ChevronUp,
  RotateCcw,
  ShieldCheck,
  Brain,
  AlertCircle,
  Loader2,
} from "lucide-react";
import type { DeckStreamEvent } from "@/lib/api";

export const EXECUTIVE_SPRING = {
  type: "spring" as const,
  stiffness: 400,
  damping: 34,
};

export const FOCUS_EASE = [0.22, 1, 0.36, 1] as const;

/* -------------------------------------------------------------------------- */
/* AnimatedNumber — 60fps rolling spring counter                              */
/* -------------------------------------------------------------------------- */
export function AnimatedNumber({
  value,
  format,
  className,
}: {
  value: number;
  format: (n: number) => string;
  className?: string;
}) {
  const spring = useSpring(value, { stiffness: 180, damping: 28, mass: 0.8 });
  const display = useTransform(spring, (latest) => format(Number.isFinite(latest) ? latest : 0));
  const [rendered, setRendered] = useState(() => format(Number.isFinite(value) ? value : 0));

  useEffect(() => {
    spring.set(Number.isFinite(value) ? value : 0);
  }, [value, spring]);

  useEffect(() => {
    return display.on("change", (v) => setRendered(v));
  }, [display]);

  return <span className={`tabular-nums ${className || ""}`}>{rendered}</span>;
}

/* -------------------------------------------------------------------------- */
/* FocusStage — Optical blur-dissolve transition                              */
/* -------------------------------------------------------------------------- */
export function FocusStage({
  stageKey,
  children,
  className,
}: {
  stageKey: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <motion.div
      key={stageKey}
      initial={{ opacity: 0, y: 6, filter: "blur(4px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      exit={{ opacity: 0, y: -4, filter: "blur(3px)" }}
      transition={{ duration: 0.22, ease: FOCUS_EASE }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* -------------------------------------------------------------------------- */
/* SegmentedControl — Shared-layout spring sliding pill                       */
/* -------------------------------------------------------------------------- */
export interface SegmentOption<T extends string> {
  id: T;
  label: string;
  badge?: string | number;
  icon?: React.ReactNode;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  layoutGroup,
  size = "md",
  className,
}: {
  options: Array<SegmentOption<T>>;
  value: T;
  onChange: (next: T) => void;
  layoutGroup: string;
  size?: "sm" | "md";
  className?: string;
}) {
  const padCls = size === "sm" ? "px-2.5 py-1 text-[12px]" : "px-3.5 py-1.5 text-[12.5px]";
  return (
    <div
      role="tablist"
      className={`inline-flex items-center gap-0.5 rounded-[11px] bg-[var(--bg-subtle)] p-1 border border-[var(--border-hairline)] ${className || ""}`}
    >
      {options.map((opt) => {
        const active = value === opt.id;
        return (
          <button
            key={opt.id}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(opt.id)}
            className={`relative z-10 inline-flex items-center gap-1.5 rounded-[8px] font-medium whitespace-nowrap cursor-pointer transition-colors ${padCls} ${
              active
                ? "text-[var(--text-primary)]"
                : "text-[var(--text-muted)] hover:text-[var(--text-secondary)]"
            }`}
          >
            {active && (
              <motion.span
                layoutId={`segment-pill-${layoutGroup}`}
                transition={EXECUTIVE_SPRING}
                className="absolute inset-0 -z-10 rounded-[8px] bg-[var(--bg-surface)] border border-[var(--border-hairline)]"
                style={{ boxShadow: "0 1px 3px rgba(24,24,27,0.06)" }}
              />
            )}
            {opt.icon && <span className="shrink-0 opacity-80">{opt.icon}</span>}
            <span>{opt.label}</span>
            {opt.badge !== undefined && opt.badge !== "" && (
              <span
                className={`font-mono text-[10.5px] tabular-nums rounded-md px-1.5 py-0.25 ${
                  active
                    ? "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                    : "text-[var(--text-muted)]"
                }`}
              >
                {opt.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* SlideOverDrawer — Frosted right-hand inspector drawer                      */
/* -------------------------------------------------------------------------- */
export function SlideOverDrawer({
  open,
  onClose,
  title,
  subtitle,
  widthClass = "max-w-[440px]",
  footer,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  widthClass?: string;
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!mounted) return null;

  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[60] flex justify-end">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={onClose}
            className="absolute inset-0"
            style={{ backgroundColor: "var(--scrim)", backdropFilter: "blur(3px)" }}
          />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label={title}
            initial={{ x: "100%", opacity: 0.85 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: "100%", opacity: 0.85 }}
            transition={EXECUTIVE_SPRING}
            className={`relative z-10 flex h-full w-full ${widthClass} flex-col glass-panel border-y-0 border-r-0 rounded-l-[18px]`}
          >
            <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-[var(--border-hairline)]">
              <div className="min-w-0">
                <h3 className="text-[15px] font-semibold tracking-tight text-[var(--text-primary)] truncate">
                  {title}
                </h3>
                {subtitle && (
                  <p className="mt-0.5 text-[12px] text-[var(--text-muted)] line-clamp-2">
                    {subtitle}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close inspector"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)] cursor-pointer transition-colors"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
            {footer && (
              <div className="border-t border-[var(--border-hairline)] px-5 py-3.5 bg-[var(--bg-surface)]/80">
                {footer}
              </div>
            )}
          </motion.aside>
        </div>
      )}
    </AnimatePresence>,
    document.body
  );
}

/* -------------------------------------------------------------------------- */
/* LivePipelineRail — 5-Node Schematic + Autonomous Revision Loop Arc         */
/* -------------------------------------------------------------------------- */
const PIPELINE_NODES: Array<{ id: string; label: string; short: string }> = [
  { id: "intake", label: "Sources & PII", short: "Intake" },
  { id: "extractor", label: "Agent 1 · Extract", short: "Extract" },
  { id: "architect", label: "Agent 2 · Architect", short: "Architect" },
  { id: "redteam", label: "Agent 3 · Red-Team", short: "Red-Team" },
  { id: "deck", label: "Agent 4 · Deck", short: "Deck" },
];

export function LivePipelineRail({
  isStreaming = false,
  streamEvents = [],
  activeStep,
  elapsedSeconds = 0,
  nodeTraces = [],
  revisionCount = 0,
  piiRedactedCount = 0,
  memorySourcesUsed = [],
  llmProviderUsed,
  bidReadinessScore,
  compactPostRun = true,
}: {
  isStreaming?: boolean;
  streamEvents?: DeckStreamEvent[];
  activeStep?: string | null;
  elapsedSeconds?: number;
  nodeTraces?: any[];
  revisionCount?: number;
  piiRedactedCount?: number;
  memorySourcesUsed?: string[];
  llmProviderUsed?: string;
  bidReadinessScore?: number | null;
  compactPostRun?: boolean;
}) {
  const [expanded, setExpanded] = useState(!compactPostRun);
  const [liveTicker, setLiveTicker] = useState(elapsedSeconds);

  useEffect(() => {
    setLiveTicker(elapsedSeconds);
  }, [elapsedSeconds]);

  useEffect(() => {
    if (!isStreaming) return;
    const t0 = Date.now() - elapsedSeconds * 1000;
    const id = window.setInterval(() => {
      setLiveTicker((Date.now() - t0) / 1000);
    }, 100);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStreaming]);

  const hasLooped =
    revisionCount > 0 || nodeTraces.some((t) => t.status === "looped");

  const getNodeStatus = (nodeId: string): "idle" | "running" | "done" | "looped" | "error" => {
    if (isStreaming) {
      const evs = streamEvents.filter((e) => e.step === nodeId);
      const last = evs[evs.length - 1];
      if (last?.status === "error") return "error";
      if (last?.status === "done") return "done";
      if (last?.status === "running" || activeStep === nodeId) return "running";
      // Check if a later node already ran
      const idx = PIPELINE_NODES.findIndex((n) => n.id === nodeId);
      const laterActive = streamEvents.some((e) => {
        const eIdx = PIPELINE_NODES.findIndex((n) => n.id === e.step);
        return eIdx > idx;
      });
      return laterActive ? "done" : "idle";
    }
    const match = nodeTraces.find(
      (t) =>
        t.node_id.toLowerCase().includes(nodeId) ||
        t.node_name.toLowerCase().includes(nodeId === "deck" ? "deck" : nodeId)
    );
    if (!match) {
      return nodeTraces.length > 0 ? "done" : "idle";
    }
    if (match.status === "failed") return "error";
    if (match.status === "looped") return "looped";
    return "done";
  };

  const totalDurationMs = nodeTraces.reduce((acc, n) => acc + (n.duration_ms || 0), 0);
  const maxDurationMs = Math.max(...nodeTraces.map((n) => n.duration_ms || 0), 1);
  const latestMsg =
    [...streamEvents].reverse().find((e) => e.message)?.message ||
    (isStreaming ? "Executing multi-agent pipeline..." : "");

  const showFull = isStreaming || expanded;

  return (
    <div className="surface-card overflow-hidden">
      {/* Compact Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <span
            className="inline-flex h-2 w-2 rounded-full shrink-0"
            style={{
              backgroundColor: isStreaming ? "var(--accent)" : "var(--status-ok)",
            }}
          />
          <span className="text-[12.5px] font-medium text-[var(--text-primary)] whitespace-nowrap">
            {isStreaming ? "Pipeline executing" : "Multi-agent trace"}
          </span>

          {hasLooped && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[var(--status-warn-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--status-warn)]">
              <RotateCcw className="h-3 w-3" />
              Self-critique loop ×{Math.max(1, revisionCount)}
            </span>
          )}

          {piiRedactedCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
              <ShieldCheck className="h-3 w-3 text-[var(--accent)]" />
              <span className="font-mono tabular-nums">{piiRedactedCount}</span> PII masked
            </span>
          )}

          {memorySourcesUsed.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
              <Brain className="h-3 w-3" />
              <span className="font-mono tabular-nums">{memorySourcesUsed.length}</span> memory refs
            </span>
          )}
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          {isStreaming ? (
            <span className="font-mono text-[12px] font-medium tabular-nums text-[var(--accent-strong)]">
              {liveTicker.toFixed(1)}s
            </span>
          ) : (
            <span className="font-mono text-[11.5px] tabular-nums text-[var(--text-muted)]">
              {totalDurationMs > 0 ? `${(totalDurationMs / 1000).toFixed(1)}s total` : llmProviderUsed || ""}
            </span>
          )}
          {!isStreaming && (nodeTraces.length > 0 || memorySourcesUsed.length > 0) && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11.5px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] cursor-pointer transition-colors"
            >
              {expanded ? "Hide waterfall" : "Latency waterfall"}
              {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          )}
        </div>
      </div>

      {/* Expanded Schematic Rail + Revision Arc + Waterfall */}
      <AnimatePresence initial={false}>
        {showFull && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.22, ease: FOCUS_EASE }}
            className="overflow-hidden border-t border-[var(--border-hairline)]"
          >
            <div className="px-4 pt-4 pb-3.5 space-y-3">
              {/* 5-Node Horizontal Schematic */}
              <div className="relative pt-4 pb-1">
                {/* Autonomous Self-Critique Revision Arc (Red-Team -> Architect) */}
                {hasLooped && (
                  <svg
                    viewBox="0 0 1000 38"
                    preserveAspectRatio="none"
                    className="absolute top-0 left-0 w-full h-[30px] pointer-events-none overflow-visible"
                    aria-hidden="true"
                  >
                    <motion.path
                      d="M 700 34 C 660 2, 540 2, 500 34"
                      fill="none"
                      stroke="var(--status-warn)"
                      strokeWidth="1.5"
                      strokeDasharray="4 4"
                      initial={{ pathLength: 0, opacity: 0 }}
                      animate={{ pathLength: 1, opacity: 0.9 }}
                      transition={{ duration: 0.7, ease: FOCUS_EASE }}
                    />
                    <circle cx="500" cy="34" r="3.5" fill="var(--status-warn)" />
                    <text
                      x="600"
                      y="10"
                      textAnchor="middle"
                      fill="var(--status-warn)"
                      fontSize="11"
                      fontFamily="ui-monospace, monospace"
                    >
                      {bidReadinessScore != null && bidReadinessScore < 78
                        ? `Readiness ${bidReadinessScore} < 78 · Revision`
                        : "Self-Critique Revision Loop"}
                    </text>
                  </svg>
                )}

                <div className="grid grid-cols-5 gap-1.5 items-center relative">
                  {PIPELINE_NODES.map((node, i) => {
                    const st = getNodeStatus(node.id);
                    const isDone = st === "done";
                    const isRun = st === "running";
                    const isLoop = st === "looped";
                    const isErr = st === "error";
                    return (
                      <div key={node.id} className="relative flex flex-col items-center">
                        {/* Connector rail to next node */}
                        {i < PIPELINE_NODES.length - 1 && (
                          <div
                            className="absolute top-[11px] left-[50%] w-full h-[1.5px] overflow-hidden"
                            style={{ backgroundColor: "var(--border-strong)" }}
                          >
                            {isDone && (
                              <div
                                className="h-full w-full transition-all duration-500"
                                style={{ backgroundColor: "var(--accent)" }}
                              />
                            )}
                            {isRun && (
                              <div
                                className="h-full w-[42%] rounded-full rail-signal"
                                style={{ backgroundColor: "var(--accent)" }}
                              />
                            )}
                          </div>
                        )}

                        <div
                          className="relative z-10 flex h-6 w-6 items-center justify-center rounded-full border transition-colors"
                          style={{
                            backgroundColor: isDone
                              ? "var(--accent)"
                              : isErr
                              ? "var(--status-danger)"
                              : isLoop
                              ? "var(--status-warn)"
                              : isRun
                              ? "var(--bg-surface)"
                              : "var(--bg-subtle)",
                            borderColor: isDone || isRun
                              ? "var(--accent)"
                              : isLoop
                              ? "var(--status-warn)"
                              : isErr
                              ? "var(--status-danger)"
                              : "var(--border-strong)",
                            color: isDone || isErr || isLoop ? "#FFFFFF" : "var(--text-muted)",
                          }}
                        >
                          {isDone ? (
                            <Check className="h-3 w-3 stroke-[2.25]" />
                          ) : isRun ? (
                            <Loader2 className="h-3 w-3 animate-spin text-[var(--accent)]" />
                          ) : isLoop ? (
                            <RotateCcw className="h-3 w-3" />
                          ) : isErr ? (
                            <AlertCircle className="h-3 w-3" />
                          ) : (
                            <span className="h-1.5 w-1.5 rounded-full bg-[var(--text-muted)]/60" />
                          )}
                        </div>
                        <span
                          className={`mt-1.5 text-[11px] text-center leading-tight truncate max-w-full ${
                            isRun || isDone
                              ? "font-medium text-[var(--text-primary)]"
                              : "text-[var(--text-muted)]"
                          }`}
                        >
                          {node.short}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Active Stream Message */}
              {isStreaming && latestMsg && (
                <div className="rounded-lg bg-[var(--bg-subtle)] px-3 py-2 text-[12px] text-[var(--text-secondary)] flex items-center justify-between gap-3">
                  <span className="truncate">{latestMsg}</span>
                  <span className="font-mono text-[11px] text-[var(--text-muted)] shrink-0">live</span>
                </div>
              )}

              {/* Post-Run DevTools Latency Waterfall */}
              {!isStreaming && nodeTraces.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  {nodeTraces.map((trace) => {
                    const widthPct = Math.max(4, Math.round(((trace.duration_ms || 0) / maxDurationMs) * 100));
                    return (
                      <div
                        key={`${trace.node_id}-${trace.node_name}`}
                        className="grid grid-cols-[160px_1fr_64px] sm:grid-cols-[240px_1fr_72px] items-center gap-3 text-[11.5px]"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="h-1.5 w-1.5 rounded-full shrink-0"
                            style={{
                              backgroundColor:
                                trace.status === "failed"
                                  ? "var(--status-danger)"
                                  : trace.status === "looped"
                                  ? "var(--status-warn)"
                                  : "var(--accent)",
                            }}
                          />
                          <span className="truncate text-[var(--text-primary)] font-medium">
                            {trace.node_name}
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-[var(--bg-subtle)] overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${widthPct}%` }}
                            transition={{ duration: 0.45, ease: FOCUS_EASE }}
                            className="h-full rounded-full"
                            style={{
                              backgroundColor:
                                trace.status === "looped"
                                  ? "var(--status-warn)"
                                  : trace.status === "failed"
                                  ? "var(--status-danger)"
                                  : "var(--accent)",
                            }}
                          />
                        </div>
                        <span className="font-mono tabular-nums text-right text-[var(--text-muted)]">
                          {trace.duration_ms >= 1000
                            ? `${(trace.duration_ms / 1000).toFixed(1)}s`
                            : `${trace.duration_ms}ms`}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Memory Grounding Footer */}
              {!isStreaming && memorySourcesUsed.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[var(--border-hairline)]">
                  <span className="text-[11px] text-[var(--text-muted)] mr-1">Grounded in:</span>
                  {memorySourcesUsed.map((mem, i) => (
                    <span
                      key={i}
                      className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]"
                    >
                      {mem}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* StyledSelect — Clean custom chevron select (kills jagged Windows arrows)   */
/* -------------------------------------------------------------------------- */
export interface StyledSelectOption {
  value: string;
  label: string;
}

export function StyledSelect({
  value,
  onChange,
  options,
  className = "",
  disabled = false,
  ariaLabel,
  placeholder,
}: {
  value: string;
  onChange: (next: string) => void;
  options: StyledSelectOption[];
  className?: string;
  disabled?: boolean;
  ariaLabel?: string;
  placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; width: number }>({
    top: 0,
    left: 0,
    width: 180,
  });
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const selected = options.find((o) => o.value === value);

  const openMenu = () => {
    if (disabled) return;
    if (btnRef.current) {
      const r = btnRef.current.getBoundingClientRect();
      const menuEstH = Math.min(248, options.length * 34 + 12);
      const flipUp = r.bottom + menuEstH > window.innerHeight - 12 && r.top > menuEstH;
      setCoords({
        top: flipUp ? r.top - menuEstH - 4 : r.bottom + 4,
        left: Math.min(r.left, window.innerWidth - Math.max(r.width, 160) - 8),
        width: Math.max(r.width, 148),
      });
    }
    setOpen((prev) => !prev);
  };

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (btnRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onScroll = () => setOpen(false);
    window.addEventListener("mousedown", onDocDown);
    window.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("mousedown", onDocDown);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onScroll);
    };
  }, [open]);

  return (
    <div className={`relative inline-flex w-full items-center ${className}`}>
      <button
        ref={btnRef}
        type="button"
        disabled={disabled}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={openMenu}
        className="w-full inline-flex items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] py-2 pl-3 pr-2.5 text-[12.5px] font-medium text-[var(--text-primary)] outline-none transition-colors hover:border-[var(--border-strong)] focus-visible:border-[var(--border-strong)] disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer text-left"
      >
        <span className="truncate">{selected?.label || placeholder || "Select..."}</span>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={menuRef}
            role="listbox"
            style={{
              position: "fixed",
              top: coords.top,
              left: coords.left,
              width: coords.width,
              zIndex: 90,
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-strong)",
              boxShadow: "0 16px 36px -12px rgba(24,24,27,0.22)",
            }}
            className="max-h-[248px] overflow-y-auto rounded-xl border p-1"
          >
            {options.map((opt) => {
              const isSelected = opt.value === value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    onChange(opt.value);
                    setOpen(false);
                  }}
                  className={`w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-[12px] text-left cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-[var(--bg-subtle)] font-medium text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <span className="truncate">{opt.label}</span>
                  {isSelected && <Check className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />}
                </button>
              );
            })}
          </div>,
          document.body
        )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* ConfirmButton — Safe 2-click inline confirmation for destructive actions   */
/* -------------------------------------------------------------------------- */
export function ConfirmButton({
  onConfirm,
  children,
  confirmLabel = "Confirm?",
  className = "",
  confirmClassName = "",
  title,
  disabled = false,
}: {
  onConfirm: () => void | Promise<void>;
  children: React.ReactNode;
  confirmLabel?: string;
  className?: string;
  confirmClassName?: string;
  title?: string;
  disabled?: boolean;
}) {
  const [armed, setArmed] = useState(false);

  useEffect(() => {
    if (!armed) return;
    const t = window.setTimeout(() => setArmed(false), 3200);
    return () => window.clearTimeout(t);
  }, [armed]);

  return (
    <button
      type="button"
      disabled={disabled}
      title={title}
      onClick={(e) => {
        e.stopPropagation();
        if (!armed) {
          setArmed(true);
          return;
        }
        setArmed(false);
        void onConfirm();
      }}
      className={
        armed
          ? `inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-[11.5px] font-medium text-rose-600 dark:text-rose-400 cursor-pointer transition-colors ${confirmClassName}`
          : className
      }
    >
      {armed ? confirmLabel : children}
    </button>
  );
}
