# Work ledger — #424 backport da fronteira de idioma e da costura purepii-br

Branch `chore/424-blueprintx-language-backport`. Fecha **#424**.

## Itens

- [x] `bin/check_description_sync.sh` + `bin/lib/description_sources.py` + `tests/unit/test_description_sync_gate.py` vendorizados do template (blueprintx#1179).
- [x] `br_identifiers.py` vira reexportação do `purepii_br`; `purepii-br = "^2.1.0"` declarado e relock feito (blueprintx#1142).
- [x] `tests/unit/test_br_identifiers.py` vendorizado (o repo não tinha teste algum para o módulo).
- [x] `CONTRIBUTING.md` em pt-BR e `SECURITY.md` com a linha pt-BR (blueprintx#1182).
- [x] Cabeçalhos do template de issue `task.md` em inglês.
- [ ] Depois do merge: reescrever os cabeçalhos `## Objetivo` / `## Critério de aceite` das issues abertas (o orquestrador faz).
- [ ] Com a #397: remover o desvio de `check_ptbr` e o `skipif` dos testes de idioma.
