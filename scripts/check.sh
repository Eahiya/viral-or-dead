#!/usr/bin/env bash
# Runs every lint, type check and test at the same time. Fails if any of them fails.
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
names=() pids=()

run() {
  local name=$1
  shift
  "$@" >"$logs/$name" 2>&1 &
  names+=("$name") pids+=($!)
}

run ruff-lint uv run --frozen ruff check .
run ruff-format uv run --frozen ruff format --check .
run mypy uv run --frozen mypy apps packages conftest.py
run pytest uv run --frozen pytest -q
run eslint npm --prefix apps/web run lint
run typescript npm --prefix apps/web run typecheck
run vitest npm --prefix apps/web test

failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then
    echo "ok    ${names[$i]}"
  else
    echo "FAIL  ${names[$i]}"
    cat "$logs/${names[$i]}"
    failed=1
  fi
done
exit $failed
