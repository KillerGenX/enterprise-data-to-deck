"use client";

import React, { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Mail, Lock, Loader2 } from "lucide-react";
import { getSupabaseClient, isSupabaseConfigured } from "@/lib/supabase";
import { FOCUS_EASE, SegmentedControl } from "@/components/ui/MotionPrimitives";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (email: string) => void;
  notify: (type: "success" | "error" | "info", msg: string) => void;
}

export default function AuthModal({ open, onClose, onSuccess, notify }: AuthModalProps) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const sb = getSupabaseClient();
    if (!sb) {
      notify("error", "Supabase is not configured.");
      return;
    }
    setLoading(true);
    try {
      if (mode === "signin") {
        const { data, error } = await sb.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (error) throw error;
        onSuccess(data.user?.email || email.trim());
        onClose();
      } else {
        const { data, error } = await sb.auth.signUp({
          email: email.trim(),
          password,
        });
        if (error) throw error;
        if (data.session) {
          onSuccess(data.user?.email || email.trim());
          onClose();
        } else {
          notify("info", "Check your email to confirm your account.");
          setMode("signin");
        }
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16, ease: FOCUS_EASE }}
          onClick={onClose}
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{
            backgroundColor: "rgba(15, 15, 14, 0.42)",
            backdropFilter: "blur(6px)",
            WebkitBackdropFilter: "blur(6px)",
          }}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby="auth-modal-title"
            initial={{ scale: 0.97, opacity: 0, y: 10 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.97, opacity: 0, y: 8 }}
            transition={{ duration: 0.18, ease: FOCUS_EASE }}
            onClick={(e) => e.stopPropagation()}
            className="glass-panel w-full max-w-[420px] rounded-[18px] p-6"
          >
            <div className="mb-5 flex items-start justify-between gap-3">
              <div>
                <h2
                  id="auth-modal-title"
                  className="text-[18px] font-semibold tracking-[-0.02em] text-[var(--text-primary)]"
                >
                  {mode === "signin" ? "Sign in to DeckArchitect" : "Create your workspace"}
                </h2>
                <p className="mt-1 text-[12.5px] text-[var(--text-muted)]">
                  Sync decks, company brand kit, and encrypted API keys across devices.
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close dialog"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-muted)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {!isSupabaseConfigured ? (
              <div className="surface-recessed p-4 text-[13px] text-[var(--text-secondary)]">
                Running in local demo sandbox. Configure Supabase environment keys to enable cloud sign in.
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <SegmentedControl<"signin" | "signup">
                  layoutGroup="auth-modal-mode"
                  value={mode}
                  onChange={setMode}
                  className="w-full grid grid-cols-2"
                  options={[
                    { id: "signin", label: "Sign in" },
                    { id: "signup", label: "Create account" },
                  ]}
                />

                <div className="space-y-3">
                  <div>
                    <label
                      htmlFor="auth-email"
                      className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]"
                    >
                      Work email
                    </label>
                    <div className="relative">
                      <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
                      <input
                        id="auth-email"
                        type="email"
                        required
                        autoComplete="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="you@company.com"
                        className="input-field h-10 w-full pl-9 pr-3 text-[13.5px]"
                      />
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="auth-password"
                      className="mb-1.5 block text-[12px] font-medium text-[var(--text-secondary)]"
                    >
                      Password
                    </label>
                    <div className="relative">
                      <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
                      <input
                        id="auth-password"
                        type="password"
                        required
                        minLength={6}
                        autoComplete={mode === "signin" ? "current-password" : "new-password"}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="Minimum 6 characters"
                        className="input-field h-10 w-full pl-9 pr-3 text-[13.5px]"
                      />
                    </div>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="btn-primary flex h-10 w-full items-center justify-center gap-2 rounded-[10px] text-[13.5px] font-medium"
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  {mode === "signin" ? "Continue" : "Create account"}
                </button>

                <p className="text-center text-[11.5px] text-[var(--text-muted)]">
                  Press <span className="font-mono text-[var(--text-secondary)]">Esc</span> or click outside to close
                </p>
              </form>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
