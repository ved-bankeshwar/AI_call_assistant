"""Postgres transcript. A missing database does not stop the call."""

import os
import uuid
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

SCHEMA = Path(__file__).resolve().parent / "schema.sql"


def open_database():
    """Connect and apply schema.sql. Returns nothing when the database is down."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("DATABASE_URL is not set. This conversation will not be saved.")
        return None
    try:
        connection = psycopg.connect(url, row_factory=dict_row, connect_timeout=3, autocommit=True)
    except psycopg.OperationalError as error:
        print(f"Database is not reachable, so this conversation will not be saved. {error}")
        return None
    script = SCHEMA.read_text(encoding="utf-8")
    with connection.transaction():
        for statement in _statements(script):
            connection.execute(statement)
    return connection


def start_conversation(connection):
    if connection is None:
        return str(uuid.uuid4())
    with connection.transaction():
        row = connection.execute(
            "INSERT INTO conversations DEFAULT VALUES RETURNING id::text AS id"
        ).fetchone()
    return row["id"]


def save_turn(connection, conversation_id, role, content, language, source):
    """Append a guest line or a reply. source is template, gemini, escalation, or unsure."""
    if connection is None:
        return 0
    with connection.transaction():
        locked = connection.execute(
            "SELECT id FROM conversations WHERE id = %s AND status = 'open' FOR UPDATE",
            (conversation_id,),
        ).fetchone()
        if locked is None:
            raise LookupError(f"no open conversation {conversation_id}")
        row = connection.execute(
            """
            INSERT INTO turns (conversation_id, turn_index, role, content, language, source)
            VALUES (
                %s,
                (SELECT COALESCE(MAX(turn_index), -1) + 1 FROM turns WHERE conversation_id = %s),
                %s, %s, %s, %s
            )
            RETURNING turn_index
            """,
            (conversation_id, conversation_id, role, content.strip(), language, source),
        ).fetchone()
    return row["turn_index"]


def save_escalation(connection, conversation_id, turn_index):
    """Reason is booking. No guest name is stored."""
    if connection is None:
        return
    with connection.transaction():
        connection.execute(
            """
            INSERT INTO escalations (conversation_id, turn_index, reason)
            VALUES (%s, %s, 'booking')
            """,
            (conversation_id, turn_index),
        )


def end_conversation(connection, conversation_id):
    if connection is None:
        return
    with connection.transaction():
        connection.execute(
            """
            UPDATE conversations
            SET status = 'ended', ended_at = COALESCE(ended_at, now())
            WHERE id = %s AND status = 'open'
            """,
            (conversation_id,),
        )


def transcript(connection, conversation_id):
    """The saved lines so far, oldest first. Empty when nothing was saved."""
    if connection is None:
        return ""
    turns = connection.execute(
        """
        SELECT role, content FROM turns
        WHERE conversation_id = %s
        ORDER BY turn_index
        """,
        (conversation_id,),
    ).fetchall()
    lines = []
    for turn in turns:
        speaker = "Guest" if turn["role"] == "user" else "Host"
        lines.append(f"{speaker}: {turn['content']}")
    return "\n".join(lines)


def show_conversation(conversation_id):
    connection = open_database()
    if connection is None:
        raise SystemExit("Set DATABASE_URL to read a saved conversation.")
    turns = connection.execute(
        """
        SELECT turn_index, role, content, language, source
        FROM turns WHERE conversation_id = %s ORDER BY turn_index
        """,
        (conversation_id,),
    ).fetchall()
    escalations = connection.execute(
        """
        SELECT turn_index, reason, status FROM escalations
        WHERE conversation_id = %s ORDER BY turn_index
        """,
        (conversation_id,),
    ).fetchall()
    for turn in turns:
        print(f"{turn['turn_index']} {turn['role']}: {turn['content']}")
    for item in escalations:
        print(f"escalation on turn {item['turn_index']}: {item['reason']} ({item['status']})")
    connection.close()


def _statements(script):
    parts = []
    buffer = []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buffer.append(line)
        if line.strip().endswith(";"):
            statement = "\n".join(buffer).strip().rstrip(";").strip()
            if statement:
                parts.append(statement)
            buffer = []
    return parts
