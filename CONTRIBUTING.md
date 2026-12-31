# Guia de Contribuição

Obrigado por considerar contribuir com o nosso projeto! Reserve um momento para ler estas diretrizes e garantir uma colaboração tranquila.

## Convenções de Desenvolvimento

### Padrões de Nomes de Variáveis

Usamos as seguintes convenções padronizadas de nomes de variáveis:

| Variável        | Descrição |
|-----------------|-----------|
| `int_cddr`      | Inteiro: dias corridos do prazo de resgate (do aporte à entrega) |
| `int_wddr`      | Inteiro: dias úteis do prazo de resgate (do aporte à entrega) |
| `int_cddt`      | Inteiro: dias corridos do prazo total do investimento (do aporte ao vencimento) |
| `int_wddt`      | Inteiro: dias úteis do prazo total do investimento (do aporte ao vencimento) |
| `int_cddm`      | Inteiro: dias corridos por mês (convenção: 30) |
| `int_wddm`      | Inteiro: dias úteis por mês (convenção: 22) |
| `int_cddy`      | Inteiro: dias corridos por ano (convenção: 365) |
| `int_wddy`      | Inteiro: dias úteis por ano (convenção: 252) |
| `int_cd_bef`    | Inteiro: dias corridos antes (convenção: 1) |
| `int_wd_bef`    | Inteiro: dias úteis antes (convenção: 1) |
| `int_cd_aft`    | Inteiro: dias corridos depois (convenção: 1) |
| `int_wd_aft`    | Inteiro: dias úteis depois (convenção: 1) |
| `int_cd_cap`    | Inteiro: dias corridos de capitalização |
| `int_wd_cap`    | Inteiro: dias úteis de capitalização |
| `int_nper_cd`   | Inteiro: número de períodos (dias corridos) |
| `int_nper_wd`   | Inteiro: número de períodos (dias úteis) |
| `float_pv`      | Valor presente do principal do instrumento (negativo na compra, positivo na venda) |
| `float_fv`      | Valor futuro do principal do instrumento (negativo na compra, positivo na venda) |
| `float_notional`| Valor precificado do contrato em termos absolutos |
| `float_position_value`| Valor contábil atual de mercado, para fins tributários |
| `float_acquisition_basis`| Custo contábil de aquisição, para fins tributários |
| `float_size`    | Tamanho do contrato do instrumento |
| `float_xcg`     | Valor de câmbio para a precificação do instrumento |
| `float_qty`     | Quantidade de instrumentos (positiva na compra, negativa na venda) |
| `date_ref`        | Data de referência |
| `date_xpt`        | Data de vencimento |
| `date_rdm`        | Data de resgate |
| `date_start`        | Data de início |
| `date_end`        | Data de fim |
| `date_current` | Data atual, para fins de iteração |
| `int_n_smp`     | Número de amostras |
| `int_max_retries` | Número máximo de tentativas |

## Estratégia de Branches

**A `main` é protegida: commits e pushes diretos são bloqueados** (`no-commit-to-branch` localmente,
proteção de branch no servidor do GitHub). Toda mudança entra por branch, Pull Request e merge.

### Convenção de Nomes de Branch

Toda branch segue o padrão `<propósito>/<número-da-issue>-<tarefa>`
(por exemplo `feat/42-user-authentication`). O workflow `branch-has-issue` rejeita uma
branch sem o número da issue, exceto `release/`, `dependabot/` e `renovate/`.

**Propósitos disponíveis:**

| Propósito       | Formato                     | Quando usar |
|-----------------|-----------------------------|-------------|
| Feature         | `feature/<N>-<nome>` ou `feat/<N>-<nome>` | Funcionalidade nova |
| Bugfix          | `bugfix/<N>-<descrição>` ou `fix/<N>-<descrição>` | Correção de defeito |
| Hotfix          | `hotfix/<N>-<descrição>` | Correções críticas em produção |
| Release         | `release/<versão>` | Preparação de versão |
| Documentation   | `docs/<N>-<descrição>` | Atualização de documentação |
| Refactor        | `refactor/<N>-<descrição>` | Melhorias de código |
| Chore           | `chore/<N>-<descrição>` | Manutenção do projeto |

**Exemplos:**
- `feat/42-user-authentication`
- `fix/57-login-validation-issue`
- `docs/63-update-api-reference`

## Padrões de Mensagem de Commit

