# **Fundos estruturados (`fidc`, `fii`, `fip`, `fiagro`, `fie`)**

Portal roots `fidc/`, `fii/`, `fip/`, `fiagro/` e `fie/` — os fundos com informe próprio, fora do `fi/`. Agrupados porque cada um é pequeno (de 1 a 4 datasets) e compartilham o mesmo molde: informes periódicos particionados por ano ou mês.

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `InfMensalFidcTab*Reader` (18 readers)

`opendata_cvm.ingestion.fidc.InfMensalFidcTab{I,II,III,IV,V,VI,VII,VIII,IX,X,X1,X11,X2,X3,X4,X5,X6,X7}Reader`

Os 18 membros de `inf_mensal_fidc_AAAAMM.zip` — as tabelas do **Informe Mensal FIDC** (Tabelas I–X
mais as sub-tabelas de X), um reader por membro. Inaugura o *portal root* `fidc/`. Página completa:
[Informe Mensal FIDC](../ingestion/inf_mensal_fidc.md).

Todos têm a mesma assinatura, **com `date_ref`** (dump particionado por mês), e baixam o **mesmo**
ZIP mensal:

##### `InfMensalFidcTabIReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 17)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do mês de referência seleciona o dump `AAAAMM`. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os 18 CSVs. Cada `read()` baixa o ZIP de novo e sobrescreve o salvo por outro reader no mesmo `path_raw`. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por tabela** — veja a página. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas daquela tabela no mês. `DT_COMPTC` vira `datetime.date`; as demais são texto
exato (monetários/quantidades/percentuais/contagens **nunca `float`**). As sub-tabelas são longas
(muitas linhas por fundo), **sem grão único**. Levanta `OSError`, `ContractError` ou `ValueError`
(membro do mês ausente).

```python
from datetime import date
from opendata_cvm import RetryPolicy
from opendata_cvm.ingestion.fidc import InfMensalFidcTabIVReader

pl = InfMensalFidcTabIVReader(date_ref=date(2025, 6, 1)).read()          # padrão do módulo
cls_retry_policy = RetryPolicy(int_max_attempts=10, float_max_wait_s=30.0)
pl = InfMensalFidcTabIVReader(date_ref=date(2025, 6, 1), retry_policy=cls_retry_policy).read()  # override
```

#### `InfMensalFii*Reader` (3 readers)

`opendata_cvm.ingestion.fii.InfMensalFii{Geral,AtivoPassivo,Complemento}Reader`

Os 3 membros de `inf_mensal_fii_AAAA.zip` — o **Informe Mensal FII**, um reader por membro.
Inaugura o *portal root* `fii/`. Página completa: [Informe Mensal FII](../ingestion/inf_mensal_fii.md).

⚠️ **O dump é particionado por ANO, não por mês**, apesar de ser o informe mensal: um
`inf_mensal_fii_2025.zip` traz os doze meses de 2025. O `date_ref` seleciona o **ano** (mês e dia
são ignorados); filtre `Data_Referencia` no frame para um único mês.

##### `InfMensalFiiGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 2)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. O ano corrente é parcial por definição. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os 3 CSVs. Cada `read()` baixa o ZIP de novo e sobrescreve o salvo por outro reader no mesmo `path_raw`. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas daquele membro no **ano** — todos os doze meses, uma linha por (fundo, mês,
versão). **Sem chave única:** um mês reenviado repete (filtre por `Versao`). As colunas `Data_*`
viram `datetime.date` (vazios → `NaT`); as demais são texto exato. Levanta `OSError`,
`ContractError` ou `ValueError` (membro do ano ausente).

```python
from datetime import date
from opendata_cvm.ingestion.fii import InfMensalFiiComplementoReader

df_ = InfMensalFiiComplementoReader(date_ref=date(2025, 6, 15)).read()   # o ANO de 2025
junho = df_[df_["Data_Referencia"] == date(2025, 6, 1)]
```

#### `DfinFiiReader`

`opendata_cvm.ingestion.fii.DfinFiiReader`

O **índice** das demonstrações financeiras dos FII (`dfin_fii_AAAA.csv`) — uma linha por documento
entregue. Página completa: [DFIN FII](../ingestion/dfin_fii.md).

⚠️ **É um índice, não uma demonstração.** A coluna `Link_Download` aponta para o documento no fnet
da B3; o reader a **devolve como texto e não a segue**. É um **CSV solto** (não ZIP), particionado
por **ano** (`date_ref` seleciona o ano).

##### `DfinFiiReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o `.csv` baixado. Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve uma linha por documento entregue no ano. `Data_Referencia` e `Data_Entrega` viram
`datetime.date`; as demais colunas — incluindo `Link_Download` e `Versao` — são texto exato.
**Sem chave única:** um fundo entrega muitos documentos, e um reenvio repete com `Versao` maior.
Levanta `OSError` ou `ContractError`.

