# **Fundos de Investimento (`fi`)**

Portal root `fi/` — Fundos de Investimento: documentos periódicos (`FI/DOC`) e cadastro (`FI/CAD`).

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `InformeDiarioReader`

`opendata_cvm.ingestion.fi.InformeDiarioReader`

Lê o dump mensal de *open-data* do Informe Diário de fundos (`inf_diario_fi_AAAAMM`) e o devolve
como um `DataFrame` tipado e validado por contrato.

##### `InformeDiarioReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do mês de referência (só ano/mês selecionam o dump). Padrão: hoje. O mês corrente pode ainda não estar publicado — use um mês passado para dados completos. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o artefato bruto (o `.zip` baixado e o CSV extraído), para a camada *bronze* de um *datalake*. Criado junto com os pais. Padrão `None`: usa um diretório temporário e descarta tudo. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável (`log_message(msg, level)`). Padrão: um `LogEmitter` sobre a stdlib. |

##### `read(int_timeout_s=30) -> pd.DataFrame`

Baixa, descompacta e faz o parse do mês de referência. Valida o contrato (colunas obrigatórias +
coluna de CNPJ coercível) antes de aplicar os tipos declarados. Colunas monetárias são mantidas
como **texto exato** (nunca `float`); `DT_COMPTC` vira `date`; `NR_COTST` usa `Int64` (nulável).

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `int_timeout_s` | `int` | Timeout de socket do download, em segundos. Padrão `30`. |

Levanta `OSError` (falha de download), `ContractError` (CSV viola o contrato) ou `ValueError`
(o ZIP não contém CSV).

```python
from datetime import date

from opendata_cvm.ingestion.fi import InformeDiarioReader

df_ = InformeDiarioReader(date_ref=date(2025, 1, 15)).read()
```

#### `CdaReader`

`opendata_cvm.ingestion.fi.CdaReader`

Lê o dump mensal de *open-data* do CDA (`cda_fi_AAAAMM`), consolida os blocos de ativos
`BLC_1`…`BLC_8` numa única granularidade (fundo × data × ativo) e traz o `VL_PATRIM_LIQ` do fundo
junto de cada posição, via *left join* do membro `PL`.

##### `CdaReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do mês de referência. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o artefato bruto (o `.zip` e todos os CSVs extraídos). Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. Recebe o `warning` de cobertura do `PL`. |

##### `read(int_timeout_s=30) -> pd.DataFrame`

Devolve uma linha por posição em carteira, com a coluna sintética `BLOCO` (`BLC_1`…`BLC_8`) e a
coluna `VL_PATRIM_LIQ`. As colunas específicas de um bloco ficam nulas nas linhas dos demais. O
membro `cda_fie` é ignorado — é um *layout* distinto.

Se um fundo da carteira não constar de `PL`, o `VL_PATRIM_LIQ` fica nulo e o leitor **emite um
`warning` nomeando os CNPJs** em vez de falhar — você não perde as demais linhas boas do mês.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `int_timeout_s` | `int` | Timeout de socket do download, em segundos. Padrão `30`. |

Levanta `OSError` (falha de download), `ContractError` (CSV viola o contrato), `ValueError` (o ZIP
não contém bloco `BLC_*` ou membro `PL`) ou `pandas.errors.MergeError` (o `PL` não tem uma linha
por fundo/data).

```python
from datetime import date
from decimal import Decimal

from opendata_cvm.ingestion.fi import CdaReader

df_ = CdaReader(date_ref=date(2025, 4, 15)).read()
df_["PCT_PL"] = df_["VL_MERC_POS_FINAL"].map(Decimal) / df_["VL_PATRIM_LIQ"].map(Decimal)
```

#### `LaminaCarteiraReader`

`opendata_cvm.ingestion.fi.LaminaCarteiraReader`

Lê o membro `lamina_fi_carteira_AAAAMM` do dump mensal da Lâmina (`lamina_fi_AAAAMM.zip`) e devolve
a alocação de cada fundo **por tipo de ativo**. Complementa o `CdaReader`: este traz o percentual
por classe de ativo, aquele a posição título a título.

