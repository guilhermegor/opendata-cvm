# **Companhias abertas (`cia_aberta`)**

Portal root `cia_aberta/` — o maior do portal: `CAD`, `DOC/{CGVN,DFP,FCA,FRE,IPE,ITR,VLMO}` e `EVENTOS/RECOMPRA_ACOES`.

> **Veja também:** [Referência da API](index.md) · [Importação e extensão](reference.md) · [Uso](../usage.md)

---

#### `CadastroCiaAbertaReader` (1 reader)

`opendata_cvm.ingestion.cia_aberta`

O cadastro das **companhias abertas** registradas na CVM (`CIA_ABERTA/CAD`, `cad_cia_aberta.csv`) —
**snapshot** de URL fixa, sem `date_ref`. **Inaugura o *portal root* `cia_aberta/`** — a última e
maior raiz da Wave 4 do #41. **CSV solto** de 1 reader, no molde do `CadastroCiaEstrangReader`.
Página completa em [Cadastro de Companhias Abertas](../ingestion/cia_aberta_cad.md).

- `CadastroCiaAbertaReader` — `cad_cia_aberta.csv`, uma linha por companhia aberta (47 colunas,
  ~2.677 linhas). ⚠️ **Não é cópia do CIA_ESTRANG/CIA_INCENT** (chave `CNPJ_CIA`, não `CNPJ`;
  acrescenta `TP_MERC`). Duas colunas de CNPJ (`CNPJ_CIA` + `CNPJ_AUDITOR`); `RESP` sem CPF.

> ⚠️ CIA_ABERTA tem **9 datasets** — esta seção cobre só o `CAD`. Os outros 8 (os 7 `DOC/` —
> CGVN, DFP, FCA, FRE, IPE, ITR e VLMO — e o `EVENTOS/RECOMPRA_ACOES`) também estão implementados,
> cada um com sua seção abaixo.

##### `__init__(path_raw=None, retry_policy=None, cls_logger=None)`

**Sem `date_ref`** — retrato do estado atual numa URL fixa que a CVM sobrescreve no lugar; um
`path_raw` persistido é o único registro do snapshot.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por companhia. As **sete** colunas `DT_*` viram `date`; o restante fica texto exato
(`CD_CVM`/`CEP`/`TEL`/`DDD_*`, `numeric`/`char` no META, preservam zeros à esquerda). Levanta
`OSError` ou `ContractError`. O contract é **pinado** ao header verbatim (47 cols).

```python
from opendata_cvm.ingestion.cia_aberta import CadastroCiaAbertaReader

df_ = CadastroCiaAbertaReader().read()
# df_[["CNPJ_CIA", "DENOM_SOCIAL", "TP_MERC", "SIT", "CNPJ_AUDITOR", "AUDITOR"]]
```

---

#### `IpeCiaAbertaReader` (1 reader)

`opendata_cvm.ingestion.cia_aberta`

O **índice das Informações Periódicas e Eventuais** das companhias abertas
(`CIA_ABERTA/DOC/IPE`, `ipe_cia_aberta_AAAA.zip`) — **ZIP de 1 membro, particionado por ano**.
Primeira fatia do sub-root `DOC`, no molde do `DfinFiiReader` (semântica de índice) com a extração
ZIP do `BalanceteFieReader`. Página completa em
[IPE Companhias Abertas](../ingestion/ipe_cia_aberta.md).

- `IpeCiaAbertaReader` — `ipe_cia_aberta_AAAA.csv`, **uma linha por documento entregue** (13
  colunas, ~49,3 mil linhas em 2025). ⚠️ **É um índice, não o documento**: `Link_Download` aponta
  para o RAD da CVM e é **devolvido como texto, não seguido**.

> ⚠️ `CNPJ_Companhia` carrega o placeholder **`00.000.000/0000-00`** para emissores estrangeiros sem
> CNPJ brasileiro (44 de 49.277 linhas em 2025; **zero** malformados). É devolvido **como
> publicado**, nunca consertado.