```python
from datetime import date
from opendata_cvm.ingestion.fii import DfinFiiReader

df_ = DfinFiiReader(date_ref=date(2025, 6, 15)).read()   # o ANO de 2025
# df_[["CNPJ_Fundo_Classe", "Data_Referencia", "Versao", "Link_Download"]]
```

#### `InfTrimestralFii*Reader` (16 readers)

`opendata_cvm.ingestion.fii.InfTrimestralFii{Geral,Complemento,Ativo,AtivoGarantiaRentabilidade,Direito,Imovel,ImovelDesempenho,ImovelRendaAcabadoContrato,ImovelRendaAcabadoInquilino,Terreno,AquisicaoImovel,AquisicaoTerreno,AlienacaoImovel,AlienacaoTerreno,RentabilidadeEfetiva,ResultadoContabilFinanceiro}Reader`

Os 16 membros de `inf_trimestral_fii_AAAA.zip` — o **Informe Trimestral FII**, um reader por membro.
Página completa: [Informe Trimestral FII](../ingestion/inf_trimestral_fii.md).

⚠️ **Particionado por ANO, não por trimestre.** O `date_ref` seleciona o **ano**; filtre
`Data_Referencia` no frame para um único trimestre. `CNPJ_Fundo_Classe` é a única coluna validada
como CNPJ.

##### `InfTrimestralFiiGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 15)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os 16 CSVs. Cada `read()` baixa o ZIP de novo e sobrescreve o salvo por outro reader no mesmo `path_raw`. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas daquele membro no **ano** — todos os quatro trimestres. **Sem chave única:** a
maioria dos membros é longa (um ativo/imóvel/contrato/inquilino/transação por linha). As `Data_*`
viram `datetime.date` (vazios → `NaT`); as demais são texto exato. Levanta `OSError`,
`ContractError` ou `ValueError` (membro do ano ausente).

```python
from datetime import date
from opendata_cvm.ingestion.fii import InfTrimestralFiiImovelReader

df_ = InfTrimestralFiiImovelReader(date_ref=date(2025, 6, 15)).read()   # o ANO de 2025
primeiro_tri = df_[df_["Data_Referencia"] == date(2025, 3, 31)]
```

#### `InfAnualFii*Reader` (12 readers)

`opendata_cvm.ingestion.fii.InfAnualFii{Geral,Complemento,AtivoAdquirido,AtivoTransacao,AtivoValorContabil,DistribuicaoCotistas,DiretorResponsavel,ExperienciaProfissional,PrestadorServico,Processo,ProcessoSemelhante,RepresentanteCotista}Reader`

Os 12 membros de `inf_anual_fii_AAAA.zip` — o **Informe Anual FII**, um reader por membro. **Com ele
o portal root `fii/` fica completo (4/4).** Página completa:
[Informe Anual FII](../ingestion/inf_anual_fii.md).

Particionado por **ano** — aqui a partição é natural (é o informe *anual*). ⚠️ Dois pontos:
`Link_Download_Anexo` (em `complemento`) é **devolvido como texto e não seguido**; e o **`CPF`** (em
`diretor_responsavel` / `representante_cotista`) é **dado pessoal**, lido como texto exato e nunca
validado como CNPJ.

##### `InfAnualFiiGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 11)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os 12 CSVs. Cada `read()` baixa o ZIP de novo e sobrescreve o salvo por outro reader no mesmo `path_raw`. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas daquele membro no ano. **Sem chave única:** a maioria dos membros é longa (um
ativo/transação/processo/prestador/diretor por linha). As `Data_*` viram `datetime.date` (vazios →
`NaT`); as demais são texto exato. Levanta `OSError`, `ContractError` ou `ValueError` (membro do ano
ausente).

```python
from datetime import date
from opendata_cvm.ingestion.fii import InfAnualFiiProcessoReader

df_ = InfAnualFiiProcessoReader(date_ref=date(2025, 6, 15)).read()   # o ANO de 2025
# uma linha por processo: Juizo, Instancia, Data_Instauracao, Valor_Causa, Chance_Perda…
```

#### `InfTrimestralFipReader` · `InfQuadrimestralFipReader` (2 readers)

`opendata_cvm.ingestion.fip.InfTrimestralFipReader` · `opendata_cvm.ingestion.fip.InfQuadrimestralFipReader`

Os dois informes periódicos dos **FIP** (`inf_trimestral_fip_AAAA.csv`, `inf_quadrimestral_fip_AAAA.csv`),
que **inauguram o portal root `fip/`**. O trimestral é o regime **pré-RCVM 175** (2010–2023); o
quadrimestral o substituiu no **pós-175** (a partir de 2024). Conteúdo quase idêntico — a única
diferença estrutural é o identificador do fundo (`CNPJ_FUNDO` vs `TP_FUNDO_CLASSE` +
`CNPJ_FUNDO_CLASSE`). Página completa: [Informes periódicos FIP](../ingestion/inf_fip.md).

