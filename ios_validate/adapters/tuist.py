"""Tuist adapter: Project.swift generates an Xcode project; when the
generated .xcodeproj/.xcworkspace exists, every stage delegates to the
xcodebuild adapter, otherwise the fix is `tuist generate`."""

from pathlib import Path

from .base import Adapter
from .xcodebuild import XcodebuildAdapter
from ..util import die_harness


class TuistAdapter(Adapter):
    name = "tuist"

    @classmethod
    def detect(cls, root):
        return any((Path(root) / marker).exists()
                   for marker in ("Project.swift", "Workspace.swift"))

    def __init__(self, root, config):
        super().__init__(root, config)
        self.delegate = (XcodebuildAdapter(root, config)
                         if XcodebuildAdapter.detect(root) else None)

    def preflight(self, notes):
        if self.delegate is None:
            die_harness("tuist project without a generated Xcode project — "
                        "run: tuist generate, then rerun ./validate")
        notes.append("tuist project — using the generated Xcode project via xcodebuild")
        self.delegate.preflight(notes)

    def dry_run_commands(self, stages):
        if self.delegate is None:
            return ["(tuist: run `tuist generate` first)"]
        return self.delegate.dry_run_commands(stages)

    def build(self, notes, artifacts):
        return self.delegate.build(notes, artifacts)

    def test(self, notes, artifacts):
        return self.delegate.test(notes, artifacts)

    def snapshot(self, notes, artifacts):
        return self.delegate.snapshot(notes, artifacts)