##### `__init__(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

`date_ref` é qualquer dia do **ano** de referência — só `date_ref.year` seleciona o dump anual.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Uma linha por documento. `Data_Referencia` e `Data_Entrega` viram `date`; o restante fica texto
exato (`Codigo_CVM` é `Numérico` no META e `Versao` é `smallint`, mas ambos são identificadores e
ficam `str`). `Tipo`, `Especie`, `Assunto` e `Protocolo_Entrega` chegam **parcialmente
preenchidos** — são colunas obrigatórias, não valores obrigatórios. Levanta `OSError`,
`ContractError` ou `ValueError` (membro ausente). O contract é **pinado** ao header verbatim (13
cols).

```python
from datetime import date

from opendata_cvm.ingestion.cia_aberta import IpeCiaAbertaReader

df_ = IpeCiaAbertaReader(date_ref=date(2025, 6, 15)).read()
# df_[["CNPJ_Companhia", "Categoria", "Data_Entrega", "Versao", "Link_Download"]]
```

---

#### `VlmoCiaAberta*Reader` (2 readers)

`opendata_cvm.ingestion.cia_aberta`

Os **valores mobiliários negociados e detidos** (`CIA_ABERTA/DOC/VLMO`,
`vlmo_cia_aberta_AAAA.zip`) — **ZIP de 2 membros, particionado por ano**. Página completa em
[VLMO Companhias Abertas](../ingestion/vlmo_cia_aberta.md).

- `VlmoCiaAbertaReader` — **índice** dos informes entregues (12 cols, ~5,8 mil linhas em 2025);
  molde do IPE + `Motivo_Reapresentacao`. `Link_Download` **não é seguido**.
- `VlmoCiaAbertaConReader` — **conteúdo**: movimentações de valores mobiliários (17 cols, ~63 mil
  linhas).

> ⚠️ **Os 2 membros NÃO são registro+satélite** — são índice e conteúdo, com colunas distintas.

> ⚠️ **Primeiras colunas monetárias do root `cia_aberta/`.** `Preco_Unitario` e `Volume` chegam com
> **10 casas decimais** e `Quantidade` é inteiro; **todos ficam texto exato**, nunca float — um
> `float64` transforma `61961072.9999543100` em `61961072.99995431`. Converta para `Decimal` a
> jusante (`bin/check_dtypes.py` barra o atalho).

> ⚠️ **Sem dado pessoal:** `Empresa` é a *companhia* (`Tipo_Empresa` ∈ Companhia/Controlada/
> Controladora) e `Tipo_Cargo` é *categoria de cargo* — o indivíduo nunca é nomeado.

##### `__init__(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

`date_ref` é qualquer dia do **ano**. Os dois readers baixam o **mesmo** arquivo. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Índice: `Data_Referencia` + `Data_Entrega` viram `date`. Conteúdo: `Data_Referencia` +
`Data_Movimentacao` — esta última chega **~58% vazia**, e o branco vira `NaT` (não levanta). Todo o
resto é texto exato. Contracts **pinados** aos headers verbatim (12 e 17 cols).

```python
from datetime import date

from opendata_cvm.ingestion.cia_aberta import VlmoCiaAbertaConReader

df_ = VlmoCiaAbertaConReader(date_ref=date(2025, 6, 15)).read()
# df_[["CNPJ_Companhia", "Tipo_Movimentacao", "Quantidade", "Preco_Unitario", "Volume"]]
```

---

#### `FcaCiaAberta*Reader` (10 readers)

`opendata_cvm.ingestion.cia_aberta`

O **Formulário Cadastral** (`CIA_ABERTA/DOC/FCA`, `fca_cia_aberta_AAAA.zip`) — **ZIP de 10
membros**, particionado por ano: o índice + 9 tabelas de detalhe. Página completa em
[FCA Companhias Abertas](../ingestion/fca_cia_aberta.md).

