# **Ofertas e crowdfunding (`oferta`, `coord_oferta`, `crowdfunding`)**

Portal roots ligados à distribuição de valores mobiliários. Agrupados por serem pequenos (2 a 3 readers) e do mesmo tema.

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `CoordOfertaReader` · `CoordOfertaRespReader` (2 readers)

`opendata_cvm.ingestion.coord_oferta`

O cadastro dos **coordenadores de oferta** (`COORD_OFERTA/CAD`, `cad_coord_oferta.zip`) —
**snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root* `coord_oferta/` (3ª fatia da
Wave 4 do #41) e é o **primeiro ZIP multi-membro da Wave 4**, no molde do INTERMED. Página completa
em [Cadastro de Coordenadores de Oferta](../ingestion/coord_oferta.md).

- `CoordOfertaReader` — `cad_coord_oferta.csv`, o registro (25 colunas, 4 date cols: `DT_REG`,
  `DT_CANCEL`, `DT_INI_SIT`, `DT_PATRIM_LIQ`).
- `CoordOfertaRespReader` — `cad_coord_oferta_resp.csv`, os responsáveis (6 colunas, 2 date cols).
  ⚠️ **Não é um split `pf`/`pj`**: é chaveado pelo **`CNPJ` do coordenador**; tem dado pessoal
  (`RESP`) mas **sem coluna de CPF**.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_coord_oferta.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por coordenador (ou responsável). As colunas `DT_*` viram `date`; o restante fica texto
exato (`CD_CVM`/`CEP`/`TEL`/`FAX`/`DDD_*`, `numeric`/`char` no META, preservam zeros à esquerda).
Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.coord_oferta import CoordOfertaReader

df_ = CoordOfertaReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF", "VL_PATRIM_LIQ"]]
```

---

#### `CrowdfundingReader` · `CrowdfundingAdmRespReader` · `CrowdfundingSociosReader` (3 readers)

`opendata_cvm.ingestion.crowdfunding`

O cadastro das **plataformas de crowdfunding** (`CROWDFUNDING/CAD`, `cad_crowdfunding.zip`) —
**snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root* `crowdfunding/` (4ª fatia da
Wave 4 do #41). Página completa em
[Cadastro de Plataformas de Crowdfunding](../ingestion/crowdfunding.md).

- `CrowdfundingReader` — `cad_crowdfunding.csv`, o registro (17 colunas, 2 date cols). ⚠️ **Mais
  enxuto que os irmãos**: sem `DT_CANCEL`/`MOTIVO_CANCEL`/`CD_CVM`; usa `WEBSITE` (não `SITE_WEB`)
  e `DDD` (não `DDD_TEL`).
- `CrowdfundingAdmRespReader` / `CrowdfundingSociosReader` — os administradores responsáveis e os
  sócios (2 colunas cada). ⚠️ **Nenhuma coluna de data** (`_DATE_COLS = ()`); carregam dado pessoal
  (`ADM_RESP`, `SOCIO`) mas **sem CPF**, chaveados pelo `CNPJ` da plataforma.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os três
readers baixam o mesmo `cad_crowdfunding.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por plataforma (ou administrador/sócio). As colunas `DT_*` viram `date` (nos satélites
nada é convertido); o restante fica texto exato (`CEP`/`TEL`/`DDD`, `numeric` no META, preservam
zeros à esquerda). Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.crowdfunding import CrowdfundingReader

df_ = CrowdfundingReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "WEBSITE", "MUN", "UF"]]
```

---

#### `OfertaDistribuicaoReader` · `OfertaResolucao160Reader` (2 readers)

`opendata_cvm.ingestion.oferta`

O registro das **ofertas de distribuição de valores mobiliários** (`OFERTA/DISTRIB`,
`oferta_distribuicao.zip`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`oferta/` (5ª fatia da Wave 4 do #41; fecha a issue #14). Página completa em
[Ofertas de Distribuição](../ingestion/oferta_distrib.md).

- `OfertaDistribuicaoReader` — `oferta_distribuicao.csv`, o registro histórico pré-RCVM 160 (76
  colunas, 9 date cols, ~48,9k linhas; 3 colunas de CNPJ).
- `OfertaResolucao160Reader` — `oferta_resolucao_160.csv`, os requerimentos RCVM 160 (71 colunas, 3
  date cols, ~13,9k linhas; 2 colunas de CNPJ). ⚠️ **Não é cópia** do histórico — regimes
  diferentes, colunas disjuntas. ⚠️ `Data_deliberacao_aprovou_oferta` chega em `DD/MM/YYYY` → fica
  `str`.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `oferta_distribuicao.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por oferta (ou requerimento). As colunas `Data_*` **ISO** viram `date`; o restante fica
texto exato — as contagens (`Nr_*`/`Num_*`/`Qtd_*`) e os campos monetários (`Valor_*`/`Preco_*`)
preservam o decimal exato para um cast a `Decimal` a jusante. Levanta `OSError`, `ContractError` ou
`ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.oferta import OfertaDistribuicaoReader

df_ = OfertaDistribuicaoReader().read()
# df_[["Numero_Registro_Oferta", "Tipo_Oferta", "Nome_Emissor", "Valor_Total"]]
```
