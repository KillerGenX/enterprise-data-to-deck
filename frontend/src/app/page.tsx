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
      {/* Collapsible Left Sidebar */}
      <aside
        className={`shrink-0 border-r flex flex-col transition-all duration-200 ${
          sidebarOpen ? "w-56" : "w-16"
        }`}
        style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
      >
        <div
          className="h-14 px-3.5 border-b flex items-center justify-between gap-2"
          style={{ borderColor: "var(--border)" }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div
              className="h-7 w-7 rounded-lg flex items-center justify-center shrink-0 text-white font-bold text-xs"
              style={{ background: "var(--accent)" }}
            >
              DA
            </div>
            {sidebarOpen && (
              <span className="font-semibold text-sm tracking-tight truncate">DeckArchitect</span>
            )}
          </div>
        </div>

        <nav className="flex-1 p-2.5 space-y-1">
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
                className="w-full rounded-lg px-2.5 py-2 flex items-center justify-between gap-2 text-xs font-medium transition-colors"
                style={{
                  background: active ? "var(--accent-soft)" : "transparent",
                  color: active ? "var(--accent)" : "var(--text-secondary)",
                }}
                title={item.label}
              >
                <span className="inline-flex items-center gap-2.5 min-w-0">
                  <Icon className="h-4 w-4 shrink-0" />
                  {sidebarOpen && <span className="truncate">{item.label}</span>}
                </span>
                {sidebarOpen && item.badge !== undefined && (
                  <span
                    className="rounded-full px-1.5 py-0.5 text-[10px] font-semibold"
                    style={{ background: "var(--bg-subtle)", color: "var(--text-muted)" }}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-2.5 border-t" style={{ borderColor: "var(--border)" }}>
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            className="w-full rounded-lg px-2.5 py-2 flex items-center gap-2 text-xs"
            style={{ color: "var(--text-muted)" }}
          >
            {sidebarOpen ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
            {sidebarOpen && <span>Collapse</span>}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Compact Top Bar */}
        <header
          className="h-14 px-5 border-b flex items-center justify-between gap-3 shrink-0"
          style={{ background: "var(--bg-surface)", borderColor: "var(--border)" }}
        >
          <div className="flex items-center gap-2 text-xs">
            <span className="font-medium" style={{ color: "var(--text-primary)" }}>
              {isAuthenticated ? userEmail : "Public Demo Sandbox"}
            </span>
            <span
              className="rounded-full px-2 py-0.5 text-[10px] font-semibold"
              style={{
                background: isAuthenticated ? "var(--status-ok-bg)" : "var(--bg-subtle)",
                color: isAuthenticated ? "var(--status-ok)" : "var(--text-muted)",
              }}
            >
              {isAuthenticated ? "Live Cloud Sync" : "Demo"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border p-2 transition-colors hover:border-emerald-500"
              style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-secondary)" }}
              title="Toggle theme"
            >
              {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>

            {isAuthenticated ? (
              <button
                type="button"
                onClick={handleSignOut}
                className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border)", color: "var(--text-primary)" }}
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white"
                style={{ background: "var(--accent)" }}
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
                  const updated = await api.addDeckSources(activeDeck.deck_id, payload, token);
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

      {/* Minimal Toast Stack */}
      {toasts.length > 0 && (
        <div className="fixed bottom-4 right-4 z-50 space-y-2 max-w-sm">
          {toasts.map((t) => (
            <div
              key={t.id}
              className="rounded-lg border px-3.5 py-2.5 text-xs shadow-lg flex items-center justify-between gap-3"
              style={{
                background: "var(--bg-surface)",
                borderColor:
                  t.type === "error" ? "#EF4444" : t.type === "success" ? "var(--accent)" : "var(--border)",
                color: "var(--text-primary)",
              }}
            >
              <span>{t.message}</span>
              <button
                type="button"
                onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                className="opacity-60 hover:opacity-100"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