| reader | membro | cols | linhas (2025) |
|---|---|---|---|
| `FcaCiaAbertaReader` | índice | 9 | 1.301 |
| `FcaCiaAbertaAuditorReader` | auditor | 15 | 1.069 |
| `FcaCiaAbertaCanalDivulgacaoReader` | canal_divulgacao | 7 | 1.350 |
| `FcaCiaAbertaDepartamentoAcionistasReader` | departamento_acionistas | 23 | **0** |
| `FcaCiaAbertaDriReader` | dri | 26 | 1.007 |
| `FcaCiaAbertaEnderecoReader` | endereco | 21 | 1.436 |
| `FcaCiaAbertaEscrituradorReader` | escriturador | 24 | 552 |
| `FcaCiaAbertaGeralReader` | geral | 26 | 715 |
| `FcaCiaAbertaPaisEstrangeiroNegociacaoReader` | pais_estrangeiro_negociacao | 7 | 83 |
| `FcaCiaAbertaValorMobiliarioReader` | valor_mobiliario | 18 | 995 |

> ⚠️ **O índice NÃO segue a convenção de nomes dos 9 satélites** — usa `CNPJ_CIA` / `DT_REFER` /
> `DT_RECEB` / `DENOM_CIA` (estilo `cad_cia_aberta.csv`), enquanto todo satélite usa
> `CNPJ_Companhia` / `Data_Referencia` / `ID_Documento`. Gerar os 10 de um molde só quebra o índice
> **em silêncio** — pinado por teste.

