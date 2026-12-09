# **Referência da API**

A interface pública, agrupada pela divisão de topo do próprio código: `opendata_cvm.ingestion`
(leitura ← CVM), com **uma página por portal root** — ou por grupo de roots pequenos, quando uma
página por root seria quase vazia. O envio vive no pacote separado `layouts-cvm`.

> **Veja também:** [Uso](../usage.md) · [Exemplos](../examples.md) ·
> [Importação e extensão](reference.md)

## Páginas

Cada linha é um portal root (agrupados por tema); o root é o que se
importa (`from opendata_cvm.ingestion.<root> import …`).

| Root | Página |
|------|--------|
| `fi` | [Fundos de Investimento](fi.md) |
| `fidc` · `fii` · `fip` · `fiagro` · `fie` | [Fundos estruturados](fundos_estruturados.md) |
| `securit` · `emissor_cepac` | [Securitização e CEPAC](securitizacao.md) |
| `auditor` · `agente_fiduc` · `agente_auton` · `invnr` · `intermed` · `adm_cart` · `consultor_vlmob` · `adm_fii` | [Prestadores de serviço](prestadores.md) |
| `oferta` · `coord_oferta` · `crowdfunding` | [Ofertas e crowdfunding](ofertas.md) |
| `ato_declr` · `cia_estrang` · `cia_incent` · `processo` | [Cadastros avulsos e atos](cadastros_e_atos.md) |
| `cia_aberta` | [Companhias abertas](cia_aberta.md) |
| todos (`Meta*Reader`) | [META](meta.md) |

Os 24 roots acima cobrem todo o `ingestion/`. A [importação, a mudança de namespace da 0.26.0 e
como estender](reference.md) ficam em uma página à parte.

## Crescendo esta seção

Esta seção é um **diretório, e não uma página única**, de propósito: uma `api.md` única vira a
maior página do repositório, e dividi-la depois **apodrece todo link profundo já publicado** —
para sempre, quando a documentação versionada (`mike`) está no ar, pois `/<versão>/api/#âncora`
existe eternamente. As âncoras de símbolo de antes da divisão (`/api/#<Símbolo>`, que o script
desta página redirecionava, e `/api/reference/#<Símbolo>`) não têm redirecionamento: a divisão por
root é a segunda mudança de URL e a última, e um plugin de redirecionamento não valeria a
dependência.

Ao adicionar páginas:

- **Agrupe pela divisão de topo do próprio código** — nunca invente uma taxonomia paralela. Quem
  conhece o pacote adivinha a URL, e a documentação não se afasta da estrutura que espelha. O eixo
  é o portal root (`src/opendata_cvm/ingestion/<root>/`).
- **A profundidade segue a contagem, não o gosto.** Um root grande tem página própria
  (`fi`, `cia_aberta`); roots de 1 a 4 readers se agrupam por tema.
- A prosa compartilhada por um grupo vive uma vez, na página do grupo.
- **Registre toda página nova no `nav:` do `mkdocs.yml` e na tabela acima, no mesmo commit.** O
  MkDocs publica a página mesmo sem registro — ela só some da navegação, e é isso que o gate
  `bin/check_docs_sections.py` existe para pegar.
- A entrada de cada novo leitor entra na página do grupo do seu root — **nunca** em um
  `docs/api.md`, que não existe mais.
