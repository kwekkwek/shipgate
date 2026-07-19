"""Adapter registry, in detection-precedence order: tuist before xcodebuild
(a generated project would otherwise mask the tuist source of truth), bazel
before xcodebuild (a workspace may contain checked-in projects), xcodebuild
before spm (repos with a project AND a Package.swift build via Xcode)."""

from .bazel import BazelAdapter
from .spm import SpmAdapter
from .tuist import TuistAdapter
from .xcodebuild import XcodebuildAdapter

ADAPTERS = [TuistAdapter, BazelAdapter, XcodebuildAdapter, SpmAdapter]
