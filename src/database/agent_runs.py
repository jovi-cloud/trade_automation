
from psycopg.types.json import Jsonb

from src.database.connection import get_connection


def start_agent_run(agent_name, input_summary=None):
    """Record the start of an agent execution."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO agent_runs (
                    agent_name,
                    input_summary,
                    status
                )
                VALUES (%s, %s, 'RUNNING')
                RETURNING run_id;
                """,
                (
                    agent_name,
                    Jsonb(input_summary) if input_summary is not None else None,
                ),
            )

            run_id = cur.fetchone()[0]

    return run_id


def finish_agent_run(
    run_id,
    status,
    output_summary=None,
    error_text=None
):
    """Record the completion or failure of an agent execution."""

    if status not in ("COMPLETED", "FAILED"):
        raise ValueError("Status must be COMPLETED or FAILED")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE agent_runs
                SET
                    finished_at = NOW(),
                    status = %s,
                    output_summary = %s,
                    error_text = %s
                WHERE run_id = %s;
                """,
                (
                    status,
                    Jsonb(output_summary) if output_summary is not None else None,
                    error_text,
                    run_id,
                ),
            )

            if cur.rowcount == 0:
                raise ValueError(f"Agent run {run_id} was not found")
