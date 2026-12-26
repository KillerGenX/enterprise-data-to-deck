const fs = require('fs');

const path = "C:/Users/DELL/.gemini/antigravity/scratch/enterprise-data-to-deck/frontend/src/app/page.tsx";
let code = fs.readFileSync(path, 'utf8');

const importsToAdd = \`
import CommandPalette from "@/components/CommandPalette";
import { motion, AnimatePresence } from "framer-motion";
import { CheckCircle2, AlertCircle, Info, Search, Menu } from "lucide-react";
\`;
code = code.replace(/import AuthModal from "@\\/components\\/AuthModal";/, importsToAdd + 'import AuthModal from "@/components/AuthModal";');

const stateToAdd = \`
  const [cmdOpen, setCmdOpen] = useState(false);
  useEffect(() => {
    const onOpen = () => setCmdOpen(true);
    document.addEventListener("open-command-palette", onOpen);
    return () => document.removeEventListener("open-command-palette", onOpen);
  }, []);
\`;
code = code.replace(/const \\[authModalOpen, setAuthModalOpen\\] = useState\\(false\\);/, 'const [authModalOpen, setAuthModalOpen] = useState(false);\n' + stateToAdd);

// Replace addDeckSources call signature in page.tsx
code = code.replace(
  /const updated = await api\.addDeckSources\(activeDeck\.deck_id, payload, token\);/g,
  \`const updated = await api.addDeckSources(activeDeck.deck_id, payload.files || [], payload.note, payload.url, token);\`
);

// We need to keep the exact content of the views from the original page.tsx
const viewLines = fs.readFileSync("C:/Users/DELL/.gemini/antigravity/scratch/enterprise-data-to-deck/frontend/views.txt", 'utf8').split('=====================\\n');

const newReturn = \`  return (
    <div className="min-h-screen flex bg-[var(--bg-canvas)] text-[var(--text-primary)] font-sans">
      <CommandPalette 
        open={cmdOpen} 
        onClose={() => setCmdOpen(false)}
        onSelectDecks={() => setNav("decks")}
        onSelectCompany={() => setNav("company")}
        onSelectVault={() => setNav("vault")}
        onToggleTheme={toggleTheme}
        isDark={dark}
      />

      {/* Collapsible Left Sidebar */}
      <aside
        className={\`shrink-0 border-r border-[var(--border-hairline)] flex flex-col transition-all duration-200 sticky top-0 h-screen \${
          sidebarOpen ? "w-64" : "w-[72px]"
        }\`}
        style={{ background: "var(--bg-sidebar)" }}
      >
        <div className="h-14 px-4 border-b border-[var(--border-hairline)] flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-8 w-8 rounded-[10px] flex items-center justify-center shrink-0 text-[var(--cta-fg)] font-bold text-sm bg-[var(--cta-bg)]">
              DA
            </div>
            {sidebarOpen && <span className="font-semibold text-[14px] tracking-tight truncate">DeckArchitect</span>}
          </div>
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="p-1.5 rounded-md hover:bg-[var(--bg-subtle)] transition-colors text-[var(--text-muted)]"
          >
            {sidebarOpen ? <PanelLeftClose className="w-4 h-4" /> : <PanelLeftOpen className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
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
                className={\`w-full rounded-lg px-3 py-2.5 flex items-center justify-between gap-3 text-[13px] font-medium transition-colors relative group \${
                  active ? "text-[var(--text-primary)]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }\`}
                title={item.label}
              >
                {active && (
                  <motion.div
                    layoutId="sidebar-active-pill"
                    className="absolute inset-0 bg-[var(--bg-surface)] border border-[var(--border-hairline)] rounded-lg shadow-sm"
                    initial={false}
                    transition={{ type: "spring", stiffness: 400, damping: 30 }}
                  />
                )}
                <span className="relative z-10 inline-flex items-center gap-3 min-w-0">
                  <Icon className={\`h-[18px] w-[18px] shrink-0 \${active ? "text-[var(--accent)]" : "text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]"}\`} />
                  {sidebarOpen && <span className="truncate">{item.label}</span>}
                </span>
                {sidebarOpen && item.badge !== undefined && (
                  <span className="relative z-10 rounded-full px-2 py-0.5 text-[11px] font-semibold bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Engine Indicator */}
        <div className="p-4 border-t border-[var(--border-hairline)]">
          {sidebarOpen ? (
            <div className="rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-hairline)] p-3">
              <div className="flex items-center gap-2 mb-2">
                <div className="h-2 w-2 rounded-full bg-[var(--status-ok)] animate-pulse" />
                <span className="text-[11px] font-medium text-[var(--text-primary)]">Engine Online</span>
              </div>
              <div className="text-[10px] text-[var(--text-muted)] leading-tight">
                {executionMode === "live_byok" ? (
                  <>Smart Multi-Model Routing: <span className="font-mono">{activeModelLabel.split(' ')[0]}</span></>
                ) : (
                  "Demo Sandbox Mode"
                )}
              </div>
            </div>
          ) : (
            <div className="flex justify-center">
              <div className="h-2 w-2 rounded-full bg-[var(--status-ok)] animate-pulse" />
            </div>
          )}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Sticky Frosted Topbar */}
        <header className="h-14 sticky top-0 z-40 glass-panel border-b-0 px-4 md:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-[13px]">
            <span className="text-[var(--text-muted)]">DeckArchitect</span>
            <span className="text-[var(--border-strong)]">/</span>
            <span className="font-medium text-[var(--text-primary)] capitalize">{nav}</span>
            {nav === "decks" && selectedDeckId && activeDeck && (
              <>
                <span className="text-[var(--border-strong)]">/</span>
                <span className="font-medium text-[var(--text-primary)] truncate max-w-[200px]">{activeDeck.title}</span>
              </>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setCmdOpen(true)}
              className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)] transition-all text-xs"
            >
              <Search className="w-3.5 h-3.5" />
              <span>Search...</span>
              <kbd className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[var(--bg-subtle)] ml-2">⌘K</kbd>
            </button>
            <button
              onClick={toggleTheme}
              className="p-1.5 rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors"
              title="Toggle Theme"
            >
              {dark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
            </button>
            <div className="w-px h-5 bg-[var(--border-strong)] mx-1" />
            {isAuthenticated ? (
              <div className="flex items-center gap-3">
                <span className="text-xs font-medium text-[var(--text-secondary)] hidden sm:block">
                  {userEmail}
                </span>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="p-1.5 rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors"
                  title="Sign Out"
                >
                  <LogOut className="h-[18px] w-[18px]" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="btn-primary inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold"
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
            \${viewLines[0]}
          )}

          {nav === "decks" && activeDeck && (
            \${viewLines[1]}
          )}

          {nav === "company" && (
            \${viewLines[2]}
          )}

          {nav === "vault" && (
            \${viewLines[3]}
          )}
        </main>
      </div>

      \${viewLines[4]}

      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, y: 15, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.15 } }}
              transition={{ type: "spring", stiffness: 400, damping: 30 }}
              className="pointer-events-auto rounded-xl border border-[var(--border-hairline)] px-4 py-3 text-[13px] shadow-lg flex items-center gap-3 bg-[var(--bg-surface)] min-w-[300px]"
            >
              {t.type === "error" && <AlertCircle className="w-5 h-5 text-[var(--status-danger)]" />}
              {t.type === "success" && <CheckCircle2 className="w-5 h-5 text-[var(--status-ok)]" />}
              {t.type === "info" && <Info className="w-5 h-5 text-[var(--status-info)]" />}
              <span className="text-[var(--text-primary)] font-medium flex-1">{t.message}</span>
              <button
                type="button"
                onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                className="opacity-50 hover:opacity-100 transition-opacity p-1"
              >
                <X className="w-4 h-4" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}
\`;

const returnStartIndex = code.indexOf("  return (\n    <div className=\\"min-h-screen flex\\"");
code = code.substring(0, returnStartIndex) + newReturn;
fs.writeFileSync(path, code);