##### `LaminaCarteiraReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do mês de referência. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o artefato bruto (o `.zip` e todos os CSVs extraídos, não só o membro lido). Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=30) -> pd.DataFrame`

Devolve uma linha por fundo × `TP_ATIVO`, com `PR_PL_ATIVO` — o percentual **sinalizado** do
patrimônio líquido, como texto exato da CVM. Os totais por fundo **não** somam 100: alavancagem e
posições vendidas são comuns (em 2025-04, de -37,08 a 1123,00). Os membros irmãos do ZIP
(`lamina_fi_*`, `lamina_fi_rentab_*`) são ignorados.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `int_timeout_s` | `int` | Timeout de socket do download, em segundos. Padrão `30`. |

Levanta `OSError` (falha de download), `ContractError` (CSV viola o contrato) ou `ValueError` (o ZIP
não contém o membro `lamina_fi_carteira_*`).

```python
from datetime import date
from decimal import Decimal

from opendata_cvm.ingestion.fi import LaminaCarteiraReader

df_ = LaminaCarteiraReader(date_ref=date(2025, 4, 15)).read()
df_["PCT"] = df_["PR_PL_ATIVO"].map(Decimal)
```

#### `LaminaReader`

`opendata_cvm.ingestion.fi.LaminaReader`

Lê o membro `lamina_fi_AAAAMM` do dump mensal da Lâmina (`lamina_fi_AAAAMM.zip`) — a lâmina
propriamente dita — e devolve uma linha por classe de fundo, com as suas **78 colunas**. Lê um
membro **diferente** do mesmo ZIP que o `LaminaCarteiraReader`.

##### `LaminaReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do mês de referência. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o artefato bruto (o `.zip` e todos os CSVs extraídos). Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=30) -> pd.DataFrame`

Devolve uma linha por classe de fundo. As quatro colunas `DT_*` viram `datetime.date` (vazio →
`NaT`); as outras 74 são texto exato da CVM. O arquivo é lido com `QUOTE_NONE`: os campos de texto
livre contêm aspas soltas que, com o *quoting* padrão, fundem dois registros.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `int_timeout_s` | `int` | Timeout de socket do download, em segundos. Padrão `30`. |

Levanta `OSError` (falha de download), `ContractError` (CSV viola o contrato) ou `ValueError` (o ZIP
não contém o membro `lamina_fi_AAAAMM.csv`).

```python
from datetime import date

from opendata_cvm.ingestion.fi import LaminaReader

df_ = LaminaReader(date_ref=date(2025, 4, 15)).read()
print(df_[["DENOM_SOCIAL", "TAXA_ADM", "VL_PATRIM_LIQ"]].head())
```

#### `EntregaFiReader` · `EntregaFiDiarioReader`

`opendata_cvm.ingestion.fi.EntregaFiReader` · `opendata_cvm.ingestion.fi.EntregaFiDiarioReader`

Leem `fi_entrega_documento_AAAAMM.zip` (`FI/DOC/ENTREGA`) — o **índice das entregas** de documentos
dos fundos. **ZIP de 2 membros** (todos os documentos / só `DIÁRIO FUNDOS`), **mensal**, série
`202501`→; 11 colunas idênticas nos dois. `date_ref` fora da série levanta `ValueError`. Datas de
competência viram `date`; o resto é texto exato. Página completa em
[Entrega FI](../ingestion/entrega_fi.md).

#### `EventualFiReader`

`opendata_cvm.ingestion.fi.EventualFiReader`

Lê `eventual_fi_AAAA.csv` (`FI/DOC/EVENTUAL`) — o **índice dos documentos eventuais** entregues por
fundos e classes. **CSV solto** (não ZIP), **particionado por ano**; 11 colunas, 186.453 linhas em
2025. Página completa em [EVENTUAL FI](../ingestion/eventual_fi.md).

> ⚠️ **É um índice, não o documento.** `LINK_ARQ` aponta para o arquivo no portal *fundosweb* da
> CVM e volta **como texto, não seguido**.

