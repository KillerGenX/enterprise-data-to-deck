-- ============================================================================
-- Supabase Shared Suite Schema Extension — App #3: DeckArchitect (enterprise-data-to-deck)
-- Run in the SAME Supabase project (`enterprise-ai-suite`) alongside App #1 & App #2!
-- Reuses existing `user_credentials`, `seller_profiles`, `product_catalog`,
-- `kb_documents`, `kb_chunks`, and `agent_memory` (for continuous cross-app AI learning!).
-- ============================================================================

create table if not exists public.deck_projects (
  deck_id text primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  title text not null,
  audience text not null default 'Executive / BoD',
  status text not null default 'INTAKE',
  slide_count int not null default 0,
  quality_score int,
  theme_id text not null default 'navy-emerald',
  payload_json jsonb not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.deck_projects enable row level security;

drop policy if exists "Users manage own deck_projects" on public.deck_projects;
create policy "Users manage own deck_projects"
  on public.deck_projects
  for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create index if not exists idx_deck_projects_user_updated
  on public.deck_projects (user_id, updated_at desc);