> ⚠️ **`departamento_acionistas` é header-only** (0 linhas em 2025) e **mesmo assim declara
> `CNPJ_Companhia`** (#320): desde o #317 o check de CNPJ aceita uma coluna vazia, e ela é a chave
> da companhia (a única coluna de CNPJ/CPF do membro).

> ⚠️ **DADO PESSOAL (LGPD):** `dri.CPF_Responsavel` (1.003 CPF + 4 CNPJ),
> `auditor.CPF_Responsavel_Tecnico` e o misto `auditor.CPF_CNPJ_Auditor`. Devolvidos como texto
> exato, **nunca** declarados como coluna de CNPJ. Fixtures **header-only**.

##### `__init__(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

`date_ref` é qualquer dia do **ano**. Os 10 readers baixam o **mesmo** arquivo. Cada `read()` baixa o ZIP de novo e o grava por cima em `path_raw`; um reader não reaproveita o arquivo salvo por outro.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Cada reader coage **as suas próprias** colunas de data (de 1 a **9**, em `geral`); branco vira
`NaT`. Todo o resto é texto exato. Contracts **pinados** aos 10 headers verbatim.

```python
from datetime import date

from opendata_cvm.ingestion.cia_aberta import FcaCiaAbertaGeralReader

df_ = FcaCiaAbertaGeralReader(date_ref=date(2025, 6, 15)).read()
# df_[["CNPJ_Companhia", "Setor_Atividade", "Data_Constituicao", "Situacao_Emissor"]]
```

---

#### `CgvnCiaAberta*Reader` (2 readers)

`opendata_cvm.ingestion.cia_aberta`

O **Informe sobre o Código Brasileiro de Governança Corporativa** (`CIA_ABERTA/DOC/CGVN`,
`cgvn_cia_aberta_AAAA.zip`) — **ZIP de 2 membros**, particionado por ano: índice + conteúdo (molde
do VLMO). Página completa em [CGVN Companhias Abertas](../ingestion/cgvn_cia_aberta.md).

- `CgvnCiaAbertaReader` — **índice** dos informes (12 cols, 382 linhas em 2025), **4 colunas de
  data**, `Link_Download` **não seguido**.
- `CgvnCiaAbertaPraticasReader` — **conteúdo**: uma linha por prática recomendada (11 cols,
  **19.980** linhas), com `Pratica_Adotada` (`Sim`/`Não`) e a `Explicacao` em texto livre.

> ⚠️ **O índice do CGVN usa CamelCase** (`CNPJ_Companhia`/`Data_Referencia`), **não** o
> `CNPJ_CIA`/`DT_REFER` do índice do FCA. **O FCA era a exceção do sub-root, não a regra** — pinado
> por teste que compara os dois contracts.

> ⚠️ **`Codigo_CVM` chega com zero à esquerda (`001023`)** — aqui tipar como texto é
> **load-bearing**: provado por mutação, um `int64` devolve `1023`. `ID_Item` é hierárquico
> (`1.1.1`) e também fica texto.

##### `__init__(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

`date_ref` é qualquer dia do **ano**; os 2 readers baixam o **mesmo** arquivo.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Índice: `Data_Referencia`, `Data_Entrega`, `Data_Inicio_Exercicio_Social` e
`Data_Fim_Exercicio_Social` viram `date`. Conteúdo: só `Data_Referencia`. Todo o resto é texto
exato. Contracts **pinados** aos headers verbatim (12 e 11 cols).

```python
from datetime import date

from opendata_cvm.ingestion.cia_aberta import CgvnCiaAbertaPraticasReader

df_ = CgvnCiaAbertaPraticasReader(date_ref=date(2025, 6, 15)).read()
# df_[["CNPJ_Companhia", "ID_Item", "Capitulo", "Pratica_Adotada"]]
```

---

#### `RecompraAcoes*Reader` (3 readers)

`opendata_cvm.ingestion.cia_aberta`

Os **programas de recompra de ações** (`CIA_ABERTA/EVENTOS/RECOMPRA_ACOES`,
`cia_aberta_recompra_acoes.zip`) — o programa, suas corretoras e suas quantidades, todos ligados por
`ID_Programa`. **Com este dataset o root `cia_aberta/` fica completo.** Página completa em
[Recompra de Ações](../ingestion/recompra_acoes.md).

| reader | membro | cols | linhas |
|---|---|---|---|
| `RecompraAcoesReader` | `cia_aberta_recompra_acoes` | 11 | 1.916 |
| `RecompraAcoesIntermediariosReader` | `..._intermediarios` | 3 | 4.269 |
| `RecompraAcoesQuantidadesReader` | `..._quantidades` | 5 | 2.381 |

> ⚠️⚠️ **Não segue os vizinhos do `DOC`, em 4 pontos medidos:** é **snapshot** (⇒ **sem
> `date_ref`**; um arquivo cobre de **1997** até hoje) · o nome é **invertido**
> (`cia_aberta_recompra_acoes.zip`, root primeiro) · as colunas são **CamelCase**
> (`CNPJ_Companhia`/`Data_Deliberacao`), **não** `CNPJ_CIA`/`DT_REFER` · **2 dos 3 membros não têm
> coluna de data**.

> ⚠️⚠️ **`quantidades` não declara coluna de CNPJ — porque não tem nenhuma.** `tuple_cnpj_cols`
> vazio é **decisão medida**, não esquecimento, e o teste afirma os 3 membros juntos (o vazio e os
> 2 que declaram, ambos 100% válidos).

> ⚠️ `Classe_Acao` chega vazia em **97,5%** das linhas (ação ordinária não tem classe); outras 5
> colunas chegam parcialmente vazias. Vazio volta vazio · `ID_Programa` e `Quantidade_*` ficam
> texto exato · META é `meta_cia_aberta_recompra_acoes.zip` (medida 2 formas).

#### `ItrCiaAberta*Reader` (19 readers)

`opendata_cvm.ingestion.cia_aberta`

As **Informações Trimestrais** (`CIA_ABERTA/DOC/ITR`, `itr_cia_aberta_AAAA.zip`) — **19 membros,
3.640.994 linhas**, o maior artefato que esta biblioteca lê (3× o DFP). Mesma forma do DFP: índice,
oito demonstrações em `_con`/`_ind`, composição do capital e parecer. Página completa em
[ITR Companhias Abertas](../ingestion/itr_cia_aberta.md).

| reader | membro | cols | linhas (2025) |
|---|---|---|---|
| `ItrCiaAbertaReader` | índice | 9 | 2.257 |
| `ItrCiaAbertaBpaConReader` · `…BpaIndReader` | `BPA_con` · `BPA_ind` | 14 | 181.678 · 276.195 |
| `ItrCiaAbertaBppConReader` · `…BppIndReader` | `BPP_con` · `BPP_ind` | 14 | 310.302 · 465.952 |
| `ItrCiaAbertaDfcMdConReader` · `…DfcMdIndReader` | `DFC_MD_con` · `DFC_MD_ind` | 15 | 1.538 · 1.795 |
| `ItrCiaAbertaDfcMiConReader` · `…DfcMiIndReader` | `DFC_MI_con` · `DFC_MI_ind` | 15 | 139.342 · 189.402 |
| `ItrCiaAbertaDmplConReader` · `…DmplIndReader` | `DMPL_con` · `DMPL_ind` | 16 | 623.847 · 700.872 |
| `ItrCiaAbertaDraConReader` · `…DraIndReader` | `DRA_con` · `DRA_ind` | 15 | 32.114 · 33.000 |
| `ItrCiaAbertaDreConReader` · `…DreIndReader` | `DRE_con` · `DRE_ind` | 15 | 156.900 · 226.309 |
| `ItrCiaAbertaDvaConReader` · `…DvaIndReader` | `DVA_con` · `DVA_ind` | 15 | 116.854 · 173.507 |
| `ItrCiaAbertaComposicaoCapitalReader` | `composicao_capital` | 10 | 2.079 |
| `ItrCiaAbertaParecerReader` | `parecer` | 8 | 7.051 |

> ⚠️⚠️ **18 dos 19 membros são byte-idênticos ao DFP; exatamente 1 não é.** O `parecer` grafa
> `TP_RELAT_ESP` (revisão especial) onde o DFP grafa `TP_RELAT_AUD` (auditoria) — **mesma largura,
> mesma posição, 7 de 8 nomes**. Copiar o contract do DFP erraria **uma** coluna e passaria em tudo
> menos no header pinado. **18/19 idênticos é o que faz alguém copiar o 19º**; a comparação é
> pinada nas 2 direções.

> ⚠️⚠️ Herdadas do DFP e re-medidas aqui: `VL_CONTA` com 10 casas decimais e **escala em
> `ESCALA_MOEDA`** (somar sem ler erra 1000×; os readers **não** reescalam) · 10 membros de lista
> idêntica ⇒ o swap `con`↔`ind` só é visível pelo **teste de identidade do membro** · `CD_CVM` com
> zero à esquerda · `ORDEM_EXERC` duplica cada conta, **sem chave única** · todos os 19 usam
> `CNPJ_CIA`/`DT_REFER` · META é `meta_itr_cia_aberta_txt.zip` (infixo `_txt`).

#### `DfpCiaAberta*Reader` (19 readers)

`opendata_cvm.ingestion.cia_aberta`

As **Demonstrações Financeiras Padronizadas** (`CIA_ABERTA/DOC/DFP`, `dfp_cia_aberta_AAAA.zip`) —
**19 membros, ~1,17 milhão de linhas**: o índice, oito demonstrações em versão `_con`
(consolidada) e `_ind` (individual) cada, a composição do capital e o parecer. Página completa em
[DFP Companhias Abertas](../ingestion/dfp_cia_aberta.md).

| reader | membro | cols | linhas (2025) |
|---|---|---|---|
| `DfpCiaAbertaReader` | índice | 9 | 750 |
| `DfpCiaAbertaBpaConReader` · `…BpaIndReader` | `BPA_con` · `BPA_ind` | 14 | 59.262 · 88.897 |
| `DfpCiaAbertaBppConReader` · `…BppIndReader` | `BPP_con` · `BPP_ind` | 14 | 101.380 · 150.064 |
| `DfpCiaAbertaDfcMdConReader` · `…DfcMdIndReader` | `DFC_MD_con` · `DFC_MD_ind` | 15 | 504 · 758 |
| `DfpCiaAbertaDfcMiConReader` · `…DfcMiIndReader` | `DFC_MI_con` · `DFC_MI_ind` | 15 | 48.500 · 65.449 |
| `DfpCiaAbertaDmplConReader` · `…DmplIndReader` | `DMPL_con` · `DMPL_ind` | 16 | 225.735 · 246.495 |
| `DfpCiaAbertaDraConReader` · `…DraIndReader` | `DRA_con` · `DRA_ind` | 15 | 6.520 · 6.702 |
| `DfpCiaAbertaDreConReader` · `…DreIndReader` | `DRE_con` · `DRE_ind` | 15 | 30.786 · 43.367 |
| `DfpCiaAbertaDvaConReader` · `…DvaIndReader` | `DVA_con` · `DVA_ind` | 15 | 38.554 · 56.070 |
| `DfpCiaAbertaComposicaoCapitalReader` | `composicao_capital` | 10 | 665 |
| `DfpCiaAbertaParecerReader` | `parecer` | 8 | 3.715 |

> ⚠️⚠️ **INVERTE a armadilha dos anteriores.** Os 16 membros de demonstração colapsam em **3**
> listas de colunas — aqui membros de mesma largura são **genuinamente idênticos** (14 = balanço,
> sem `DT_INI_EXERC`; 15 = fluxo; 16 = DMPL, que soma `COLUNA_DF`). Medido contra as fixtures, não
> presumido.

> ⚠️⚠️ **O buraco que isso abre:** com 10 membros de lista idêntica, um reader apontado ao membro
> errado (swap `con`↔`ind`) devolve frame **válido** e nada fica vermelho. Provado por mutação e
> fechado por um teste de **identidade do membro**.

> ⚠️⚠️ **`VL_CONTA` tem 10 casas decimais e sua ESCALA está em outra coluna** (`ESCALA_MOEDA` =
> `MIL`/`UNIDADE`). Somar sem ler a escala erra por **1000×**. Os readers **não** reescalam.

> ⚠️ `CD_CVM` vem `001023` (zero à esquerda) · `ORDEM_EXERC` duplica cada conta (corrente +
> comparativo), **sem chave única** · todos os 19 usam `CNPJ_CIA`/`DT_REFER`, **diferente** do
> FCA/FRE · META é `meta_dfp_cia_aberta_txt.zip` (infixo `_txt`).

#### `FreCiaAberta*Reader` (36 readers — dataset completo)

`opendata_cvm.ingestion.cia_aberta`

O **Formulário de Referência** (`CIA_ABERTA/DOC/FRE`, `fre_cia_aberta_AAAA.zip`) — **o maior dataset
do portal: 36 membros, ~131 mil linhas**, entregue em **4 fatias temáticas**, todas implementadas:
**1ª: índice + estrutura de capital** (8 membros), **2ª: administração/pessoas** (7 membros, todos
os do dataset que carregam CPF), **3ª: diversidade** (11 membros de contagens agregadas) e
**4ª: remuneração + valores mobiliários + transações** (10 membros). Página completa em
[FRE Companhias Abertas](../ingestion/fre_cia_aberta.md).

| reader | membro | cols | linhas (2025) |
|---|---|---|---|
| `FreCiaAbertaReader` | índice | 9 | 4.931 |
| `FreCiaAbertaCapitalSocialReader` | `capital_social` | 13 | 2.402 |
| `FreCiaAbertaCapitalSocialClasseAcaoReader` | `capital_social_classe_acao` | 8 | 292 |
| `FreCiaAbertaCapitalSocialTituloConversivelReader` | `capital_social_titulo_conversivel` | 8 | 26 |
| `FreCiaAbertaDistribuicaoCapitalReader` | `distribuicao_capital` | 15 | 700 |
| `FreCiaAbertaDistribuicaoCapitalClasseAcaoReader` | `distribuicao_capital_classe_acao` | 9 | 170 |
| `FreCiaAbertaResponsavelReader` | `responsavel` | 7 | 1.413 |
| `FreCiaAbertaMercadoEstrangeiroReader` | `mercado_estrangeiro` | 17 | 11 |
| `FreCiaAbertaAuditorReader` | `auditor` | 18 | 1.097 |
| `FreCiaAbertaAdministradorMembroConselhoFiscalReader` | `administrador_membro_conselho_fiscal` | 21 | 8.988 |
| `FreCiaAbertaMembroComiteReader` | `membro_comite` | 21 | 4.538 |
| `FreCiaAbertaRelacaoFamiliarReader` | `relacao_familiar` | 17 | 1.698 |
| `FreCiaAbertaRelacaoSubordinacaoReader` | `relacao_subordinacao` | 17 | 9.102 |
| `FreCiaAbertaPosicaoAcionariaReader` | `posicao_acionaria` | 29 | 31.508 |
| `FreCiaAbertaPosicaoAcionariaClasseAcaoReader` | `posicao_acionaria_classe_acao` | 9 | 2.092 |
| `FreCiaAbertaAdministradorPcdReader` | `administrador_PCD` | 10 | 3.495 |
| `FreCiaAbertaAdministradorDeclaracaoGeneroReader` | `administrador_declaracao_genero` | 12 | 3.470 |
| `FreCiaAbertaAdministradorDeclaracaoRacaReader` | `administrador_declaracao_raca` | 14 | 3.470 |
| `FreCiaAbertaEmpregadoPcdReader` | `empregado_PCD` | 10 | 1.082 |
| `FreCiaAbertaEmpregadoLocalDeclaracaoGeneroReader` | `empregado_local_declaracao_genero` | 11 | 3.118 |
| `FreCiaAbertaEmpregadoLocalDeclaracaoRacaReader` | `empregado_local_declaracao_raca` | 13 | 3.117 |
| `FreCiaAbertaEmpregadoLocalFaixaEtariaReader` | `empregado_local_faixa_etaria` | 9 | 3.117 |
| `FreCiaAbertaEmpregadoPosicaoDeclaracaoGeneroReader` | `empregado_posicao_declaracao_genero` | 11 | 1.038 |
| `FreCiaAbertaEmpregadoPosicaoDeclaracaoRacaReader` | `empregado_posicao_declaracao_raca` | 13 | 1.038 |
| `FreCiaAbertaEmpregadoPosicaoFaixaEtariaReader` | `empregado_posicao_faixa_etaria` | 9 | 1.040 |
| `FreCiaAbertaEmpregadoPosicaoLocalReader` | `empregado_posicao_local` | 12 | 1.036 |
| `FreCiaAbertaAcaoEntregueReader` | `acao_entregue` | 14 | 1.304 |
| `FreCiaAbertaRemuneracaoAcaoReader` | `remuneracao_acao` | 14 | 1.565 |
| `FreCiaAbertaRemuneracaoMaximaMinimaMediaReader` | `remuneracao_maxima_minima_media` | 14 | 3.307 |
| `FreCiaAbertaRemuneracaoTotalOrgaoReader` | `remuneracao_total_orgao` | 27 | 6.320 |
| `FreCiaAbertaRemuneracaoVariavelReader` | `remuneracao_variavel` | 18 | 3.851 |
| `FreCiaAbertaOutroValorMobiliarioReader` | `outro_valor_mobiliario` | 24 | 2.735 |
| `FreCiaAbertaTitularValorMobiliarioReader` | `titular_valor_mobiliario` | 9 | 163 |
| `FreCiaAbertaTituloExteriorReader` | `titulo_exterior` | 21 | 122 |
| `FreCiaAbertaParticipacaoSociedadeReader` | `participacao_sociedade` | 21 | 6.511 |
| `FreCiaAbertaTransacaoParteRelacionadaReader` | `transacao_parte_relacionada` | 22 | 11.238 |

> ⚠️ **O índice usa `CNPJ_CIA`/`DT_REFER`/`DT_RECEB`** (maiúsculas abreviadas), os satélites usam
> `CNPJ_Companhia`/`Data_Referencia`. **O FCA faz igual, o CGVN NÃO** — não há regra entre datasets,
> só medição. Pinado nas 2 direções, com o CGVN como contra-exemplo.

> ⚠️ **O FRE usa SEIS nomes de coluna de CNPJ** ao longo dos 36 membros — cada contrato declara o
> seu. `auditor` declara **2**, `participacao_sociedade` **2** e `relacao_familiar` **3**.

> ⚠️ **Coluna de CNPJ é a que só guarda CNPJ; o nome não decide.** Nenhuma coluna de CPF entra em
> `tuple_cnpj_cols`, e ficam de fora também as 3 `CPF_CNPJ_*` de `posicao_acionaria`,
> **`relacao_subordinacao.Documento_Pessoa_Relacionada`** — que não diz nem CPF nem CNPJ e guarda os
> dois — e **`transacao_parte_relacionada.Documento_Parte_Relacionada`**, que é CPF-ou-CNPJ por
> definição (`Tipo_Pessoa` é PF/PJ) **mesmo chegando 100% vazia em 2025**.

> ⚠️ **`participacao_sociedade.CNPJ` traz 792 placeholders `00000000000000`** (subsidiária no
> exterior sem CNPJ brasileiro) entre 5.719 válidos. Voltam como publicados; a coluna segue
> declarada porque o contrato exige **ao menos um** válido.

> ⚠️ **Coluna vazia é propriedade do ANO, não do schema.** Doze colunas de `participacao_sociedade`
> chegam 100% vazias em 2025, incluindo `Data_Valor_Mercado`/`Data_Valor_Contabil`, que a META tipa
> `date` e portanto **seguem colunas de data** (tudo `NaT`).

> ⚠️ **A fatia 2 concentra todo o CPF do FRE** (6 dos 7 membros). Volta como publicado; as fixtures
> de teste são **só cabeçalho**.

> ⚠️ **Os 11 membros de diversidade da fatia 3 NÃO são dado pessoal** — são **contagens agregadas**
> (`Quantidade_Preto`, `Quantidade_Feminino`) por companhia e órgão/posição, sem indivíduo algum.
> Cuidado ao estendê-los: **5 pares têm a mesma contagem de colunas e listas diferentes**, então um
> contract copiado do irmão passa em tudo menos no header pinado.

> ⚠️ `Valor_Capital`, `Quantidade_*`, `Numero_*` e `Percentual_*` ficam **texto exato** (regra do
> #157).

##### `__init__(date_ref=None, path_raw=None, retry_policy=None, cls_logger=None)`

`date_ref` é qualquer dia do **ano**; **todos** os readers do FRE baixam o **mesmo** arquivo.

##### `read(int_timeout_s=60) -> pd.DataFrame`

Cada reader coage **as suas próprias** colunas de data (1 a 5 por membro); branco vira `NaT`.
Duas colunas chegam **inteiramente vazias** em 2025 (`auditor.Data_Fim_Contratacao`,
`posicao_acionaria.Data_Composicao_Capital_Social`) e seguem **data por contrato**. Contracts
**pinados** aos 36 headers verbatim.

```python
from datetime import date

from opendata_cvm.ingestion.cia_aberta import FreCiaAbertaCapitalSocialReader, FreCiaAbertaPosicaoAcionariaReader

df_ = FreCiaAbertaCapitalSocialReader(date_ref=date(2025, 6, 15)).read()
# df_[["CNPJ_Companhia", "Tipo_Capital", "Valor_Capital", "Quantidade_Total_Acoes"]]

df_acionistas = FreCiaAbertaPosicaoAcionariaReader(date_ref=date(2025, 6, 15)).read()
# df_acionistas[["CNPJ_Companhia", "Acionista", "Percentual_Total_Acoes_Circulacao"]]
```