> ⚠️ **Não é cópia do `DfinFiiReader`.** Os dois são índices anuais de documentos em CSV solto, e
> **7 colunas significam a mesma coisa com nomes todos diferentes** (`TP_FUNDO_CLASSE` ×
> `Tipo_Fundo_Classe`, `DT_COMPTC` × `Data_Referencia`, `LINK_ARQ` × `Link_Download`, …).
> Paralelismo semântico **não** é regra de nomenclatura; anti-cópia pinada por teste.

> ⚠️ **`ID_DOC` é `int` na META e fica `str`** — identificador não é quantidade, e um tipo numérico
> apaga zero à esquerda em silêncio.

##### `EventualFiReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência (só o ano é lido). Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o `.csv` bruto. Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por documento entregue no ano. `DT_COMPTC` e `DT_RECEB` viram `datetime.date`; todo o
resto é texto exato. Quatro colunas chegam **parcialmente vazias** (`ID_SUBCLASSE`,
`RESULTADO_AUDITORIA`, `ID_DOC`, `NM_ARQ`) porque dependem do tipo de documento — vazio volta
vazio, sem placeholder. **Nenhuma chave única é afirmada.**

Levanta `OSError` (falha de download) ou `ContractError` (CSV viola o contrato).

```python
from datetime import date

from opendata_cvm.ingestion.fi import EventualFiReader

df_ = EventualFiReader(date_ref=date(2025, 6, 15)).read()
print(df_[["CNPJ_FUNDO_CLASSE", "TP_DOC", "DT_COMPTC", "LINK_ARQ"]].head())
```

#### `BalanceteFiReader` · `BalanceteFiPre202311Reader`

`opendata_cvm.ingestion.fi.BalanceteFiReader` · `opendata_cvm.ingestion.fi.BalanceteFiPre202311Reader`

Leem `balancete_fi_AAAAMM.zip` (`FI/DOC/BALANCETE`) — o **balancete mensal** do fundo/classe, uma
linha por conta. **ZIP de 1 membro**, **particionado por mês** (série `201501`→); 6 colunas /
2.191.291 linhas em 2026-09. **Dois schemas, corte medido em `202311`** (5 colunas com
`CNPJ_FUNDO` antes; `TP_FUNDO_CLASSE` + `CNPJ_FUNDO_CLASSE` depois). Pedir o mês do outro regime
levanta `ValueError` nomeando o irmão. `VL_SALDO_BALCTE` fica texto exato. Página completa em
[Balancete FI](../ingestion/balancete_fi.md).

#### `ComplFiReader` · `ComplFiInfReader` · `ComplFiInfCotstReader` · `ComplFiPrestReader`

`opendata_cvm.ingestion.fi.ComplFiReader` · `ComplFiInfReader` · `ComplFiInfCotstReader` · `ComplFiPrestReader`

Leem os 4 membros de `compl_fi_AAAAMM.zip` (`FI/DOC/COMPL`) — informações complementares dos
fundos. **Mensal**, série **fechada** `201801`–`201904`; cabeçalhos idênticos nos 16 meses (20/6/7/5
colunas). Só `DT_COMPTC` é data; o resto é texto exato. `date_ref` fora da janela levanta
`ValueError`. Página completa em [Complemento FI](../ingestion/compl_fi.md).

#### `PerfilMensalReader` · `PerfilMensalPre175Reader`

`opendata_cvm.ingestion.fi.PerfilMensalReader` · `opendata_cvm.ingestion.fi.PerfilMensalPre175Reader`

Leem `perfil_mensal_fi_AAAAMM.csv` (`FI/DOC/PERFIL_MENSAL`) — o **perfil mensal** do fundo/classe:
composição de cotistas por categoria, VaR e estresse, nocionais de derivativos e os blocos de
concentração por comitente e por emissor. **CSV solto** (não ZIP), **particionado por mês**; 107
colunas / 24.832 linhas / 13,19 MB em 2025-06. Página completa em
[Perfil Mensal FI](../ingestion/perfil_mensal_fi.md).

