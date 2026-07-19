"""Bazel adapter: detection only in v1; every stage is an explicit exit-2."""

from pathlib import Path

from .base import Adapter
from ..util import die_harness


class BazelAdapter(Adapter):
    name = "bazel"

    @classmethod
    def detect(cls, root):
        return any((Path(root) / marker).exists()
                   for marker in ("MODULE.bazel", "WORKSPACE", "WORKSPACE.bazel"))

    def preflight(self, notes):
        die_harness("this is a Bazel workspace, and the bazel adapter is not "
                    "implemented in v1 — no tier can run here yet")
