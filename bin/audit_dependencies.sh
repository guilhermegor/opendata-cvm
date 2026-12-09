#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/common.sh"

IGNORE_VULNS=()

audit_lock() {
	local req_file="$1"
	local -a args=(-r "$req_file" --no-deps --disable-pip --strict)
	local entry

	for entry in "${IGNORE_VULNS[@]+"${IGNORE_VULNS[@]}"}"; do
		args+=(--ignore-vuln "${entry%% *}")
	done

	print_status "info" "pip-audit over poetry.lock (all groups)"
	bash "$SCRIPT_DIR/poetry_exec.sh" run poetry export --with dev,docs -f requirements.txt \
		--without-hashes -o "$req_file"
	bash "$SCRIPT_DIR/poetry_exec.sh" run pip-audit "${args[@]}"
}

main() {
	local req_file
	req_file="$(mktemp)"
	# shellcheck disable=SC2064
	trap "rm -f '$req_file'" EXIT

	cd "$SCRIPT_DIR/.." || exit 1
	audit_lock "$req_file"
	print_status "success" "pip-audit OK"
}

main "$@"
