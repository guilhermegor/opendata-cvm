#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/common.sh"

main() {
	local str_probe int_probe=0
	str_probe="$(LC_ALL=C git rev-parse --is-inside-work-tree 2>&1)" || int_probe=$?
	if [[ "$int_probe" -ne 0 ]]; then
		if [[ "$str_probe" == *"not a git repository"* ]]; then
			return 0
		fi
		print_status "error" "Push blocked: git could not inspect this repository: $str_probe"
		return 1
	fi

	local int_rc=0
	git diff --cached --quiet || int_rc=$?
	if [[ "$int_rc" -eq 0 ]]; then
		return 0
	fi
	if [[ "$int_rc" -ne 1 ]]; then
		print_status "error" "Push blocked: 'git diff --cached' failed (exit $int_rc) - the index could not be read."
		return 1
	fi

	print_status "error" "Push blocked: the index is not empty (staged changes with no commit)."
	print_status "error" "This usually means a commit was REJECTED after 'git add' ran (or you staged work for the next commit) -"
	print_status "error" "the push would ship the PREVIOUS commit and still print success."
	print_status "error" ""
	print_status "error" "Staged but uncommitted:"
	git diff --cached --name-only | sed 's/^/    /' >&2
	print_status "error" ""
	print_status "error" "Fix: re-run the commit and read its FULL output (never pipe it through"
	print_status "error" "tail/grep - that is how the rejection scrolls off), then confirm HEAD"
	print_status "error" "moved with 'git log --oneline -1'."
	print_status "error" "Deliberate exception: 'SKIP=check-clean-index git push'."
	return 1
}

main "$@"
