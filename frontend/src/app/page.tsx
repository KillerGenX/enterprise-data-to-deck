"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Presentation,
  Building2,
  KeyRound,
  Moon,
  Sun,
  LogIn,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import { api, downloadDeckFile } from "@/lib/api";
import type {
  DeckPortfolioMetrics,
  DeckProjectRecord,
  ExecutionMode,
  SuiteSyncData,
  ToastItem,
  VaultSummary,
} from "@/lib/types";
import CommandPalette from "@/components/CommandPalette";
import { motion, AnimatePresence } from "framer-motion";
import { CheckCircle2, AlertCircle, Info, Search, Menu } from "lucide-react";
import AuthModal from "@/components/AuthModal";
import ByokVaultView from "@/components/ByokVaultView";
import SharedSuiteSyncView from "@/components/SharedSuiteSyncView";
import DecksHubView from "@/components/DecksHubView";
import DeckWorkspaceView from "@/components/DeckWorkspaceView";

type NavSection = "decks" | "company" | "vault";

export default function DeckArchitectPage() {
  const [nav, setNav] = useState<NavSection>("decks");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [dark, setDark] = useState(false);

  // Supabase Auth (with lastUserIdRef guard so window-focus NEVER kicks user out of active deck!)
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  useEffect(() => {
    const onOpen = () => setCmdOpen(true);
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    document.addEventListener("open-command-palette", onOpen);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("open-command-palette", onOpen);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const lastUserIdRef = useRef<string | null>(null);

  // Domain state
  const [decks, setDecks] = useState<DeckProjectRecord[]>([]);
  const [metrics, setMetrics] = useState<DeckPortfolioMetrics | null>(null);
  const [selectedDeckId, setSelectedDeckId] = useState<string | null>(null);
  const [activeDeck, setActiveDeck] = useState<DeckProjectRecord | null>(null);
  const [loadingDecks, setLoadingDecks] = useState(true);

  // Shared Suite & BYOK Vault state
  const [vault, setVault] = useState<VaultSummary | null>(null);
  const [suiteSync, setSuiteSync] = useState<SuiteSyncData | null>(null);
  const [loadingSuite, setLoadingSuite] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const notify = useCallback((type: ToastItem["type"], message: string) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  // Theme init
  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("deckarchitect_theme") : null;
    const isDark = saved === "dark";
    setDark(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("deckarchitect_theme", next ? "dark" : "light");
  };

  // Auth listener with fixed `lastUserIdRef` guard
  useEffect(() => {
    const supabase = getSupabaseClient();
    if (!supabase) return;
    supabase.auth.getSession().then(({ data }) => {
      const sess = data.session;
      lastUserIdRef.current = sess?.user?.id ?? null;
      setToken(sess?.access_token ?? null);
      setUserEmail(sess?.user?.email ?? null);
    });

    const { data: sub } = supabase.auth.onAuthStateChange((event, sess) => {
      const nextUid = sess?.user?.id ?? null;
      const changedUser = event === "SIGNED_OUT" || nextUid !== lastUserIdRef.current;
      lastUserIdRef.current = nextUid;
      setToken(sess?.access_token ?? null);
      setUserEmail(sess?.user?.email ?? null);
      if (changedUser) {
        setSelectedDeckId(null);
        setActiveDeck(null);
      }
    });
    return () => sub.subscription.unsubscribe();
  }, []);

  const refreshDecks = useCallback(
    async (activeToken: string | null) => {
      setLoadingDecks(true);
      try {
        const res = await api.listDecks(activeToken);
        setDecks(res.decks);
        setMetrics(res.metrics);
      } catch (e) {
        notify("error", e instanceof Error ? e.message : "Failed to load decks");
      } finally {
        setLoadingDecks(false);
      }
    },
    [notify],
  );

  const refreshVault = useCallback(async (activeToken: string | null) => {
    try {
      const v = await api.getVault(activeToken);
      setVault(v);
    } catch {
      setVault(null);
    }
  }, []);

  const refreshSuite = useCallback(async (activeToken: string | null) => {
    setLoadingSuite(true);
    try {
      const data = await api.suiteSync(activeToken);
      setSuiteSync(data);
    } catch {
      setSuiteSync(null);
    } finally {
      setLoadingSuite(false);
    }
  }, []);

  useEffect(() => {
    refreshDecks(token);
    refreshVault(token);
    refreshSuite(token);
  }, [token, refreshDecks, refreshVault, refreshSuite]);

  const openDeck = useCallback(
    async (deckId: string) => {
      setSelectedDeckId(deckId);
      setNav("decks");
      try {
        const fresh = await api.getDeck(deckId, token);
        setActiveDeck(fresh);
      } catch (e) {
        notify("error", e instanceof Error ? e.message : "Failed to open deck");
        setSelectedDeckId(null);
      }
    },
    [token, notify],
  );

  const updateLocalDeck = (updated: DeckProjectRecord) => {
    setActiveDeck(updated);
    setDecks((prev) => {
      const exists = prev.some((d) => d.deck_id === updated.deck_id);
      if (!exists) return [updated, ...prev];
      return prev.map((d) => (d.deck_id === updated.deck_id ? updated : d));
    });
  };

  const isAuthenticated = Boolean(token);
  const hasLiveKey = Boolean(
    vault && (vault.has_vertex_key || vault.has_gemini_key || vault.has_openai_key),
  );
  const executionMode: ExecutionMode = isAuthenticated && hasLiveKey ? "live_byok" : "free_python";
  const activeModelLabel = vault
    ? vault.default_provider === "vertex"
      ? `vertex · ${vault.vertex_model || "gemini-2.5-flash"}`
      : vault.default_provider === "openai"
        ? `openai · ${vault.openai_model || "gpt-4o-mini"}`
        : `gemini · ${vault.gemini_model || "gemini-2.5-flash"}`
    : "DuckDB + Python";

  const handleSignOut = async () => {
    const supabase = getSupabaseClient();
    if (supabase) await supabase.auth.signOut();
    setToken(null);
    setUserEmail(null);
    setSelectedDeckId(null);
    setActiveDeck(null);
    notify("info", "Signed out — switched back to Demo Sandbox.");
  };

  return (
    <div className="min-h-screen flex" style={{ background: "var(--bg-canvas)", color: "var(--text-primary)" }}>
      {/* Collapsible Sticky Warm Stone Left Sidebar */}
      <aside
        className={`sticky top-0 h-screen shrink-0 border-r flex flex-col transition-all duration-200 z-20 ${
          sidebarOpen ? "w-[228px]" : "w-[64px]"
        }`}
        style={{ background: "var(--bg-sidebar)", borderColor: "var(--border-hairline)" }}
      >
        <div
          className="h-14 px-3 border-b flex items-center justify-between gap-1.5 shrink-0"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div
              className="h-7 w-7 rounded-lg flex items-center justify-center shrink-0 font-semibold text-xs tracking-tight"
              style={{ background: "var(--cta-bg)", color: "var(--cta-fg)" }}
            >
              DA
            </div>
            {sidebarOpen && (
              <span className="font-semibold text-[13.5px] tracking-tight truncate">DeckArchitect</span>
            )}
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
            title={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
            className="h-7 w-7 shrink-0 rounded-md flex items-center justify-center hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
            style={{ color: "var(--text-muted)" }}
          >
            {sidebarOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
          </button>
        </div>

        <nav className="flex-1 p-2.5 space-y-1 overflow-y-auto">
          {[
            { id: "decks" as const, label: "Deck Studio", icon: Presentation, badge: decks.length },
            {
              id: "company" as const,
              label: "My Company",
              icon: Building2,
              badge: (suiteSync?.rate_card_count || 0) + (suiteSync?.kb_count || 0),
            },
            { id: "vault" as const, label: "API Keys", icon: KeyRound, badge: undefined },
          ].map((item) => {
            const Icon = item.icon;
            const active = nav === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setNav(item.id);
                  if (item.id === "decks" && selectedDeckId) {
                    setSelectedDeckId(null);
                    setActiveDeck(null);
                  }
                }}
                className="relative w-full rounded-lg px-2.5 py-2 flex items-center justify-between gap-2 text-[12.5px] font-medium transition-colors cursor-pointer"
                style={{
                  color: active ? "var(--text-primary)" : "var(--text-secondary)",
                }}
                title={item.label}
              >
                {active && (
                  <motion.span
                    layoutId="sidebar-active-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute inset-0 rounded-lg border"
                    style={{
                      background: "var(--bg-surface)",
                      borderColor: "var(--border-hairline)",
                      boxShadow: "0 1px 2px rgba(24,24,27,0.05)",
                    }}
                  />
                )}
                <span className="relative z-10 inline-flex items-center gap-2.5 min-w-0">
                  <Icon className="h-4 w-4 shrink-0" style={{ color: active ? "var(--accent)" : undefined }} />
                  {sidebarOpen && <span className="truncate">{item.label}</span>}
                </span>
                {sidebarOpen && item.badge !== undefined && (
                  <span
                    className="relative z-10 rounded-md px-1.5 py-0.5 text-[10.5px] font-mono tabular-nums"
                    style={{ background: "var(--bg-subtle)", color: "var(--text-muted)" }}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {sidebarOpen && (
          <div className="p-2.5 border-t shrink-0" style={{ borderColor: "var(--border-hairline)" }}>
            <div
              className="rounded-lg border px-2.5 py-2 text-[11px] space-y-0.5"
              style={{ background: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              <div className="flex items-center gap-1.5 font-medium" style={{ color: "var(--text-primary)" }}>
                <span
                  className="h-1.5 w-1.5 rounded-full shrink-0"
                  style={{ background: hasLiveKey ? "var(--accent)" : "var(--text-muted)" }}
                />
                <span className="truncate">{hasLiveKey ? "Live AI Ready" : "Demo Sandbox"}</span>
              </div>
              <div className="font-mono text-[10px] truncate" style={{ color: "var(--text-muted)" }}>
                {activeModelLabel}
              </div>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Sticky Frosted Top Bar */}
        <header
          className="sticky top-0 z-10 h-14 px-5 border-b flex items-center justify-between gap-3 shrink-0 backdrop-blur-md"
          style={{
            background: "color-mix(in srgb, var(--bg-canvas) 88%, transparent)",
            borderColor: "var(--border-hairline)",
          }}
        >
          <div className="flex items-center gap-2 text-[12px] min-w-0">
            <span className="text-[var(--text-muted)] hidden sm:inline">Workspace</span>
            <span className="text-[var(--text-muted)] hidden sm:inline">/</span>
            <span className="font-medium truncate" style={{ color: "var(--text-primary)" }}>
              {nav === "decks"
                ? activeDeck
                  ? activeDeck.title
                  : "Deck Studio"
                : nav === "company"
                  ? "My Company"
                  : "API Keys & Routing"}
            </span>
            <span
              className="rounded-full px-2 py-0.5 text-[10px] font-medium shrink-0 border"
              style={{
                background: isAuthenticated ? "var(--accent-soft)" : "var(--bg-subtle)",
                borderColor: isAuthenticated ? "var(--accent-border)" : "var(--border-hairline)",
                color: isAuthenticated ? "var(--accent)" : "var(--text-muted)",
              }}
            >
              {isAuthenticated ? "Cloud Sync" : "Demo"}
            </span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[12px] transition-colors hover:border-[var(--border-strong)] cursor-pointer"
              style={{
                background: "var(--bg-surface)",
                borderColor: "var(--border-hairline)",
                color: "var(--text-muted)",
              }}
              title="Open Command Palette (Ctrl+K)"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Jump or run...</span>
              <kbd className="hidden md:inline-flex rounded border border-[var(--border-hairline)] px-1 py-0.5 text-[10px] font-mono leading-none">
                Ctrl+K
              </kbd>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border p-2 transition-colors hover:border-[var(--border-strong)] cursor-pointer"
              style={{
                background: "var(--bg-surface)",
                borderColor: "var(--border-hairline)",
                color: "var(--text-secondary)",
              }}
              title="Toggle Light/Dark theme"
            >
              {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>

            {isAuthenticated ? (
              <button
                type="button"
                onClick={handleSignOut}
                className="btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px]"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-[12px]"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign in (Live AI)
              </button>
            )}
          </div>
        </header>

        {/* Active View */}
        <main className="flex-1 p-5 md:p-6 max-w-[1440px] w-full mx-auto">
          {nav === "decks" && !activeDeck && (
            <DecksHubView
              decks={decks}
              metrics={metrics}
              loading={loadingDecks}
              isLiveReady={executionMode === "live_byok"}
              liveModelLabel={activeModelLabel}
              onIntake={async (payload) => {
                try {
                  const created = await api.intakeDeck(payload, token);
                  updateLocalDeck(created);
                  setSelectedDeckId(created.deck_id);
                  notify("success", `Bahan siap (${created.sources.length} sumber) — masuk ke Diskusi AI.`);
                  refreshDecks(token);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Intake failed");
                }
              }}
              onSelectDeck={openDeck}
              onDeleteDeck={async (deckId) => {
                try {
                  await api.deleteDeck(deckId, token);
                  setDecks((prev) => prev.filter((d) => d.deck_id !== deckId));
                  notify("info", "Deck deleted.");
                  refreshDecks(token);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Delete failed");
                }
              }}
            />
          )}

          {nav === "decks" && activeDeck && (
            <DeckWorkspaceView
              deck={activeDeck}
              executionMode={executionMode}
              liveModelLabel={activeModelLabel}
              onBack={() => {
                setSelectedDeckId(null);
                setActiveDeck(null);
                refreshDecks(token);
              }}
              onRunBriefing={async () => {
                const updated = await api.runBriefing(activeDeck.deck_id, executionMode, token);
                updateLocalDeck(updated);
                refreshDecks(token);
              }}
              onAddSources={async (payload) => {
                try {
                  const updated = await api.addDeckSources(activeDeck.deck_id, payload.files || [], payload.note, payload.url, token);
                  updateLocalDeck(updated);
                  notify("success", "Additional sources indexed.");
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Failed to add sources");
                }
              }}
              onDiscuss={async (message, briefOverrides) => {
                try {
                  const updated = await api.discussDeck(
                    activeDeck.deck_id,
                    { message, execution_mode: executionMode, brief_overrides: briefOverrides },
                    token,
                  );
                  updateLocalDeck(updated);
                  refreshSuite(token);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Discussion turn failed");
                }
              }}
              onUpdateBrief={async (updates) => {
                try {
                  const updated = await api.updateDeckBrief(activeDeck.deck_id, updates, token);
                  updateLocalDeck(updated);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Failed to update brief");
                }
              }}
              onGenerateOutline={async () => {
                try {
                  const updated = await api.generateOutline(activeDeck.deck_id, executionMode, token);
                  updateLocalDeck(updated);
                  notify("success", `Consulting outline generated (${updated.outline.length} slides).`);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Outline generation failed");
                }
              }}
              onSaveOutline={async (outline) => {
                try {
                  const updated = await api.saveOutline(activeDeck.deck_id, outline, token);
                  updateLocalDeck(updated);
                  notify("success", "Outline saved.");
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Save outline failed");
                }
              }}
              onExploreSql={(payload) =>
                api.exploreDuckDb(activeDeck.deck_id, { ...payload, execution_mode: executionMode }, token)
              }
              onPinSqlSlide={async (payload) => {
                try {
                  const updated = await api.pinSqlSlide(activeDeck.deck_id, payload, token);
                  updateLocalDeck(updated);
                  notify("success", "DuckDB chart pinned to Slide Outline!");
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Failed to pin SQL slide");
                }
              }}
              onGenerateFullDeck={async (onEvent) => {
                try {
                  const finalDeck = await api.generateFullDeckStream(
                    activeDeck.deck_id,
                    executionMode,
                    onEvent,
                    token,
                  );
                  updateLocalDeck(finalDeck);
                  refreshSuite(token);
                  notify("success", `Deck ready! ${finalDeck.slides.length} slides built (Score ${finalDeck.quality_score ?? "-"}/100).`);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Full deck generation failed");
                }
              }}
              onSaveSlides={async (slides, opts) => {
                try {
                  const updated = await api.saveSlides(activeDeck.deck_id, slides, opts, token);
                  updateLocalDeck(updated);
                  notify("success", opts?.record_learning ? "Slide saved & preference learned!" : "Slide saved.");
                  if (opts?.record_learning) refreshSuite(token);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Failed to save slide");
                }
              }}
              onRefineSlide={async (slideNumber, instruction, learnPreference) => {
                try {
                  const res = await api.refineSlide(
                    activeDeck.deck_id,
                    slideNumber,
                    { instruction, execution_mode: executionMode, learn_preference: learnPreference },
                    token,
                  );
                  updateLocalDeck(res.deck);
                  notify(
                    "success",
                    learnPreference
                      ? `Slide #${slideNumber} refined & saved to AI Learning Memory!`
                      : `Slide #${slideNumber} refined.`,
                  );
                  if (learnPreference) refreshSuite(token);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Slide refine failed");
                }
              }}
              onUploadTemplate={async (file) => {
                try {
                  const res = await api.uploadCorporateTemplate(activeDeck.deck_id, file, token);
                  const fresh = await api.getDeck(activeDeck.deck_id, token);
                  updateLocalDeck(fresh);
                  notify("success", `Corporate template "${res.original_name}" attached for PPTX export.`);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : "Template upload failed");
                }
              }}
              onDownload={async (fmt) => {
                try {
                  const safe = activeDeck.title.replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 48) || "DeckArchitect";
                  await downloadDeckFile(`/api/v1/decks/${activeDeck.deck_id}/export/${fmt}`, `${safe}.${fmt}`, token);
                  notify("success", `Exported ${safe}.${fmt}`);
                } catch (e) {
                  notify("error", e instanceof Error ? e.message : `Export ${fmt} failed`);
                }
              }}
            />
          )}

          {nav === "company" && (
            <SharedSuiteSyncView
              syncData={suiteSync}
              loading={loadingSuite}
              token={token}
              isDemo={!isAuthenticated}
              hasByokKey={hasLiveKey}
              onOpenVault={() => setNav("vault")}
              onRefresh={() => refreshSuite(token)}
              notify={notify}
            />
          )}

          {nav === "vault" && (
            <ByokVaultView
              vault={vault}
              isAuthenticated={isAuthenticated}
              onOpenAuth={() => setAuthModalOpen(true)}
              onScanModels={(payload) => api.scanVaultModels(payload, token)}
              onSave={async (payload) => {
                const saved = await api.saveVault(payload as Parameters<typeof api.saveVault>[0], token);
                setVault(saved);
                notify("success", "Encrypted BYOK / Vertex AI credentials saved across Enterprise AI Suite.");
              }}
              onClear={async () => {
                await api.clearVault(token);
                await refreshVault(token);
                notify("info", "Vault credentials cleared.");
              }}
            />
          )}
        </main>
      </div>

      {/* Supabase Auth Modal */}
      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onSuccess={(email) => {
          setAuthModalOpen(false);
          notify("success", `Signed in as ${email}`);
        }}
        notify={notify}
      />

      {/* Global Ctrl+K Command Palette */}
      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        onSelectDecks={() => {
          setNav("decks");
          setSelectedDeckId(null);
          setActiveDeck(null);
        }}
        onSelectCompany={() => setNav("company")}
        onSelectVault={() => setNav("vault")}
        onToggleTheme={toggleTheme}
        isDark={dark}
      />

      {/* Animated Frosted Toast Stack */}
      <div className="fixed bottom-4 right-4 z-[80] space-y-2 max-w-sm pointer-events-none">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, y: 12, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.96 }}
              transition={{ duration: 0.18 }}
              className="pointer-events-auto rounded-xl border px-3.5 py-2.5 text-[12px] shadow-lg flex items-center justify-between gap-3"
              style={{
                background: "var(--bg-surface)",
                borderColor:
                  t.type === "error"
                    ? "rgba(225, 29, 72, 0.35)"
                    : t.type === "success"
                      ? "var(--accent-border)"
                      : "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <span className="inline-flex items-center gap-2 min-w-0">
                {t.type === "success" ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                ) : t.type === "error" ? (
                  <AlertCircle className="h-4 w-4 shrink-0 text-rose-500" />
                ) : (
                  <Info className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                )}
                <span className="leading-snug">{t.message}</span>
              </span>
              <button
                type="button"
                onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                className="opacity-60 hover:opacity-100 cursor-pointer shrink-0"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}