É a leitura do Perfil Mensal — o dump aberto (não o XML de envio, que vive no pacote separado
`layouts-cvm`), então declara o seu próprio `FileContract`.

> ⚠️⚠️ **Um padrão de nome, dois schemas.** A RCVM 175 trocou o bloco-chave no meio da série:
> `CNPJ_FUNDO` (**106** colunas, até **`202311`**) virou `TP_FUNDO_CLASSE` + `CNPJ_FUNDO_CLASSE`
> (**107**, a partir de **`202312`**). **As outras 105 colunas são idênticas** — por isso são dois
> readers com um contract cada, cada um pinado ao seu próprio header publicado. Pedir a um reader um
> mês do outro regime **levanta `ValueError` nomeando o irmão**, antes de baixar 13 MB.

> ⚠️ **Só `CNPJ_FUNDO_CLASSE`/`CNPJ_FUNDO` é coluna de CNPJ.** As 6 colunas `CPF_CNPJ_*`
> (`COMITENTE_1..3`, `EMISSOR_1..3`) guardam **CPF ou CNPJ** — a irmã `PF_PJ_*` é que diz qual, e o
> caso `PF` ocorre na fonte — então ficam fora de `tuple_cnpj_cols`. São dado pessoal: as fixtures
> são header-only.

> ⚠️ **As 5 colunas `CENARIO_FPR_*` parecem numéricas e não são** — trazem `-0,0004` (vírgula
> decimal) misturado a texto livre, e a META as declara `varchar(150)`. E `NR_DIA_CEM_PERC` /
> `NR_DIA_CINQU_PERC` são `numeric(14,4)` apesar do prefixo `NR_`.

##### `PerfilMensalReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **mês** de referência (só ano e mês são lidos). Padrão: hoje no regime aberto, e o **último mês coberto** no regime encerrado (`PerfilMensalPre175Reader` → `202311`). |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o `.csv` bruto. Padrão `None`: diretório temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

`PerfilMensalPre175Reader` tem a mesma assinatura.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por fundo/classe no mês. `DT_COMPTC` e `DT_COTA_TAXA_PERFM` viram `datetime.date`; todo o
resto é **texto exato** — as 53 colunas `numeric` (escalas 1/2/4) e as 17 `int` preservam o decimal
publicado para um `Decimal` a jusante. `DT_COTA_TAXA_PERFM` chega ~84% vazia (vazio volta vazio) e
traz sentinelas `1900-01-01`/`1901-01-01`, devolvidas como publicadas. Seis colunas chegam **100%
vazias** em 2025-06 — vazio é propriedade do mês, não do schema. **Nenhuma chave única é afirmada.**

Levanta `ValueError` (mês fora do regime do reader), `OSError` (falha de download) ou `ContractError`
(CSV viola o contrato).

```python
from datetime import date

from opendata_cvm.ingestion.fi import PerfilMensalPre175Reader, PerfilMensalReader

df_ = PerfilMensalReader(date_ref=date(2025, 6, 15)).read()
print(df_[["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "PR_VAR_CARTEIRA", "NR_COTST_PF_VAREJO"]].head())

df_pre = PerfilMensalPre175Reader(date_ref=date(2023, 6, 15)).read()
print(df_pre[["CNPJ_FUNDO", "DT_COMPTC", "PR_VAR_CARTEIRA"]].head())
```

#### `ExtratoFiReader` · `ExtratoFiPre2020Reader` · `ExtratoFiSnapshotReader`

`opendata_cvm.ingestion.fi.ExtratoFiReader` · `…ExtratoFiPre2020Reader` · `…ExtratoFiSnapshotReader`

Leem o **Extrato das Informações sobre o Fundo** (`FI/DOC/EXTRATO`) — condições cadastrais, taxas,
uso de derivativos e os limites `PR_*_MIN`/`PR_*_MAX` por tipo de ativo. Página completa em
[Extrato FI](../ingestion/extrato_fi.md).

