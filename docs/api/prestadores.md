# **Prestadores de serviço**

Portal roots `auditor/`, `agente_fiduc/`, `agente_auton/`, `invnr/`, `intermed/`, `adm_cart/`, `consultor_vlmob/` e `adm_fii/` (`*/CAD`). Todos são **snapshots** de URL fixa, sem `date_ref`, e a maioria é um ZIP multi-membro — agrupados porque cada root tem 1 a 5 readers do mesmo molde.

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `AuditorPfReader` · `AuditorPjReader` (2 readers)

`opendata_cvm.ingestion.auditor`

O cadastro dos **auditores independentes** (`AUDITOR/CAD`, `cad_auditor.zip`) — **snapshot** de URL
fixa, sem `date_ref`. Inaugura o *portal root* `auditor/` e a **Wave 3** do #41. Página completa em
[Cadastro de Auditores (AUDITOR)](../ingestion/auditor.md).

- `AuditorPfReader` — `cad_auditor_pf.csv`, auditores pessoa física (4 colunas; **sem CNPJ/CPF**).
- `AuditorPjReader` — `cad_auditor_pj.csv`, firmas de auditoria (12 colunas; `CNPJ` mascarado).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_auditor.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por auditor. `DT_INI_SIT` vira `date`; o restante fica texto exato (`CEP`/`CD_CVM`
preservam zeros à esquerda). Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.auditor import AuditorPjReader

df_ = AuditorPjReader().read()
# df_[["CD_CVM", "CNPJ", "DENOM_SOCIAL", "SIT", "UF"]]
```

---

#### `AgenteFiducPfReader` · `AgenteFiducPjReader` (2 readers)

`opendata_cvm.ingestion.agente_fiduc`

O cadastro dos **agentes fiduciários** (`AGENTE_FIDUC/CAD`, `cad_agente_fiduc.zip`) — **snapshot** de
URL fixa, sem `date_ref`. Inaugura o *portal root* `agente_fiduc/` (2ª fatia da Wave 3 do #41).
Página completa em [Cadastro de Agentes Fiduciários](../ingestion/agente_fiduc.md).

- `AgenteFiducPfReader` — `cad_agente_fiduc_pf.csv`, agentes pessoa física (5 colunas; **sem
  CNPJ/CPF/`CD_CVM`**, identifica só pelo nome).
- `AgenteFiducPjReader` — `cad_agente_fiduc_pj.csv`, firmas (15 colunas; `CNPJ` mascarado + endereço/telefone).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_agente_fiduc.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por agente. `DT_REG`/`DT_CANCEL`/`DT_INI_SIT` viram `date`; o restante fica texto exato
(`CEP`/`DDD_TEL`/`TEL` preservam zeros à esquerda). Levanta `OSError`, `ContractError` ou `ValueError`
(membro ausente).

```python
from opendata_cvm.ingestion.agente_fiduc import AgenteFiducPjReader

df_ = AgenteFiducPjReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF"]]
```

---

#### `AgenteAutonPfReader` · `AgenteAutonPjReader` (2 readers)

`opendata_cvm.ingestion.agente_auton`

O cadastro dos **agentes autônomos de investimento** (`AGENTE_AUTON/CAD`, `cad_agente_auton.zip`) —
**snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root* `agente_auton/` (3ª fatia da Wave
3 do #41). Página completa em [Cadastro de Agentes Autônomos](../ingestion/agente_auton.md).

- `AgenteAutonPfReader` — `cad_agente_auton_pf.csv`, agentes pessoa física (6 colunas; **sem
  CNPJ/CPF**, identifica pelo `NOME`, que pode vir em branco).
- `AgenteAutonPjReader` — `cad_agente_auton_pj.csv`, firmas (19 colunas; `CNPJ` mascarado +
  denom. comercial/endereço/telefone/e-mail/site).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_agente_auton.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por agente. `DT_REG`/`DT_CANCEL`/`DT_INI_SIT` viram `date`; o restante fica texto exato
(`CEP`/`DDD`/`TEL` preservam zeros à esquerda). Levanta `OSError`, `ContractError` ou `ValueError`
(membro ausente).

```python
from opendata_cvm.ingestion.agente_auton import AgenteAutonPjReader

