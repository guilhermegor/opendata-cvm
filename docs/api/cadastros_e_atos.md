# **Cadastros avulsos e atos (`ato_declr`, `cia_estrang`, `cia_incent`, `processo`)**

Portal roots de um único dataset cada, sem tema comum maior que "cadastro ou ato regulatório" — agrupados para não gerar uma página de 30 linhas por root.

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `AtoDeclrReader` (1 reader)

`opendata_cvm.ingestion.ato_declr`

A lista dos **atos declaratórios** que suspendem a intermediação irregular (`ATO_DECLR/INTERMED`,
`ato_declr.csv`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root* `ato_declr/`.
`CNPJ_CPF` mistura CNPJ, CPF e vazio (fora de `tuple_cnpj_cols`). Duas colunas de data viram `date`;
o resto é texto exato. Página completa em [Atos Declaratórios](../ingestion/ato_declr.md).

```python
from opendata_cvm.ingestion.ato_declr import AtoDeclrReader

df_ = AtoDeclrReader().read()
```

---

#### `CadastroCiaEstrangReader` (1 reader)

`opendata_cvm.ingestion.cia_estrang`

O cadastro das **companhias estrangeiras** registradas na CVM (`CIA_ESTRANG/CAD`,
`cad_cia_estrang.csv`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`cia_estrang/` e **abre a Wave 4 do #41**. **CSV solto** de 1 reader, no molde do
`CadastroAdmFiiReader`. Página completa em
[Cadastro de Companhias Estrangeiras](../ingestion/cia_estrang.md).

- `CadastroCiaEstrangReader` — `cad_cia_estrang.csv`, uma linha por companhia estrangeira (49
  colunas; **duas colunas de CNPJ**: `CNPJ` da companhia + `CNPJ_AUDITOR`; `RESP` tem nome de
  pessoa mas **sem CPF**; `MOTIVO_CANCEL` é texto, não data).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar; um
`path_raw` persistido é o único registro do snapshot.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por companhia. As **sete** colunas `DT_*` viram `date`; o restante fica texto exato
(`CD_CVM`/`CEP`/`TEL`/`DDD_*`, `numeric`/`char` no META, preservam zeros à esquerda). Levanta
`OSError` ou `ContractError`. O contract é **pinado** ao header verbatim (49 cols).

```python
from opendata_cvm.ingestion.cia_estrang import CadastroCiaEstrangReader

df_ = CadastroCiaEstrangReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "PAIS_ORIGEM", "SIT", "CNPJ_AUDITOR", "AUDITOR"]]
```

---

#### `CadastroCiaIncentReader` (1 reader)

`opendata_cvm.ingestion.cia_incent`

O cadastro das **companhias incentivadas** registradas na CVM (`CIA_INCENT/CAD`,
`cad_cia_incent.csv`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`cia_incent/` (2ª fatia da Wave 4 do #41). **CSV solto** de 1 reader, no molde do
`CadastroCiaEstrangReader`. Página completa em
[Cadastro de Companhias Incentivadas](../ingestion/cia_incent.md).

- `CadastroCiaIncentReader` — `cad_cia_incent.csv`, uma linha por companhia incentivada (47 colunas,
  ~3.570 linhas). ⚠️ **Não é cópia do CIA_ESTRANG** (tem `ST_CIA_INCENT_REG`, usa `MUN`/`UF`). Duas
  colunas de CNPJ (`CNPJ` + `CNPJ_AUDITOR`); `RESP` sem CPF; `MOTIVO_CANCEL` é texto.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar; um
`path_raw` persistido é o único registro do snapshot.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por companhia. As **sete** colunas `DT_*` viram `date` (`DT_INI_CATEG` chega vazia →
`NaT`); o restante fica texto exato. Levanta `OSError` ou `ContractError`. O contract é **pinado**
ao header verbatim (47 cols).

```python
from opendata_cvm.ingestion.cia_incent import CadastroCiaIncentReader

df_ = CadastroCiaIncentReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF", "CNPJ_AUDITOR", "AUDITOR"]]
```

#### `ProcessoSancionadorReader` · `ProcessoSancionadorAcusadoReader` (2 readers)

`opendata_cvm.ingestion.processo`

Os **processos administrativos sancionadores** da CVM e seus acusados (`PROCESSO/SANCIONADOR`,
`processo_sancionador.zip`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`processo/`. Página completa em [Processo Sancionador](../ingestion/processo_sancionador.md).

- `ProcessoSancionadorReader` — `processo_sancionador.csv`, um processo por `NUP` (9 colunas, 2 date
  cols: `Data_Abertura`, `Data_Ultima_Movimentacao`; 581 linhas).
- `ProcessoSancionadorAcusadoReader` — `processo_sancionador_acusado.csv`, um acusado por processo
  (4 colunas, 1 date col: `Data_Situacao`; 2.070 linhas). Dado pessoal (`Nome_Acusado`), sem
  CPF/CNPJ.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `processo_sancionador.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

As colunas `Data_*` viram `date`; o restante fica texto exato (o `NUP` de 17 dígitos é identificador,
nunca número). Nenhuma coluna de CNPJ é validada — o dataset não publica documentos. Levanta
`OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.processo import ProcessoSancionadorReader

df_ = ProcessoSancionadorReader().read()
# df_[["NUP", "Data_Abertura", "Fase_Atual", "Local_Atual"]]
```