> ⚠️⚠️ **O dataset publica DOIS artefatos.** `extrato_fi_AAAA.csv` (anual) traz **toda** entrega do
> ano; `extrato_fi.csv` (URL fixa, sem ano) é um **snapshot**: **uma linha por fundo/classe**, o
> extrato mais recente de cada um — 38.454 linhas / 38.454 `CNPJ_FUNDO_CLASSE` distintos, medido.
> É o único artefato do acervo em que a chave é única — mas **a biblioteca não a impõe**: é
> propriedade **medida da fonte**, documentada, não validada no `read()`. E **não** vale para o
> anual, cujo grão é a entrega.

> ⚠️⚠️ **A série anual tem dois schemas e o corte NÃO é RCVM 175.** `CNPJ_FUNDO` (**116** cols, até
> **2019**) → `TP_FUNDO_CLASSE` + `CNPJ_FUNDO_CLASSE` (**117**, de **2020**). A RCVM 175 é de
> dez/2022, então a norma não é a causa — daí o nome `Pre2020`, medido, e não `Pre175`. As outras
> **115 colunas são idênticas**; cada contrato é pinado ao seu próprio header. Pedir a um reader um
> ano do outro regime levanta `ValueError` nomeando o irmão.

> ⚠️ **Só `DT_COMPTC` é data** (1 de 117 na META). `PRAZO` é `varchar` com `DD/MM/YYYY` e fica
> **texto** — coagir misparsearia dia/mês. As 82 colunas numéricas ficam texto exato: algumas têm
> **12 casas decimais**.

##### `ExtratoFiReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência (só o ano é lido). Padrão: hoje no regime aberto, **2019** no encerrado (`ExtratoFiPre2020Reader`). |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o `.csv` bruto. Padrão `None`: temporário, descartado. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

`ExtratoFiPre2020Reader` tem a mesma assinatura. **`ExtratoFiSnapshotReader` NÃO aceita `date_ref`**
— a URL é fixa, e um período de referência seria uma mentira na assinatura.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Anual: uma linha por extrato entregue no ano (**nenhuma chave única**). Snapshot: **uma linha por
fundo/classe**. `DT_COMPTC` vira `datetime.date`; todo o resto é texto exato.

Levanta `ValueError` (ano fora do regime), `OSError` (falha de download) ou `ContractError`.

```python
from datetime import date

from opendata_cvm.ingestion.fi import ExtratoFiReader, ExtratoFiSnapshotReader

df_ = ExtratoFiSnapshotReader().read()
print(df_[["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "TAXA_ADM"]].head())

df_2025 = ExtratoFiReader(date_ref=date(2025, 6, 15)).read()
```

#### `CadastroFiReader`

`opendata_cvm.ingestion.fi.CadastroFiReader`

Lê `cad_fi.csv`, o **retrato do estado atual** do cadastro de fundos. Como todo
snapshot, é **sem `date_ref`**: o artefato não é particionado por mês.

##### `CadastroFiReader(path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o retrato. A CVM sobrescreve o arquivo no lugar, então o que não for gravado **não pode ser recuperado**. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve uma linha por entrada do cadastro (46.809 × 41 hoje). **Não é indexado por
`CNPJ_FUNDO`**: um fundo mantém o CNPJ ao migrar de regime e reaparece com novo `TP_FUNDO` e
`CD_CVM`, então um `merge` só por essa coluna multiplica linhas. As nove colunas `DT_*` viram
`datetime.date` (vazio → `NaT`); as demais são texto exato. `SIT` é `CANCELADA` na maioria das
linhas — filtre antes de tratar como fundos vivos.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `int_timeout_s` | `int` | Timeout de socket, em segundos. Padrão `60` (o arquivo tem ~18 MB e não é zipado). |

Levanta `OSError` (falha de download) ou `ContractError` (CSV viola o contrato).

```python
from opendata_cvm.ingestion.fi import CadastroFiReader

df_ = CadastroFiReader().read()
ativos = df_[df_["SIT"] == "EM FUNCIONAMENTO NORMAL"]
```

#### `RegistroFundoReader` · `RegistroClasseReader` · `RegistroSubclasseReader`

