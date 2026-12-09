# **Securitização e CEPAC (`securit`, `emissor_cepac`)**

Portal roots `securit/` e `emissor_cepac/`. Agrupados porque o `emissor_cepac/` tem um único reader e nasceu junto com os DFIN do `securit/` (uma seção só os cobre).

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `DfinCraReader` · `DfinCriReader` · `CadastroEmissorCepacReader` (3 readers)

`opendata_cvm.ingestion.securit.DfinCraReader` · `opendata_cvm.ingestion.securit.DfinCriReader` ·
`opendata_cvm.ingestion.emissor_cepac.CadastroEmissorCepacReader`

Os três datasets de **CSV solto** da Securitização + emissores de CEPAC, que **inauguram** os portal
roots `securit/` e `emissor_cepac/`. Página completa:
[DFIN Securit + Emissor CEPAC](../ingestion/securit_cepac_flat.md).

- `DfinCraReader` / `DfinCriReader` — `dfin_{cra,cri}_AAAA.csv`, índices anuais das demonstrações
  financeiras dos CRA/CRI. `date_ref` seleciona o **ano**; `Link_Download` devolvido como texto,
  **não seguido**.
- `CadastroEmissorCepacReader` — `cad_emissor_cepac.csv`, **snapshot** de URL fixa dos emissores de
  CEPAC (municípios). **Sem `date_ref`** (a CVM sobrescreve no lugar).

##### `DfinCraReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` · `CadastroEmissorCepacReader(path_raw=None, retry_policy=None, cls_logger=None)`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | DFIN: qualquer dia do **ano**. **Ausente** no CEPAC (snapshot). |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o CSV bruto (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff. Se `None`, usa o `_RETRY_POLICY` do reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Só as colunas de data viram `date`; o restante fica texto exato. Levanta `OSError` ou `ContractError`.

```python
from datetime import date
from opendata_cvm.ingestion.emissor_cepac import CadastroEmissorCepacReader
from opendata_cvm.ingestion.securit import DfinCraReader

df_ = DfinCraReader(date_ref=date(2025, 6, 1)).read()   # índice de DF dos CRA de 2025
cad = CadastroEmissorCepacReader().read()               # snapshot dos emissores de CEPAC
```

#### `InfMensalOts*Reader` (8 readers)

`opendata_cvm.ingestion.securit.InfMensalOts{Geral,AtivoPassivo,Classe,DireitosCreditorios,Desembolso,FluxoCaixa,Derivativos,CedenteDevedor}Reader`

As 8 seções do Informe Mensal das operações de securitização não-CRA/CRI
(`inf_mensal_ots_AAAA.zip`). Página completa:
[Informe Mensal OTS](../ingestion/inf_mensal_ots.md). Todos partilham a base privada
`_base_inf_mensal_ots_reader` e o prefixo-chave `CNPJ_Securitizadora`,
`Codigo_Identificacao_Certificado`, `Data_Referencia`, `Versao`. ⚠️ Particionado por **ano** apesar
de mensal (o `date_ref` seleciona o ano). `cedente_devedor.CNPJ` guarda CPF (não validado como
CNPJ); `Indice_Subordinacao_Data_Base` não é data.

##### `InfMensalOtsGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 7)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP bruto e os 8 CSVs (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff. Se `None`, usa o `_RETRY_POLICY` do reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas do ano para a seção. Datas viram `date` (por membro); o restante fica texto exato.
Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from datetime import date
from opendata_cvm.ingestion.securit import InfMensalOtsClasseReader

