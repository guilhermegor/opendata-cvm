# **Importação e extensão**

Interface pública da biblioteca. **Cada seção é dona dos seus próprios nomes** — nenhum leitor
é reexportado no topo de `opendata_cvm`:

| o que | importe de |
|---|---|
| um **leitor** (ingestion) | `opendata_cvm.ingestion.<portal_root>` — os **24 roots** do portal |
| `RetryPolicy` | `opendata_cvm` |

```python
from opendata_cvm.ingestion.cia_aberta import FreCiaAbertaAuditorReader
from opendata_cvm import RetryPolicy
```

> ⚠️ **Mudança incompatível na 0.26.0.** Antes, os 216 leitores eram reexportados num namespace
> **plano** em `opendata_cvm` e em `opendata_cvm.ingestion`, e
> `from opendata_cvm import <Leitor>` funcionava. Agora levanta `ImportError`. Troque pelo
> **portal root** que é dono do leitor — o mesmo agrupamento que a
> [CVM usa no portal](https://dados.cvm.gov.br/dados). A [visão geral](index.md) mapeia cada root
> à página que documenta os seus leitores.

> **Veja também:** [Referência da API](index.md) · [Uso](../usage.md) · Leitura: [Informe Diário FIF](../ingestion/informe_diario.md), [CDA FIF](../ingestion/cda.md), [Lâmina carteira FIF](../ingestion/lamina_carteira.md), [Lâmina FIF](../ingestion/lamina.md), [CAD/FI](../ingestion/cadastro_fi.md), [Registro RCVM 175](../ingestion/registro.md), [CAD/FI histórico](../ingestion/cad_fi_hist.md), [Informe Mensal FIDC](../ingestion/inf_mensal_fidc.md), [Informe Mensal FII](../ingestion/inf_mensal_fii.md), [DFIN FII](../ingestion/dfin_fii.md), [Informe Trimestral FII](../ingestion/inf_trimestral_fii.md), [Informe Anual FII](../ingestion/inf_anual_fii.md), [Informes periódicos FIP](../ingestion/inf_fip.md)

---

## Estendendo

Novos conjuntos do portal entram como novos leitores sob `src/opendata_cvm/ingestion/<raiz>/`,
com o `FileContract` ancorado no arquivo real baixado. O catálogo completo (implementados e
pendentes) está no `AGENTS.md` do repositório. A geração de XML de envio vive no pacote separado
`layouts-cvm`.

A entrada de cada novo leitor vai na página do **grupo do seu root** (veja a tabela em
[Referência da API](index.md)); um root novo que não cabe em nenhum grupo ganha página própria,
registrada no `nav:` do `mkdocs.yml` e na tabela do `index.md` no mesmo commit.