CSVs soltos (não ZIP), particionados por **ano** — o `date_ref` seleciona o ano. Apenas `DT_COMPTC`
vira `date`; dinheiro e cota ficam texto exato.

##### `InfTrimestralFipReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para o quadrimestral)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o CSV bruto (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve uma linha por fundo (ou fundo/classe) por período de competência. **Sem chave única.**
Levanta `OSError` ou `ContractError`.

```python
from datetime import date
from opendata_cvm.ingestion.fip import InfQuadrimestralFipReader

df_ = InfQuadrimestralFipReader(date_ref=date(2024, 8, 15)).read()   # o ANO de 2024
# df_[["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "VL_PATRIM_LIQ", "VL_CAP_INTEGR"]]
```

#### `InfMensalFiagroReader` · `InfMensalFiagroSubclasseReader` (2 readers)

`opendata_cvm.ingestion.fiagro.InfMensalFiagroReader` · `opendata_cvm.ingestion.fiagro.InfMensalFiagroSubclasseReader`

Os dois membros do Informe Mensal dos **FIAGRO** (`inf_mensal_fiagro_AAAAMM.zip`), que
**inauguram o portal root `fiagro/`**. `InfMensalFiagroReader` lê o informe proper (133 colunas,
uma linha por classe por mês); `InfMensalFiagroSubclasseReader` lê o desdobramento por subclasse
(6 colunas, longo). Página completa: [Informe Mensal FIAGRO](../ingestion/inf_mensal_fiagro.md).

ZIP **particionado por mês** (`AAAAMM`, série a partir de `202505`) — o `date_ref` seleciona o
mês; o membro é escolhido por **nome exato**. Nomenclatura pós-RCVM 175 (chave `CNPJ_Classe`).

##### `InfMensalFiagroReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para a subclasse)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **mês** de referência — só ano e mês são lidos. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP bruto e os CSVs (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas do mês para o membro. **Sem chave única** (a subclasse é naturalmente longa).
Datas viram `date` (três colunas no informe, uma na subclasse); dinheiro/quantidade/percentual
ficam texto exato. Levanta `OSError`, `ContractError` ou `ValueError`.

```python
from datetime import date
from opendata_cvm.ingestion.fiagro import InfMensalFiagroReader

df_ = InfMensalFiagroReader(date_ref=date(2025, 6, 1)).read()   # o MÊS 2025-06
# df_[["CNPJ_Classe", "Data_Referencia", "Patrimonio_Liquido", "Valor_Patrimonial_Cotas"]]
```

#### `BalanceteFieReader` · `BalancoFieReader` · `MedidasMesFieReader` (3 readers)

`opendata_cvm.ingestion.fie.BalanceteFieReader` · `opendata_cvm.ingestion.fie.BalancoFieReader` ·
`opendata_cvm.ingestion.fie.MedidasMesFieReader`

Os três datasets dos **FIE** (Fundos de Investimento Especialmente constituídos), que **completam o
portal root `fie/`**. Página completa: [FIE](../ingestion/fie.md). Não há `FIE/CAD`.

- `BalanceteFieReader` — `balancete_fie_AAAAMM.zip` (ZIP de 1 membro), **mensal** (202401→), balancete
  contábil. Pós-RCVM 175 (`CNPJ_FUNDO_CLASSE`).
- `BalancoFieReader` — `balanco_fie_AAAA.zip` (ZIP de 1 membro), **anual**, balanço patrimonial.
  **Descontinuado em 2020**; pré-175 (`CNPJ_FUNDO`).
- `MedidasMesFieReader` — `medidas_mes_fie_AAAAMM.csv` (CSV solto), **mensal**, patrimônio líquido e
  número de cotistas. `FIE/MEDIDAS` é irmão de `FIE/DOC`.

##### `BalanceteFieReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros dois)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Balancete/medidas: qualquer dia do **mês**; balanço: qualquer dia do **ano**. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o artefato bruto (ZIP ou CSV) da camada *bronze*. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas do período. Só `DT_COMPTC` vira `date`; saldos, contagens e códigos ficam texto
exato. Levanta `OSError`, `ContractError` ou (nos ZIPs, balancete e balanço) `ValueError` se o membro faltar.

```python
from datetime import date
from opendata_cvm.ingestion.fie import BalanceteFieReader

df_ = BalanceteFieReader(date_ref=date(2026, 6, 1)).read()   # o MÊS 2026-06
# df_[["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "CD_CONTA_BALCTE", "VL_SALDO_BALCTE"]]
```