`opendata_cvm.ingestion.fi.RegistroFundoReader` · `…RegistroClasseReader` · `…RegistroSubclasseReader`

Lêem os três membros de `registro_fundo_classe.zip` — o cadastro pós-**Resolução CVM 175**, na
hierarquia `fundo → classe → subclasse`. É onde estão os fundos **vivos** (o `registro_fundo` tinha
~34 mil `Em Funcionamento Normal`, contra 22 no `cad_fi.csv`). Página completa:
[Registro RCVM 175](../ingestion/registro.md).

##### `RegistroFundoReader(path_raw=None, retry_policy=None, cls_logger=None)` (idem para Classe e Subclasse)

Como o `CadastroFiReader`, **sem `date_ref`** (retrato do estado atual). Os três baixam o **mesmo**
ZIP. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os três CSVs. A CVM sobrescreve o arquivo no lugar. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

| Leitor | Membro | Colunas | FK |
|--------|--------|---------|-----|
| `RegistroFundoReader` | `registro_fundo.csv` | 21 | — |
| `RegistroClasseReader` | `registro_classe.csv` | 30 | `ID_Registro_Fundo` |
| `RegistroSubclasseReader` | `registro_subclasse.csv` | 14 | `ID_Registro_Classe` |

Os três **não** são unidos num único frame — a hierarquia é um-para-muitos, então um `join`
multiplicaria linhas; junte nas chaves substitutas você mesmo. As colunas `Data_*` viram
`datetime.date`; as demais são texto exato. `ID_Registro_Fundo` **não** é estritamente único
(re-registro entre regimes). Cada `read` levanta `OSError`, `ContractError` ou `ValueError` (membro
ausente).

```python
from opendata_cvm.ingestion.fi import RegistroClasseReader, RegistroFundoReader

fundos = RegistroFundoReader().read()
classes = RegistroClasseReader().read()
# 1.121 chaves de fundo se repetem: escolha uma linha por fundo (aqui, o registro mais recente)
# antes do join, ou o `validate` levanta em vez de duplicar classes em silêncio.
fundos = fundos.sort_values("Data_Registro", na_position="first").drop_duplicates(
    "ID_Registro_Fundo", keep="last"
)
fc = classes.merge(
    fundos, on="ID_Registro_Fundo", suffixes=("_classe", "_fundo"), validate="many_to_one"
)
```

#### `CadastroFiHist*Reader` (19 readers)

`opendata_cvm.ingestion.fi.CadastroFiHist{Admin,Auditor,Classe,Condom,Controlador,Custodiante,DenomComerc,DenomSocial,DiretorResp,Exclusivo,ExercSocial,Fic,Gestor,PublicoAlvo,Rentab,Sit,TaxaAdm,TaxaPerfm,TribLprazo}Reader`

Os 19 membros de `cad_fi_hist.zip` — o **log de alterações** de cada atributo mutável do cadastro
CAD/FI legado (situação, denominação, taxas, gestor, …), um reader por membro. Página completa:
[CAD/FI histórico](../ingestion/cad_fi_hist.md).

Todos têm a mesma assinatura, sem `date_ref` (retrato do estado atual), e baixam o **mesmo** ZIP:

##### `CadastroFiHistSitReader(path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 18)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP e os 19 CSVs. Cada `read()` baixa o ZIP de novo e sobrescreve o salvo por outro reader no mesmo `path_raw`. |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff do download. Se `None`, usa o `_RETRY_POLICY` do próprio reader (padrão paciente: 5 tentativas). **Ajustável por reader.** |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve o log daquele atributo — muitas linhas por fundo (uma por período de vigência), **sem grão
único**. As colunas `DT_*` viram `datetime.date`; as demais são texto exato. Levanta `OSError`,
`ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.fi import CadastroFiHistSitReader

sit = CadastroFiHistSitReader().read()
janelas = sit[sit["SIT"] == "EM FUNCIONAMENTO NORMAL"]   # DT_INI_SIT / DT_FIM_SIT
```
