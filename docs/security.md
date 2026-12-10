# Segurança das dependências

Um PR falha quando o `poetry.lock` contém um pacote com vulnerabilidade conhecida. O gate é o
`pip-audit` (PyPA), rodando sobre o lock exportado, e está nos dois lugares exigidos pela regra de
*gate parity*: o hook `audit-dependencies` do `.pre-commit-config.yaml` e o passo
**Run Dependency Vulnerability Audit (pip-audit)** do `.github/workflows/tests.yaml`. Os dois
chamam o mesmo script, `bin/audit_dependencies.sh`.

```bash
bash bin/audit_dependencies.sh
```

## Avaliação: pip-audit × Snyk (#90)

O que já existia: CodeQL (SAST), alertas do Dependabot (avisam, não bloqueiam) e atualizações de
versão do Dependabot. A lacuna era só **um gate em CI que falhe diante de dependência vulnerável**.

| Critério | pip-audit | Snyk |
|---|---|---|
| Custo | Gratuito | Camada gratuita limitada; pago acima |
| Conta / segredo | Nenhum | Conta + segredo `SNYK_TOKEN` |
| Escopo | Dependências Python | Dependências, SAST, contêineres, IaC, licenças |
| Base de vulnerabilidades | Serviço padrão `pypi` (avisos da API JSON do PyPI) | Base própria da Snyk |
| Dados enviados | Nome e versão de cada pacote, um `GET pypi.org/pypi/<nome>/<versão>/json` por pacote | Envia o manifesto (e o código, no Snyk Code) |
| Gate | Código de saída (`--strict`) | Checagem de PR |
| Sobreposição com o que existe | Nenhuma (preenche a lacuna) | SAST repete o CodeQL; alertas repetem o Dependabot |

**Decisão: pip-audit.** Cobre exatamente a lacuna, sem conta, sem segredo e sem custo. O ganho
extra da Snyk (base mais rica, PRs de correção) não compensa o token e a camada paga. Nomes e
versões das dependências saem da máquina nas duas ferramentas; a Snyk envia ainda o manifesto
inteiro e, no Snyk Code, o código. Reavaliar apenas se o projeto passar a precisar de SAST
multilinguagem ou de varredura de contêineres/IaC.

## Como funciona

- `poetry export --with dev,docs` gera o lock fixado; `pip-audit --no-deps --disable-pip --strict`
  consulta as bases sem resolver nem criar venv. Audita o que o lock fixa, não o que está instalado.
- Cobre todos os grupos (principal, `dev`, `docs`).
- O export usa `poetry run poetry export`, não `poetry export`: o `poetry-plugin-export` é
  dependência de dev, carregado pelo Poetry do venv e nunca pelo do sistema que o CI usa
  (*"The requested command export does not exist"*).
- O arquivo temporário é removido por um `trap` com aspas duplas (`shellcheck disable=SC2064`):
  a variável é local à função e já não existe quando o `trap` dispara na saída.
- O serviço de vulnerabilidades é o `pypi` padrão do `pip-audit`; não há resolução de dependências
  porque o export já vem totalmente fixado.
- **CI:** passo único, no job Linux / Python 3.12. O `pip-audit` avalia os marcadores de ambiente do
  export contra o interpretador em execução, então cada perna auditaria uma fatia diferente do mesmo
  lock.
- **Local:** o hook só roda quando `pyproject.toml`, `poetry.lock` ou o script mudam, porque
  precisa de rede.

## Limitações conhecidas

- **Só uma fatia do lock é auditada.** O projeto exige Python >=3.11 e o passo roda só em 3.12;
  pacotes com marcador de ambiente (`python_version`, `sys_platform`) fora dessa fatia não são
  vistos. Hoje só o `numpy` aparece com duas versões no lock (uma por faixa de Python); a outra faixa
  não é auditada.
- **Não há execução agendada.** Uma vulnerabilidade nova contra um lock que não mudou só aparece
  no próximo PR; até lá, os alertas do Dependabot cobrem esse intervalo.
- **Uma nova vulnerabilidade pode falhar PRs não relacionados**, já que o passo roda em todo PR. Se
  a base de avisos ficar indisponível, o passo também falha (`--strict`). A saída é corrigir a
  versão no lock ou aceitar o aviso explicitamente.

## Aceitar um aviso

Adicione o ID à lista `IGNORE_VULNS` em `bin/audit_dependencies.sh`, no formato
`"<ID>  # motivo (#issue)"`. Todo ID precisa de motivo escrito e issue de acompanhamento; a lista
começa vazia.
