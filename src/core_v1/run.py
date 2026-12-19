from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .artifact_registry import ArtifactRegistry
from .events import FrameworkEventStore
from .thread_bindings import ThreadBindingRegistry
from .storage import sha256_text, write_json


@dataclass(frozen=True)
class RunWorkspace:
    root: Path
    run_id: str

    @property
    def run_dir(self) -> Path: return self.root/".framework"/"runs"/self.run_id
    @property
    def observer_dir(self) -> Path: return self.root/".framework"/"observer-runs"/self.run_id
    @property
    def publication_dir(self) -> Path: return self.run_dir
    @property
    def raw_events_path(self) -> Path: return self.observer_dir/"raw-appserver-events.jsonl"
    @property
    def framework_events_path(self) -> Path: return self.run_dir/"framework-events.jsonl"
    @property
    def artifacts_path(self) -> Path: return self.run_dir/"artifacts.jsonl"
    @property
    def bindings_path(self) -> Path: return self.run_dir/"thread-bindings.jsonl"
    @property
    def manifest_path(self) -> Path: return self.observer_dir/"run-manifest.json"
    @property
    def status_path(self) -> Path: return self.observer_dir/"observational-execution-status.json"
    @property
    def provisioning_path(self) -> Path: return self.observer_dir/"codex-home-provisioning.json"
    @property
    def human_decisions_path(self) -> Path: return self.observer_dir/"human-decisions.jsonl"
    @property
    def events(self) -> FrameworkEventStore: return FrameworkEventStore(self.framework_events_path,self.run_id)
    @property
    def artifacts(self) -> ArtifactRegistry: return ArtifactRegistry(self.artifacts_path,event_store=self.events)
    @property
    def bindings(self) -> ThreadBindingRegistry: return ThreadBindingRegistry(self.bindings_path,event_store=self.events)

    def initialize(self, manifest: dict[str,Any]) -> None:
        if manifest.get("run_id")!=self.run_id: raise ValueError("manifest.run_id mismatch")
        repository = manifest.get("repository")
        base_sha = manifest.get("base_sha")
        if not repository or not base_sha:
            raise ValueError("manifest.repository and manifest.base_sha are required")
        self.run_dir.mkdir(parents=True,exist_ok=True)
        self.observer_dir.mkdir(parents=True,exist_ok=True)
        write_json(self.manifest_path,manifest)
        self.events.append("RUN_STARTED",layer="semantic",manifest_ref=str(self.manifest_path))
        codebase_identity = f"{repository}\n{base_sha}"
        self.artifacts.publish(
            artifact_id=f"A:Codebase:{self.run_id}",
            artifact_type="Codebase",
            ref=f"git:{repository}@{base_sha}",
            digest=sha256_text(codebase_identity),
            logical_producer_agent_id=None,
            logical_producer_role=None,
        )

    def manifest(self) -> dict[str,Any]:
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))
