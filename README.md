# Unity IL2CPP Structure Recovery — Demonstração Pública

![Unity IL2CPP Recovery](banner.svg)

**Recuperação da estrutura completa de um jogo Unity compilado com IL2CPP — classes, métodos, campos e endereços de execução — a partir de um APK, sem o código-fonte original.**

> 🇧🇷 Perdeu o código-fonte do seu projeto Unity? Só tem o APK compilado? Este repositório é uma **demonstração real** do serviço de recuperação: um jogo open-source analisado de ponta a ponta com pipeline próprio.
>
> 🇺🇸 Lost your Unity project's source code? All you have is the compiled APK? This repo is a **real demonstration** of the recovery service: an open-source game analyzed end-to-end with a purpose-built pipeline.

---

## Resultados desta demonstração

| Métrica | Valor |
|---|---|
| Alvo | **CapybaraAdventure** (jogo open-source, licença MIT — análise autorizada) |
| Classes do jogo recuperadas | **138** |
| Total de classes mapeadas (incl. bibliotecas) | 11.043 |
| Métodos mapeados | **84.848** |
| Cobertura de endereços (RVA) no código do jogo | **95,1%** (647/680) |
| Módulos/carregáveis identificados | 64/64 |

## O que há aqui

| Item | Descrição |
|---|---|
| [`RELATORIO-DEMO.md`](RELATORIO-DEMO.md) | **o relatório final que o cliente recebe** — sumário executivo, domínios do jogo, classes centrais, limitações honestas |
| [`outputs/dump.cs`](outputs/dump.cs) | o dump estrutural completo (4,2 MB): 11.043 classes, 84.848 métodos com assinaturas e RVAs |
| [`outputs/stats.json`](outputs/stats.json) | estatísticas + proveniência completa (hashes sha256 de cada insumo) |
| [`pipeline/`](pipeline/) | os scripts do pipeline (Python 3, zero dependências externas) |

## Como o pipeline funciona

```
APK ──extrair──▶ global-metadata.dat + libil2cpp.so
                       │                    │
                       ▼                    ▼
              parser de metadata      gerador de relmap
              (v29/v31, layouts       (relocações ELF
               calibrados por         .rela.dyn/.relr.dyn —
               sonda empírica)        430.827 entradas)
                       │                    │
                       └────────┬───────────┘
                                ▼
                     descoberta dinâmica dos
                     codeGenModules (varre o
                     relmap — sem endereço
                     chumbado de jogo específico)
                                │
                                ▼
                  dump.cs + stats.json COM PROVENIÊNCIA
                  (hashes de todos os insumos + UTC timestamp)
```

**Diferenciais do parser:**
- suporta **metadata v29 e v31** (layout calibrado por teste empírico — sanidade 5000/5000);
- **descobre** o array de módulos sozinho em qualquer binário (nada de endereço fixo de um jogo só);
- corrige a leitura de aridade de métodos (slot × paramCount — campos empacotados de 16 bits);
- resolve **herança** entre classes (parentIndex);
- toda saída carrega **proveniência**: hashes dos insumos, versão do parser, timestamp UTC.

## Como reproduzir

```bash
python pipeline/build_relmap.py        # gera o mapa de realocações do .so
python pipeline/il2cpp_dump3.py        # gera dump.cs + stats.json
```

Requisitos: Python 3.12+, os arquivos `global-metadata.dat` e `libil2cpp.so`
do APK (dentro do APK: `assets/bin/Data/Managed/Metadata/` e `lib/arm64-v8a/`).

## Uso responsável

Ferramenta e serviço destinados à **recuperação de projetos próprios**,
interoperabilidade, análise autorizada e educação. Use apenas em software
que você possui ou está autorizado a analisar.

---

## 🇧🇷 Quer recuperar SEU projeto?

Serviço comercial disponível: escopo fechado antes, entrega documentada com
evidência, confidencialidade total. Pacotes a partir de R$ 350.
**Contato:** [github.com/dannyleras-gif](https://github.com/dannyleras-gif)
