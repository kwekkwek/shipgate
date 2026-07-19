#!/bin/bash
# Install the ios-validate harness into an iOS app repo.
# Copies ./validate and .claude/skills/ios-validate/SKILL.md; never
# overwrites existing files unless --force is given.
set -euo pipefail

usage() {
    echo "usage: $0 [--force] /path/to/app-repo" >&2
    exit 2
}

FORCE=0
TARGET=""
for arg in "$@"; do
    case "$arg" in
        --force) FORCE=1 ;;
        -h|--help) usage ;;
        -*) echo "install.sh: unknown flag: $arg" >&2; usage ;;
        *) [ -n "$TARGET" ] && usage; TARGET="$arg" ;;
    esac
done
[ -n "$TARGET" ] || usage

HERE="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$TARGET" ]; then
    echo "install.sh: target is not a directory: $TARGET" >&2
    exit 2
fi
TARGET="$(cd "$TARGET" && pwd)"

if ! ls "$TARGET"/*.xcworkspace "$TARGET"/*.xcodeproj >/dev/null 2>&1 \
   && [ ! -e "$TARGET/Package.swift" ] && [ ! -e "$TARGET/Project.swift" ] \
   && [ ! -e "$TARGET/MODULE.bazel" ] && [ ! -e "$TARGET/WORKSPACE" ]; then
    echo "warning: no supported build system found in $TARGET (xcodeproj/xcworkspace, Package.swift, Project.swift, MODULE.bazel/WORKSPACE) — ./validate expects the app repo root" >&2
fi

install_file() {
    src="$1"; dst="$2"
    if [ -e "$dst" ]; then
        if cmp -s "$src" "$dst"; then
            echo "  up to date: $dst"
            return
        fi
        if [ "$FORCE" -eq 0 ]; then
            echo "  SKIPPED (exists, differs — rerun with --force to overwrite): $dst"
            return
        fi
        echo "  overwrote:  $dst"
    else
        echo "  installed:  $dst"
    fi
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
}

echo "Installing ios-validate into $TARGET"
install_file "$HERE/validate" "$TARGET/validate"
chmod +x "$TARGET/validate"
(cd "$HERE" && find ios_validate -name '*.py' -not -path '*/__pycache__/*') | while read -r rel; do
    install_file "$HERE/$rel" "$TARGET/$rel"
done
install_file "$HERE/.claude/skills/ios-validate/SKILL.md" \
             "$TARGET/.claude/skills/ios-validate/SKILL.md"

echo
echo "Next steps:"
echo "  cd $TARGET && ./validate quick"
echo "  If the project has multiple schemes: export IOS_VALIDATE_SCHEME=YourScheme"
echo "  First real run: sanity-check one known error's file:line:col against Xcode's."