Todo commit segue a especificação [Conventional Commits](https://www.conventionalcommits.org/): `<tipo>(<escopo>): <descrição>`.
As mensagens de commit são escritas em inglês, porque fazem parte do registro técnico.

**Tipos disponíveis:**

| Tipo       | Finalidade |
|------------|------------|
| `build`    | Mudanças no build ou nas dependências |
| `ci`       | Mudanças na configuração de CI |
| `docs`     | Atualizações de documentação |
| `feat`     | Funcionalidades novas |
| `fix`      | Correções de defeitos |
| `perf`     | Melhorias de desempenho |
| `refactor` | Reestruturação de código |
| `style`    | Mudanças de formatação |
| `test`     | Inclusão ou alteração de testes |
| `chore`    | Tarefas de manutenção |
| `revert`   | Reversão de mudanças |
| `bump`     | Atualização de versão |

**Exemplos:**
- `feat(auth): implement OAuth2 integration`
- `fix(calculations): correct rounding errors in tax computation`
- `docs(readme): add installation instructions`

## Configuração do Ambiente de Desenvolvimento

1. **Gerenciamento de dependências**:
   - Use o Poetry (versão definida em `requirements.txt`)
   - Evite adicionar bibliotecas redundantes: confira o `pyproject.toml` antes
   - Rode `poetry install` para preparar o ambiente de desenvolvimento

2. **Hooks de pre-commit**:
   - Instale com `make precommit`
   - Isso habilita, automaticamente:
     - Lint de código
     - Formatação
     - Varredura de vulnerabilidades de segurança
     - Detecção de arquivos grandes
     - Detecção de chaves secretas

3. **Framework de testes**:
   - Mantenha a estrutura padrão de arquivos:
     - Implementação: `src/<nome_da_feature>.py`
     - Testes: `tests/test_<nome_da_feature>.py`
   - Rode a validação completa com: `make test_feat MODULE=<nome_da_feature>`
        - Esse comando executa:
            - **Ruff**: lint, formatação e sinalização de recursos obsoletos do Python
            - **Codespell**: verificação ortográfica em comentários e docstrings
            - **Testes automatizados**: todos os casos de teste que seguem os padrões do projeto
   - Garanta 100% de cobertura de testes nos componentes críticos
   - Rode os testes localmente antes de enviar as mudanças

4. **Desenvolvimento guiado por testes**:
   - Escreva os testes antes da implementação sempre que possível
   - Inclua operações normais, casos de borda, condições de erro, validação de tipos e verificação dos exemplos das docstrings
   - Mantenha fixtures para os cenários complexos
   - Recomenda-se usar o UNIT_TEST_TEMPLATE.md para gerar testes unitários com IA, de modo a aplicar as boas práticas de desenvolvimento guiado por testes e seguir os padrões do projeto

### Guardas de Qualidade de Código e de Testes

Cada guarda roda como hook de pre-commit e como passo de CI (`.github/workflows/tests.yaml`):

| Guarda | Regra | Saída permitida |
|---|---|---|
| `check_function_length.py` | uma função tem no máximo 60 linhas, sem contar a docstring | divida-a |
| `check_complexity.sh` | complexidade ciclomática: testes 1, src 2, bin 8 (mais a profundidade de aninhamento) | `# complexity-ok: <motivo>` no `def` |
| `check_dead_code.py` | nenhum código que o vulture prove não referenciado (confiança >=80%) | apague-o |
| `check_all_exports.py` | o `__all__` de um pacote nomeia todo membro público dos seus submódulos | exporte-o |
| `check_one_assert.py` | um ponto de asserção por teste unitário; zero falha em qualquer lugar | `# one-assert-ok: <motivo>` |
| `check_fixture_scope.py` | um escopo de fixture diferente de função exige um motivo escrito | `# fixture-scope-ok: <motivo>` |
| `check_assertion_weakening.py` | um PR não pode afrouxar um teste em silêncio | `test-change-ok: <motivo>` no corpo do PR |
| `check_gate_integrity.py` | um PR não pode enfraquecer uma verificação em silêncio | `gate-change-ok: <motivo>` no corpo do PR |
| `check_coverage_floor.py` | o `omit` do `.coveragerc` nunca engole código de `ingestion/` | estreite o glob |
| `check_required_checks_sync.py` | todo contexto de `bin/required-checks.txt` é emitido por um job que roda em todo PR | edite os dois juntos |
| `check_layer_imports.py` | todo import de `src/` obedece ao `.layer-policy.yaml` (fornecedores só por uma costura em `_internal/utils`) | corrija o import, ou adicione um `allow` com motivo |
| `check_dynamic_version_stub.py` | com o poetry-dynamic-versioning ligado, `[tool.poetry] version` fica em `0.0.0` | restaure o stub |
| `check_description_sync.sh` | `pyproject.toml` e `mkdocs.yml` trazem a mesma descrição do projeto, escrita em pt-BR quando o `mkdocs.yml` declara `theme.language: pt-BR` (essa verificação é ignorada, com aviso, até o `bin/check_docs_language.py` chegar com a #397; o desvio no script deve ser removido nessa hora); a About do GitHub também é comparada quando há `GH_TOKEN`/`GITHUB_TOKEN` | edite os dois juntos |
| `pin_contract_oracle.py` | (auxiliar, não é guarda) gera a tupla de colunas de um `FileContract` e a fixture só com o header a partir de um header real da CVM | rode `poetry run python bin/pin_contract_oracle.py --help` |

As cinco primeiras são anteriores a boa parte desta árvore, então rodam pelo `bin/quality_ratchet.py`
contra um baseline por arquivo (`bin/quality_baseline.txt`, `<guarda> <contagem> <caminho>`). Um
arquivo **novo** responde à guarda por inteiro; um arquivo existente não pode passar da sua
contagem, e quando uma correção o leva **abaixo** dela, o gate falha até você baixar o baseline:

```bash
poetry run python bin/quality_ratchet.py <guarda> --write-baseline <comando da guarda>
# por exemplo: poetry run python bin/quality_ratchet.py complexity --write-baseline bash bin/check_complexity.sh
```

O `check_dead_code.py` é ignorado quando o `vulture` não está instalado localmente; o CI o instala,
então lá ele sempre roda.

## Deriva em Relação ao Template

O repositório carrega um carimbo de proveniência do BlueprintX (`.blueprintx-provenance.yaml`). Para
compará-lo com o template atual, rode `python bin/check_template_drift.py --root . --blueprintx-root <checkout>`
(ou defina `BLUEPRINTX_TEMPLATE_ROOT`); é um relatório, não um gate. O `bin/template_update.py` é um
ensaio a menos que receba `--apply`; o `--apply` grava arquivos numa branch
`chore/template-update-<short-sha>`, só move o `blueprintx_commit` quando todo arquivo foi aplicado
sem conflito, e sai com código 1 caso contrário. Veja [Atualização do template](docs/template-updates.md)
para os limites conhecidos.

### Guards de documentação e higiene

Também importados do `python-common` do BlueprintX. Cada guard é um hook de pre-commit e tem um
passo equivalente no CI. Todos passam na árvore atual, então nenhum precisa de baseline:

| Guard | Regra | Escape hatch |
|---|---|---|
| `check_docs_code_refs.py` | um `from x import y` absoluto em um bloco `python` de `docs/` ou `README.md` resolve contra `src/` | `<!-- docs-refs-ok: <motivo> -->` acima do bloco |
| `check_docs_gap.py` | toda página publicada de `docs/` está no `nav` do `mkdocs.yml` e o `nav` tem no máximo 8 entradas no topo. Se `docs/CLAUDE.md` tiver uma tabela `## 1. File index`, ela também precisa listar toda página (hoje o arquivo não tem essa tabela, então esta camada não roda) | `exclude_docs` para uma página que não deve ser publicada |
| `check_identifier_masking.py` | nenhum CPF/CNPJ mascarado comparado direto em SQL (`=`, `!=`, `<>`), em `==`/`!=` ou em argumento nomeado (casa zero linhas e não levanta erro). Não cobre `IN`, `LIKE`, `BETWEEN` nem `.eq`, `.isin` e `.loc` do pandas | `# identifier-mask-ok: <motivo>` |
| `check_secrets.sh` | o gitleaks não encontra segredo (mudanças staged no hook, histórico completo no CI, que faz checkout com `fetch-depth: 0`) | uma entrada estreita e justificada em `.gitleaks.toml`. A própria `.gitleaks.toml` está na allowlist de caminhos, então nunca cole um segredo nela |
| `check_clean_index.sh` | hook de pre-push e passo de CI: o índice está vazio, porque um commit rejeitado o deixa populado e o push enviaria o commit anterior | `SKIP=check-clean-index git push` (pula só este hook) |

`check_secrets.sh` é ignorado localmente quando o `gitleaks` não está instalado; o `.gitleaks.toml` usa `[[allowlists]]`, que exige o gitleaks 8.25 ou mais novo (o CI fixa a 8.30.1), e uma versão mais antiga falha como erro de ferramenta, nunca como "sem vazamentos"; o CI define
`GITLEAKS_REQUIRED=1`, então a falta do binário falha lá. O `secret_scan.yaml` adiciona o
GitGuardian por cima quando o segredo `GITGUARDIAN_API_KEY` existe e avisa quando ele não existe.
O esqueleto que o gate de docs impõe é declarado em `docs/.docs-skeleton.yaml` e mantido em
sincronia com `bin/check_docs_sections.py` por um teste unitário. Os scripts que rodam no job
Windows do CI imprimem só ASCII, porque o console dele não codifica símbolos como o check.

## Processo de Pull Request

1. **Abra uma issue primeiro**:
   - Confira as issues existentes na página de [Issues do GitHub](../../issues) deste repositório
   - Abra uma issue nova com o template do repositório se não houver uma para o seu trabalho
   - Diga o que você quer mudar e por quê, e liste os arquivos que serão tocados
   - Em trabalhos não triviais, espere a issue ser aceita antes de escrever código

2. **Crie a branch a partir da branch padrão**:
   - Nomeie como `<tipo>/<número-da-issue>-<slug>` (por exemplo `feat/42-user-authentication`);
     veja "Convenção de Nomes de Branch" acima

3. **Abrindo o PR**:
   - Coloque `Closes #<N>` no corpo do PR para que a issue feche quando o PR for mesclado
   - Preencha o template de PR por completo
   - Inclua:
     - Descrição detalhada
     - Mudanças feitas
     - Testes realizados
     - Atualizações de documentação
     - Qualquer dívida técnica criada

4. **Revisão de código**:
   - O CodeRabbit é chamado para revisar automaticamente quando o PR é aberto, reaberto ou sai
     de rascunho (`.github/workflows/coderabbit_trigger.yaml`). Ele não revisa por conta própria
     aqui, porque o repositório tem menos de 10 estrelas. Para pedir de novo à mão, comente
     `@coderabbitai review`. Se o CodeRabbit responder "rate limited", o `Review Retry` pede de
     novo quando o limite passar.
   - O `Review threads answered` (`review_threads.yaml`) fica vermelho até que toda thread de
     revisão tenha uma resposta sua dizendo o que mudou e por quê, esteja resolvida, e um revisor
     tenha revisado o último commit. Resolver uma thread não o roda de novo, então rode a
     verificação outra vez depois.
   - O `PR Quality Gate` (`pr-gate.yaml`) rotula o PR e mantém um comentário de status atualizado.
     Depois do merge, o `Reconcile Merged PRs` fecha as issues ligadas e apaga a branch.
   - Espere feedback construtivo
   - Responda a todos os comentários da revisão
   - Atualize a documentação conforme necessário
   - Mantenha os commits organizados de forma lógica

5. **Aprovação do merge**:
   - Exige pelo menos uma aprovação
   - Todos os testes devem passar
   - A cobertura de código não deve diminuir
   - A documentação deve estar atualizada

### Guardas de Baseline-Ratchet: o PR do Baseline Entra Primeiro

Uma guarda de baseline-ratchet tolera o que existe hoje e dá a todo arquivo novo um orçamento
zero. O orçamento de comentários (`bin/check_comment_budget.py`, baseline `comment_budget_baseline.txt`)
é a guarda atual. O baseline é um retrato da branch padrão, então todo PR que entra antes do PR
que o cria ou o regenera adiciona arquivos para os quais o retrato não tem linha, e esse PR fica
vermelho a cada atualização de branch, sem culpa própria.

- **O PR que cria ou regenera um baseline entra primeiro.** Segure a fila de merge até ele
  chegar; numa fila serial, caso contrário, ela nunca converge, e um PR de baseline vermelho
  empurrado para o fim da fila continua vermelho.
- **As violações novas de um PR posterior são de quem o escreveu corrigir, nunca de baselinar.**
  Não regenere o baseline para absorvê-las; o ratchet só desce.
- O `--write-baseline` registra o commit medido numa linha `base <sha>` (`unknown` quando o git
  não está disponível) e o imprime. Uma execução que falha imprime `baselined at <sha>, HEAD is
  at <sha>`, de modo que um baseline velho aparece no log do CI em vez de parecer um PR quebrado.

## Boas Práticas

- **Mantenha as branches focadas**: uma funcionalidade ou correção por branch
- **Faça commits pequenos e frequentes**: são mais fáceis de revisar
- **Escreva mensagens de commit descritivas**: explique o porquê, não só o quê
- **Atualize a documentação**: ao adicionar funcionalidades novas
- **Siga os padrões existentes**: mantenha a consistência
- **Comunique-se cedo**: se estiver travado ou precisar de esclarecimento

Agradecemos suas contribuições e esperamos colaborar com você!
