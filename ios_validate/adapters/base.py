"""Adapter contract. An adapter owns the build/test/snapshot stages for one
build system; stage methods return (issues, failed) and may append to notes
and artifacts. Unimplemented stages are a harness error (exit 2), never a
silent skip."""

from ..util import die_harness


class Adapter:
    name = "base"

    def __init__(self, root, config):
        self.root = root
        self.config = config

    @classmethod
    def detect(cls, root):
        return False

    def preflight(self, notes):
        """Die with an actionable message if the toolchain is unusable."""

    def dry_run_commands(self, stages):
        """Lines describing what the given stages would execute."""
        return [f"({self.name}: no dry-run info for {', '.join(stages)})"]

    def _not_implemented(self, stage):
        die_harness(f"stage '{stage}' is not implemented for the "
                    f"{self.name} adapter yet")

    def build(self, notes, artifacts):
        self._not_implemented("build")

    def test(self, notes, artifacts):
        self._not_implemented("test")

    def snapshot(self, notes, artifacts):
        self._not_implemented("snapshot")