df_ = InfMensalOtsClasseReader(date_ref=date(2025, 6, 1)).read()   # o ANO de 2025
# muitas linhas por certificado — uma por classe/série.
```

#### `InfMensalCra*Reader` (8 readers)

`opendata_cvm.ingestion.securit.InfMensalCra{Geral,AtivoPassivo,Classe,DireitosCreditorios,Desembolso,FluxoCaixa,Derivativos,CedenteDevedor}Reader`

As 8 seções do Informe Mensal das operações de **CRA** (*Certificado de Recebíveis do Agronegócio*,
`inf_mensal_cra_AAAA.zip`). Página completa:
[Informe Mensal CRA](../ingestion/inf_mensal_cra.md). Todos partilham a base privada
`_base_inf_mensal_cra_reader` e o prefixo-chave `CNPJ_Emissora`,
`Codigo_Identificacao_Certificado`, `Data_Referencia`, `Versao`. ⚠️ Particionado por **ano** apesar
de mensal (o `date_ref` seleciona o ano).

⚠️ **Mesmas 8 seções do OTS, nenhuma lista de colunas igual** (o CRA é agro): `CNPJ_Emissora` no
lugar de `CNPJ_Securitizadora` nos 8, `direitos_creditorios` com **56** colunas contra 43,
`*_Commodities_Agricolas` em `derivativos`. `cedente_devedor.CNPJ` guarda CPF e texto sujo (não
validado como CNPJ); `Indice_Subordinacao_Data_Base` não é data.

##### `InfMensalCraGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 7)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP bruto e os 8 CSVs (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff. Se `None`, usa o `_RETRY_POLICY` do reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas do ano para a seção. Datas viram `date` (por membro); o restante fica texto exato.
Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from datetime import date
from opendata_cvm.ingestion.securit import InfMensalCraDireitosCreditoriosReader

df_ = InfMensalCraDireitosCreditoriosReader(date_ref=date(2025, 6, 1)).read()   # o ANO de 2025
# 56 colunas — inclui os baldes agro (produção, comercialização, beneficiamento, industrialização).
```

---

#### `InfMensalCri*Reader` (11 readers)

`opendata_cvm.ingestion.securit.InfMensalCri{Geral,AtivoPassivo,Classe,Creditos,Carteira,CarteiraModificacao,Desembolso,FluxoCaixa,Derivativos,CedenteDevedor,Responsavel}Reader`

As 11 seções do Informe Mensal das operações de **CRI** (*Certificado de Recebíveis Imobiliários*,
`inf_mensal_cri_AAAA.zip`). Página completa:
[Informe Mensal CRI](../ingestion/inf_mensal_cri.md). Todos partilham a base privada
`_base_inf_mensal_cri_reader` e o prefixo-chave `CNPJ_Emissora`,
`Codigo_Identificacao_Certificado`, `Data_Referencia`, `Versao`. ⚠️ Particionado por **ano** apesar
de mensal (o `date_ref` seleciona o ano). **Fecha o portal root `securit/` (4/4).**

⚠️ **Compartilha 7 nomes de seção com CRA/OTS mas o CRI é imobiliário**: não tem
`direitos_creditorios` (a seção de recebíveis é `creditos`, 51 colunas) e acrescenta `carteira`,
`carteira_modificacao`, `creditos` e `responsavel`. Cada contract é **gerado do header** e **pinado**
a um fixture verbatim. `cedente_devedor.CNPJ` pode guardar CPF (não validado como CNPJ);
`Indice_Subordinacao_Data_Base` e `Data_LTV` (varchar no META) não são datas;
`carteira_modificacao`/`responsavel` são header-only em 2025 e mesmo assim validam `CNPJ_Emissora` (#320).

##### `InfMensalCriGeralReader(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)` (idem para os outros 10)

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `date_ref` | `datetime.date \| None` | Qualquer dia do **ano** de referência — só o ano é lido. Padrão: hoje. |
| `path_raw` | `pathlib.Path \| None` | Diretório onde **persistir** o ZIP bruto e os 11 CSVs (camada *bronze*). |
| `retry_policy` | `RetryPolicy \| None` | Agenda de retry/backoff. Se `None`, usa o `_RETRY_POLICY` do reader. |
| `cls_logger` | `LogEmitter \| None` | Emissor de log injetável. |

##### `read(int_timeout_s=60) -> pd.DataFrame`

Devolve as linhas do ano para a seção. Datas viram `date` (por membro); o restante fica texto exato.
Levanta `OSError`, `ContractError` ou `ValueError` (membro ausente).

```python
from datetime import date
from opendata_cvm.ingestion.securit import InfMensalCriCreditosReader

df_ = InfMensalCriCreditosReader(date_ref=date(2025, 6, 1)).read()   # o ANO de 2025
# 51 colunas — a carteira de recebíveis imobiliários (incorporação, aluguéis, aquisição, …).
```
