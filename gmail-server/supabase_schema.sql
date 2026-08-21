create extension if not exists vector;
create extension if not exists pgcrypto;

create table if not exists public.knowledge_files (
    id uuid primary key default gen_random_uuid(),
    file_name text not null,
    content_sha256 text not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.knowledge_chunks (
    id bigserial primary key,
    file_id uuid not null references public.knowledge_files(id) on delete cascade,
    chunk_index integer not null,
    content text not null,
    embedding vector not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    unique (file_id, chunk_index)
);

create or replace function public.match_knowledge_chunks(
    query_embedding vector,
    match_count integer default 5,
    min_similarity double precision default 0
)
returns table (
    chunk_id bigint,
    file_id uuid,
    file_name text,
    chunk_index integer,
    content text,
    similarity double precision,
    metadata jsonb
)
language sql
stable
as $$
    select
        kc.id as chunk_id,
        kf.id as file_id,
        kf.file_name,
        kc.chunk_index,
        kc.content,
        1 - (kc.embedding <=> query_embedding) as similarity,
        kc.metadata
    from public.knowledge_chunks kc
    join public.knowledge_files kf on kf.id = kc.file_id
    where 1 - (kc.embedding <=> query_embedding) >= min_similarity
    order by kc.embedding <=> query_embedding
    limit match_count;
$$;

create table if not exists public.support_tickets (
    id uuid primary key default gen_random_uuid(),
    gmail_message_id text not null unique,
    gmail_thread_id text,
    customer_email text,
    subject text,
    email_body text,
    category text not null,
    priority text not null,
    sentiment text not null,
    summary text not null,
    draft_reply text not null,
    confidence double precision not null check (confidence >= 0 and confidence <= 1),
    requires_human boolean not null,
    status text not null default 'new',
    action_taken text not null,
    outbound_gmail_message_id text,
    matched_chunks jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.agent_interactions (
    id bigserial primary key,
    ticket_id uuid not null references public.support_tickets(id) on delete cascade,
    event_type text not null,
    payload jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.agent_corrections (
    id bigserial primary key,
    ticket_id uuid not null references public.support_tickets(id) on delete cascade,
    original_category text,
    original_priority text,
    original_sentiment text,
    original_reply text,
    corrected_category text,
    corrected_priority text,
    corrected_sentiment text,
    corrected_reply text not null,
    notes text,
    created_at timestamptz not null default now()
);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists set_support_tickets_updated_at on public.support_tickets;
create trigger set_support_tickets_updated_at
before update on public.support_tickets
for each row execute function public.set_updated_at();
