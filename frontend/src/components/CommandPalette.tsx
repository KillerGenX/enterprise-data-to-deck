"use client";

import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "framer-motion";
import {
  Search,
  Presentation,
  Building2,
  KeyRound,
  Moon,
  Sun,
  FileUp,
  Layers,
} from "lucide-react";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onSelectDecks: () => void;
  onSelectCompany: () => void;
  onSelectVault: () => void;
  onToggleTheme: () => void;
  isDark: boolean;
}

export default function CommandPalette({
  open,
  onClose,
  onSelectDecks,
  onSelectCompany,
  onSelectVault,
  onToggleTheme,
  isDark,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) {
          onClose();
        } else {
          setQuery("");
          document.dispatchEvent(new CustomEvent("open-command-palette"));
        }
      }
      if (e.key === "Escape" && open) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (open) setQuery("");
  }, [open]);

  if (!open || !mounted) return null;

  const dispatchHubEvent = (eventName: string) => {
    onSelectDecks();
    window.setTimeout(() => {
      window.dispatchEvent(new CustomEvent(eventName));
    }, 80);
  };

  const actions = [
    {
      id: "decks",
      label: "Decks Hub",
      hint: "Library & new deck intake",
      icon: <Presentation className="w-4 h-4" />,
      onSelect: onSelectDecks,
    },
    {
      id: "clone-pptx",
      label: "Clone .pptx Deck Blueprint",
      hint: "Extract slides & theme into reusable recipe",
      icon: <FileUp className="w-4 h-4" />,
      onSelect: () => dispatchHubEvent("trigger-clone-pptx"),
    },
    {
      id: "suite-handoff",
      label: "Import from RFP Architect / AccountPilot",
      hint: "Turn suite records into customer decks",
      icon: <Layers className="w-4 h-4" />,
      onSelect: () => dispatchHubEvent("trigger-suite-handoff"),
    },
    {
      id: "company",
      label: "My Company",
      hint: "Profile, rate card & knowledge base",
      icon: <Building2 className="w-4 h-4" />,
      onSelect: onSelectCompany,
    },
    {
      id: "vault",
      label: "API Keys & Vault",
      hint: "BYOK models & routing",
      icon: <KeyRound className="w-4 h-4" />,
      onSelect: onSelectVault,
    },
    {
      id: "theme",
      label: `Toggle ${isDark ? "Light" : "Dark"} Mode`,
      hint: "Switch studio appearance",
      icon: isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />,
      onSelect: onToggleTheme,
    },
  ].filter(
    (a) =>
      a.label.toLowerCase().includes(query.toLowerCase()) ||
      a.hint.toLowerCase().includes(query.toLowerCase()),
  );

  return createPortal(
    <AnimatePresence>
      <div className="fixed inset-0 z-[100] flex items-start justify-center pt-24 px-4">
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0"
          style={{ backgroundColor: "var(--scrim)", backdropFilter: "blur(3px)" }}
          onClick={onClose}
        />
        <motion.div
          initial={{ opacity: 0, scale: 0.96, y: -8 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: -8 }}
          transition={{ type: "spring", stiffness: 400, damping: 32 }}
          className="relative z-10 w-full max-w-lg bg-[var(--bg-surface)] border border-[var(--border-hairline)] rounded-xl shadow-2xl overflow-hidden"
        >
          <div className="flex items-center px-4 py-3 border-b border-[var(--border-hairline)] gap-3">
            <Search className="w-4 h-4 text-[var(--text-muted)] shrink-0" />
            <input
              autoFocus
              className="flex-1 bg-transparent border-none outline-none text-[13.5px] text-[var(--text-primary)] placeholder-[var(--text-muted)]"
              placeholder="Type a command or action..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <kbd className="hidden sm:inline-flex px-1.5 py-0.5 rounded border border-[var(--border-hairline)] text-[10px] font-mono text-[var(--text-muted)]">
              ESC
            </kbd>
          </div>
          <div className="max-h-80 overflow-y-auto p-1.5">
            {actions.map((action, i) => (
              <button
                key={action.id}
                type="button"
                onClick={() => {
                  action.onSelect();
                  onClose();
                }}
                className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 text-[13px] rounded-lg hover:bg-[var(--bg-subtle)] text-left cursor-pointer transition-colors ${
                  i === 0 && query !== "" ? "bg-[var(--bg-subtle)]" : ""
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className="text-[var(--text-secondary)] shrink-0">{action.icon}</div>
                  <div className="min-w-0">
                    <div className="text-[var(--text-primary)] font-medium truncate">
                      {action.label}
                    </div>
                    <div className="text-[11.5px] text-[var(--text-muted)] truncate">
                      {action.hint}
                    </div>
                  </div>
                </div>
              </button>
            ))}
            {actions.length === 0 && (
              <div className="py-6 text-center text-[13px] text-[var(--text-muted)]">
                No matching commands.
              </div>
            )}
          </div>
        </motion.div>
      </div>
    </AnimatePresence>,
    document.body,
  );
}
