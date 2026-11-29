-- One conversation, then one row per guest line or reply.
-- A booking is an escalation. It does not store a guest name or a room.

CREATE TABLE IF NOT EXISTS conversations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    started_at  timestamptz NOT NULL DEFAULT now(),
    ended_at    timestamptz,
    status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'ended'))
);

CREATE TABLE IF NOT EXISTS turns (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id  uuid NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    turn_index       integer NOT NULL CHECK (turn_index >= 0),
    role             text NOT NULL CHECK (role IN ('user', 'agent')),
    content          text NOT NULL CHECK (length(btrim(content)) > 0),
    created_at       timestamptz NOT NULL DEFAULT now(),
    language         text,
    source           text,
    interrupted      boolean NOT NULL DEFAULT false,
    UNIQUE (conversation_id, turn_index)
);

CREATE INDEX IF NOT EXISTS turns_conversation_order_idx
    ON turns (conversation_id, turn_index);

CREATE TABLE IF NOT EXISTS escalations (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id  uuid NOT NULL,
    turn_index       integer NOT NULL,
    reason           text NOT NULL CHECK (length(btrim(reason)) > 0),
    status           text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_at       timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (conversation_id, turn_index)
        REFERENCES turns (conversation_id, turn_index)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS escalations_open_idx
    ON escalations (status, created_at);
