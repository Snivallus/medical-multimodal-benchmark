"""Single-writer durable run state and resume checkpoints."""

from __future__ import annotations

import copy
from pathlib import Path

from benchmark._core import (
    IntegrityError, atomic_json, fingerprint, io_path, load_json, positive_int, require, text_field,
    utc_now,
)
from benchmark.data.prepare import (
    FINAL_STATUSES, LABELS, STATUSES, management_settings, validate_spec,
)


PARSE_MODES = ("strict", "normalized", "extracted", "bare", "reasoning")


class RunStore:
    """Durable per-run state. Callers must serialize writes to one store.

    A condition change selects a new full-hash directory under the experiment.
    Technical errors remain pending. Completed wrong/invalid/refused answers are
    terminal and cannot be replaced by a more favourable second sample. Completed
    response rows retain the raw assistant output and the deterministic parse mode.
    """

    def __init__(self, root, spec, *, management):
        validate_spec(spec)
        self.spec = copy.deepcopy(spec)
        self.sha = fingerprint(self.spec)
        self.tasks = {task["key"]: task for task in self.spec["tasks"]}
        self.path = io_path(Path(root) / self.spec["experiment_id"] / self.sha)
        manifest = self.path / "run_manifest.json"
        settings = management_settings(management)
        if manifest.exists():
            self.document = load_json(manifest)
            require(self.document.get("identity") == self.spec and
                    self.document.get("identity_sha256") == self.sha, "Run identity mismatch")
        else:
            require(not self.path.exists(), "Run directory lacks its manifest")
            self.document = {"identity": self.spec, "identity_sha256": self.sha,
                             "created_at": utc_now(), "management_history": []}
        history = self.document["management_history"]
        if not history or history[-1]["settings"] != settings:
            history.append({"at": utc_now(), "settings": settings})
        self.rows = {}
        for repeat in range(1, self.spec["repeats"] + 1):
            path = self.result_path(repeat)
            saved = load_json(path) if path.exists() else {"identity_sha256": self.sha, "rows": {}}
            require(saved.get("identity_sha256") == self.sha, "Foreign results identity")
            rows = saved.get("rows")
            require(isinstance(rows, dict), "Invalid saved rows")
            for key, row in rows.items():
                self._validate_row(repeat, key, row)
            self.rows[repeat] = rows
        self._check_saved_checkpoints()
        self._write_manifest()

    def _check_saved_checkpoints(self):
        checkpoints = self.document.get("result_checkpoints", {})
        require(isinstance(checkpoints, dict), "Invalid result checkpoints")
        for repeat_key, saved in checkpoints.items():
            require(repeat_key in {str(r) for r in self.rows} and isinstance(saved, dict),
                    "Invalid checkpoint round")
            for key, checkpoint in saved.items():
                row = self.rows[int(repeat_key)].get(key)
                require(row is not None, "Checkpointed result is missing")
                require(isinstance(checkpoint, dict) and set(checkpoint) == {"attempt", "status", "sha256"},
                        "Invalid result checkpoint")
                positive_int(checkpoint["attempt"])
                require(row["attempt"] >= checkpoint["attempt"], "Saved attempt history regressed")
                if row["attempt"] == checkpoint["attempt"]:
                    previous = row
                else:
                    require(checkpoint["status"] == "technical_error", "Completed answer was replaced")
                    number = checkpoint["attempt"]
                    previous = {**row, "attempt": number, "status": "technical_error", "prediction": None,
                                "updated_at": row["prior_attempts"][number - 1]["at"],
                                "prior_attempts": row["prior_attempts"][:number - 1]}
                    if "raw_output" in previous:
                        previous["raw_output"] = None
                        previous["parse_mode"] = None
                require(fingerprint(previous) == checkpoint["sha256"], "Checkpointed result changed")

    def result_path(self, repeat):
        positive_int(repeat)
        require(repeat <= self.spec["repeats"], "Repeat outside this run")
        return self.path / f"r{repeat}" / "results.json"

    def messages(self, task, repeat):
        """Return only the bound request, with no run/task/repeat annotation."""
        self.result_path(repeat)
        require(self.tasks.get(task.key) == task.identity(), "Request differs from run identity")
        return task.messages()

    def _validate_row(self, repeat, key, row):
        require(key in self.tasks, "Unknown saved task")
        base = {
            "repeat", "key", "request_sha256", "status", "prediction", "attempt", "updated_at",
            "prior_attempts"}
        require(isinstance(row, dict) and set(row) in (base, base | {"raw_output", "parse_mode"}),
                "Invalid result schema")
        require(row["repeat"] == repeat and row["key"] == key and
                row["request_sha256"] == self.tasks[key]["request_sha256"], "Mismatched result request")
        require(row["status"] in STATUSES, "Unknown result status")
        positive_int(row["attempt"])
        text_field(row["updated_at"])
        prior = row["prior_attempts"]
        require(isinstance(prior, list) and len(prior) == row["attempt"] - 1,
                "Invalid attempt history")
        for event in prior:
            require(isinstance(event, dict) and set(event) == {"status", "at"} and
                    event["status"] == "technical_error", "Invalid prior technical attempt")
            text_field(event["at"])
        prediction = row["prediction"]
        if row["status"] != "success":
            require(prediction is None, "Failed response cannot have a parsed prediction")
        elif self.tasks[key]["task"] == "first_set":
            require(isinstance(prediction, list) and 0 <= len(prediction) <= 5 and
                    all(isinstance(value, str) and value in tuple("ABCDE") for value in prediction) and
                    len(set(prediction)) == len(prediction), "Invalid parsed selection")
        else:
            require(prediction in LABELS, "Invalid parsed verdict")
        if "raw_output" in row:
            raw = row["raw_output"]
            mode = row["parse_mode"]
            if row["status"] in FINAL_STATUSES:
                require(isinstance(raw, dict) and set(raw) == {"message", "finish_reason", "refused"} and
                        isinstance(raw["message"], dict) and isinstance(raw["finish_reason"], str) and
                        type(raw["refused"]) is bool, "Invalid raw output")
            else:
                require(raw is None, "Invalid raw output")
            if row["status"] == "success":
                require(isinstance(mode, str) and mode in PARSE_MODES, "Invalid parse mode")
            else:
                require(mode is None, "Invalid parse mode")

    def pending(self, repeat):
        self.result_path(repeat)
        remaining = [key for key in self.tasks if self.rows[repeat].get(key, {}).get("status")
                     not in FINAL_STATUSES]
        # Internal order carries no group/label/source or presentation ordinal.
        return sorted(remaining, key=lambda key: fingerprint([self.sha, repeat, self.tasks[key]["request_sha256"]]))

    def record(self, repeat, key, status, prediction=None, *, raw_output=None, parse_mode=None):
        self.result_path(repeat)
        require(key in self.tasks, "Unknown result task")
        previous = self.rows[repeat].get(key)
        require(not previous or previous["status"] == "technical_error", "Completed answer is immutable")
        row = {"repeat": repeat, "key": key, "request_sha256": self.tasks[key]["request_sha256"],
               "status": status, "prediction": copy.deepcopy(prediction),
               "attempt": previous["attempt"] + 1 if previous else 1, "updated_at": utc_now(),
               "prior_attempts": (copy.deepcopy(previous["prior_attempts"]) + [{
                   "status": previous["status"], "at": previous["updated_at"]}]) if previous else [],
               "raw_output": copy.deepcopy(raw_output), "parse_mode": parse_mode}
        self._validate_row(repeat, key, row)
        rows = {**self.rows[repeat], key: row}
        atomic_json(self.result_path(repeat), {"identity_sha256": self.sha, "rows": rows})
        self.rows[repeat] = rows
        self._write_manifest()

    def progress(self):
        rounds = {}
        for repeat, rows in self.rows.items():
            rounds[str(repeat)] = {"expected": len(self.tasks),
                "completed": sum(row["status"] in FINAL_STATUSES for row in rows.values()),
                "technical_failures": sum(row["status"] == "technical_error" for row in rows.values()),
                "pending": len(self.pending(repeat)),
                "format_failures": sum(row["status"] in ("parse_error", "truncated_unparseable")
                                       for row in rows.values()),
                "refusals": sum(row["status"] == "refusal" for row in rows.values())}
        return {"rounds": rounds, "complete": all(round_["pending"] == 0 for round_ in rounds.values())}

    def _write_manifest(self):
        self.document["result_checkpoints"] = {str(repeat): {
            key: {"attempt": row["attempt"], "status": row["status"], "sha256": fingerprint(row)}
            for key, row in rows.items()} for repeat, rows in self.rows.items()}
        self.document["progress"] = self.progress()
        self.document["updated_at"] = utc_now()
        atomic_json(self.path / "run_manifest.json", self.document)
