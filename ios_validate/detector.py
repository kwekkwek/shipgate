"""Figure out which build system the current directory uses."""

from .adapters import ADAPTERS
from .util import die_harness


def detect_adapter(root, config):
    if config.get("container"):
        from .adapters.xcodebuild import XcodebuildAdapter
        return XcodebuildAdapter(root, config)
    for adapter_cls in ADAPTERS:
        if adapter_cls.detect(root):
            return adapter_cls(root, config)
    die_harness("no supported build system detected — looked for "
                "Project.swift/Workspace.swift (tuist), MODULE.bazel/WORKSPACE "
                "(bazel), *.xcworkspace/*.xcodeproj (xcodebuild), and "
                "Package.swift (spm). Run from the app repo root.")
