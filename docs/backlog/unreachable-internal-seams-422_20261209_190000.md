# Unreachable _internal/utils seams - #422

Branch: `refactor/422-unreachable-seams` · Issue: #422 · PATCH

- [x] `introspection`: keep, imported by tests and `bin/check_contract_drift.py`
- [x] `text`: delete, no importer anywhere
- [x] `logs` / `logs_emitter`: delete, no importer; `retry/log_emitter` is the live seam
- [x] drop baseline entries and stale doc cites
- [x] full unit suite green (4321 passed)
- [x] review: drop stale logs/text/LogsEmitter references (CodeRabbit)