df_ = AgenteAutonPjReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF", "EMAIL"]]
```

---

#### `InvnrRepresPfReader` · `InvnrRepresPjReader` (2 readers)

`opendata_cvm.ingestion.invnr`

O cadastro dos **representantes de investidores não residentes** (`INVNR/CAD`,
`cad_invnr_repres.zip`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`invnr/` (4ª fatia da Wave 3 do #41). Página completa em
[Cadastro de Repres. de Inv. Não Residentes](../ingestion/invnr.md).

- `InvnrRepresPfReader` — `cad_invnr_repres_pf.csv`, representantes pessoa física (6 colunas; **sem
  CNPJ/CPF**, identifica pelo `NOME`).
- `InvnrRepresPjReader` — `cad_invnr_repres_pj.csv`, firmas (23 colunas; `CNPJ` mascarado +
  controle acionário/patrimônio líquido/endereço/telefone/fax/e-mail).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_invnr_repres.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por representante. `DT_REG`/`DT_CANCEL`/`DT_INI_SIT` (e `DT_PATRIM_LIQ` no `pj`) viram
`date`; o restante fica texto exato (`CEP`/`TEL`/`FAX`, `numeric` no META, preservam zeros à
esquerda). Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.invnr import InvnrRepresPjReader

df_ = InvnrRepresPjReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF", "VL_PATRIM_LIQ"]]
```

---

#### `IntermedReader` · `IntermedRespReader` (2 readers)

`opendata_cvm.ingestion.intermed`

O cadastro dos **intermediários de mercado** (`INTERMED/CAD`, `cad_intermed.zip`) — **snapshot** de
URL fixa, sem `date_ref`. Inaugura o *portal root* `intermed/` (5ª fatia da Wave 3 do #41). Página
completa em [Cadastro de Intermediários](../ingestion/intermed.md).

⚠️ **Os dois membros NÃO são um split `pf`/`pj`** — são o registro do intermediário e a tabela de
responsáveis, ambos chaveados pelo `CNPJ` do intermediário:

- `IntermedReader` — `cad_intermed.csv`, registro do intermediário (28 colunas; `CNPJ` mascarado +
  código CVM/setor/patrimônio/endereço/contato).
- `IntermedRespReader` — `cad_intermed_resp.csv`, responsáveis (8 colunas; dado pessoal
  `RESP`/`EMAIL_RESP`, **sem CPF** — o único `CNPJ` é o do intermediário).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os dois
readers baixam o mesmo `cad_intermed.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por intermediário (ou responsável). As colunas `DT_*` viram `date`; o restante fica texto
exato (`CEP`/`TEL`/`FAX`/`CD_CVM`, `numeric` no META, preservam zeros à esquerda). Levanta `OSError`,
`ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.intermed import IntermedReader

df_ = IntermedReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "TP_PARTIC", "SIT", "MUN", "UF"]]
```

---

#### `AdmCartPfReader` · `AdmCartPjReader` · `AdmCartDiretorReader` · `AdmCartRespReader` · `AdmCartSociosReader` (5 readers)

`opendata_cvm.ingestion.adm_cart`

O cadastro dos **administradores de carteira** (`ADM_CART/CAD`, `cad_adm_cart.zip`) — **snapshot** de
URL fixa, sem `date_ref`. Inaugura o *portal root* `adm_cart/` e é o **primeiro root de 5 membros**
(6ª fatia da Wave 3 do #41). Página completa em
[Cadastro de Administradores de Carteira](../ingestion/adm_cart.md).

- `AdmCartPfReader` — `cad_adm_cart_pf.csv`, administradores pessoa física (7 colunas; **sem
  CNPJ/CPF**, identifica pelo `ADMIN`).
- `AdmCartPjReader` — `cad_adm_cart_pj.csv`, firmas (24 colunas; `CNPJ` mascarado + categoria/
  patrimônio/endereço/contato).
- `AdmCartDiretorReader` / `AdmCartRespReader` / `AdmCartSociosReader` — as tabelas de diretores (3
  cols), responsáveis (3) e sócios (2), todas chaveadas pelo `CNPJ` do administrador. ⚠️ **Nenhuma
  tem coluna de data** (`_DATE_COLS = ()`), e carregam dado pessoal (`DIRETOR`/`RESP`/`SOCIOS`) mas
  **sem CPF**.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os cinco
readers baixam o mesmo `cad_adm_cart.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por administrador (ou diretor/responsável/sócio). As colunas `DT_*` viram `date` (nos três
membros sem data, nada é convertido); o restante fica texto exato (`CEP`/`TEL`, `numeric` no META,
preservam zeros à esquerda). Um CNPJ malformado da fonte (`00.010.354/1901-72`) é **devolvido como
publicado**. Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.adm_cart import AdmCartPjReader

