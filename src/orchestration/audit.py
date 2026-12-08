"""Agent-run audit.

The database recorder calls the existing start_agent_run and finish_agent_run
functions. Those functions own the connection. This module does not read
environment files and does not change the agent_runs table.
"""


def exception_text(error):
    """Keep the exception class and message. Do not replace them."""
    return f"{type(error).__name__}: {error}"


class MemoryAgentRunAudit:
    """In-memory stand-in with the same start/finish contract as agent_runs."""

    def __init__(self):
        self.runs = []
        self._next_id = 1

    def start(self, agent_name, input_summary=None):
        run_id = self._next_id
        self._next_id += 1
        summary = None if input_summary is None else dict(input_summary)
        self.runs.append(
            {
                "run_id": run_id,
                "agent_name": agent_name,
                "input_summary": summary,
                "status": "RUNNING",
                "output_summary": None,
                "error_text": None,
            }
        )
        return run_id

    def finish(self, run_id, status, output_summary=None, error_text=None):
        if status not in ("COMPLETED", "FAILED"):
            raise ValueError("Status must be COMPLETED or FAILED")
        for record in self.runs:
            if record["run_id"] == run_id:
                record["status"] = status
                record["output_summary"] = (
                    None if output_summary is None else dict(output_summary)
                )
                record["error_text"] = error_text
                return
        raise ValueError(f"Agent run {run_id} was not found")


class DatabaseAgentRunAudit:
    """Persist runs through the existing agent_runs functions.

    start and finish can be injected in tests. When they are omitted, the
    first call imports src.database.agent_runs and uses start_agent_run and
    finish_agent_run. The import is deferred so constructing this recorder
    does not open a connection.
    """

    def __init__(self, start=None, finish=None):
        self._start = start
        self._finish = finish

    def start(self, agent_name, input_summary=None):
        start = self._start
        if start is None:
            from src.database.agent_runs import start_agent_run

            start = start_agent_run
            self._start = start
        return start(agent_name, input_summary)

    def finish(self, run_id, status, output_summary=None, error_text=None):
        finish = self._finish
        if finish is None:
            from src.database.agent_runs import finish_agent_run

            finish = finish_agent_run
            self._finish = finish
        return finish(run_id, status, output_summary, error_text)