df_ = AdmCartPjReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "CATEG_REG", "SIT", "MUN", "UF"]]
```

---

#### `ConsultorVlmobPfReader` · `ConsultorVlmobPjReader` · `ConsultorVlmobDiretorReader` · `ConsultorVlmobRespReader` · `ConsultorVlmobSociosReader` (5 readers)

`opendata_cvm.ingestion.consultor_vlmob`

O cadastro dos **consultores de valores mobiliários** (`CONSULTOR_VLMOB/CAD`,
`cad_consultor_vlmob.zip`) — **snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root*
`consultor_vlmob/` (7ª fatia da Wave 3 do #41), na mesma forma de 5 membros do ADM_CART. Página
completa em [Cadastro de Consultores de Valores Mobiliários](../ingestion/consultor_vlmob.md).

- `ConsultorVlmobPfReader` — `cad_consultor_vlmob_pf.csv`, consultores pessoa física (7 colunas;
  **sem CNPJ/CPF**, identifica pelo `NOME`).
- `ConsultorVlmobPjReader` — `cad_consultor_vlmob_pj.csv`, firmas (20 colunas; `CNPJ` mascarado +
  endereço/contato). ⚠️ **3 date cols** — sem `DT_PATRIM_LIQ`, ao contrário do ADM_CART.
- `ConsultorVlmobDiretorReader` / `ConsultorVlmobRespReader` / `ConsultorVlmobSociosReader` — as
  tabelas de diretores (3 cols), responsáveis (3) e sócios (2), todas chaveadas pelo `CNPJ` do
  consultor. ⚠️ **Nenhuma tem coluna de data** (`_DATE_COLS = ()`), e carregam dado pessoal
  (`DIRETOR`/`RESP`/`SOCIOS`) mas **sem CPF**.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar. Os cinco
readers baixam o mesmo `cad_consultor_vlmob.zip`. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por consultor (ou diretor/responsável/sócio). As colunas `DT_*` viram `date` (nos três
membros sem data, nada é convertido); o restante fica texto exato (`CEP`/`TEL`, `numeric` no META,
preservam zeros à esquerda). Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from opendata_cvm.ingestion.consultor_vlmob import ConsultorVlmobPjReader

df_ = ConsultorVlmobPjReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "SIT", "MUN", "UF", "EMAIL"]]
```

---

#### `CadastroAdmFiiReader` (1 reader)

`opendata_cvm.ingestion.adm_fii`

O cadastro das entidades registradas para **administrar FII** (`ADM_FII/CAD`, `cad_adm_fii.csv`) —
**snapshot** de URL fixa, sem `date_ref`. Inaugura o *portal root* `adm_fii/` e **encerra a Wave 3
do #41** (8ª e última fatia). Único membro da Wave 3 num **CSV solto** (não ZIP), no molde do
`CadastroFiReader` / Emissor CEPAC. Página completa em
[Cadastro de Administradores de FII](../ingestion/adm_fii.md).

- `CadastroAdmFiiReader` — `cad_adm_fii.csv`, uma linha por administrador de FII (18 colunas; `CNPJ`
  mascarado, **sem coluna de CPF**; `MOTIVO_CANCEL` é texto, não data).

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar; um
`path_raw` persistido é o único registro do snapshot.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por administrador. As colunas `DT_REG` / `DT_CANCEL` / `DT_INI_SIT` viram `date`; o
restante fica texto exato (`CEP`/`DDD`/`TEL`, `numeric` no META, preservam zeros à esquerda).
Levanta `OSError` ou `ContractError`.

```python
from opendata_cvm.ingestion.adm_fii import CadastroAdmFiiReader

df_ = CadastroAdmFiiReader().read()
# df_[["CNPJ", "DENOM_SOCIAL", "DENOM_COMERC", "SIT", "MUN", "UF"]]
```
