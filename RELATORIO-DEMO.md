# RELATÓRIO DE RECUPERAÇÃO — CapybaraAdventure (DEMONSTRAÇÃO)

> **Este documento é o exemplar do que o cliente recebe** no serviço de
> recuperação de projetos Unity (pacote Básico). Alvo: jogo open-source
> CapybaraAdventure (MIT) — análise autorizada e publicável.
> Gerado em 2026-12-01 pelo pipeline próprio do serviço.

---

## 1. Sumário executivo

Seu aplicativo é um jogo Unity compilado com **IL2CPP** (metadata versão 29).
Mesmo sem o código-fonte original, a estrutura completa do projeto foi
recuperada e documentada:

| Métrica | Resultado |
|---|---|
| Classes recuperadas (código do jogo) | **138** |
| Total de classes do app (com bibliotecas) | 11.043 |
| Métodos mapeados | **84.848** (64 assemblies) |
| Métodos com endereço de execução (RVA) no código do jogo | **95,1%** (647 de 680) |
| Módulos identificados | 64/64 |

## 2. Como o seu jogo está organizado

O código do jogo se divide em **11 domínios claros** — típico de projeto
bem-estruturado com injeção de dependência (Zenject):

| Domínio | Classes | O que faz |
|---|---|---|
| raiz (43 classes) | .HeroInstaller, .Axis... | instalação/ligação de componentes |
| `CapybaraAdventure.UI` | 20 | telas, HUD, botões, sliders |
| `CapybaraAdventure.Level` | 18 | geração procedural de fases |
| `CapybaraAdventure.Player` | 16 | herói, dados, pontuação, pulo |
| `CapybaraAdventure.Game` | 8 | inicialização e estados de jogo |
| `CapybaraAdventure.Save` | 5 | gravação/carregamento |
| `CapybaraAdventure.Installers` | 7 | fiação da injeção de dependência |
| `CapybaraAdventure.Ad` | 4 | integração de anúncios |
| `UnityTools` (9 classes) | biblioteca utilitária do autor |

## 3. As 10 classes centrais do seu jogo

| Classe | Métodos | Com RVA | Papel inferido |
|---|---|---|---|
| `Player.Hero` | 46 | 45 | o personagem jogável — coração do gameplay |
| `Level.LevelGenerator` | 28 | 27 | gera as fases proceduralmente |
| `Player.PlayerData` | 24 | 24 | dados persistentes do jogador |
| `Player.Score` | 17 | 17 | pontuação |
| `UI.GameUI` | 16 | 16 | HUD durante o jogo |
| `Game.GameStartup` | 15 | 15 | boot do jogo |
| `Player.HeroJump` | 15 | 15 | mecânica de pulo |
| `UI.JumpSlider` | 15 | 15 | controle de força do pulo |
| `UI.Buttons.UIButton` | 15 | 15 | botão customizado |
| `UnityTools.Tools` | 18 | 2 | utilitários |

## 4. Amostra do material completo (classe `Player.Hero`)

Cada classe vem com seus métodos, assinatura de argumentos e endereço:

```
// Assembly-CSharp.dll :: CapybaraAdventure.Player.Hero
  get_Coins(argc=0, slot=2)        // RVA 0x...
  AddCoin(argc=1)                  // RVA 0x...
  Initialize(argc=2)               // RVA 0x...
  ...
```

O arquivo completo (`dump.cs`, ~77 mil linhas) traz as 11.043 classes com a
mesma formatação — e cabeçalho de **proveniência** (hashes de entrada, data,
versão do parser): você sabe exatamente de qual build seu mapa veio.

## 5. Como usar este material para reconstruir o projeto

1. **Mapa primeiro:** os domínios da seção 2 são os "módulos" do novo projeto.
2. **Ordem sugerida:** `GameStartup` → `Installers` (a fiação) → `Player` →
   `Level` → `UI`. Reconstruir classe por classe, usando os métodos como
   checklist de funcionalidade.
3. **Onde há RVA:** a lógica está no binário e pode ser desmontada
   função a função (serviço de pseudocódigo orientativo = pacote Completo).

## 6. Limitações (honestidade de contrato)

- O dump entrega **estrutura e endereços**, não o código C# original —
  a reconstrução é manual/assistida sobre o mapa.
- 4,9% dos métodos do código do jogo sem RVA (métodos genéricos/abstratos —
  comportamento esperado da compilação IL2CPP).
- Bibliotecas de terceiros embutidas (mscorlib, Zenject, DOTween...) têm
  cobertura de endereço menor — irrelevante para reconstruir o SEU jogo.
- Estrutura de campos (offsets de instância) não vem do metadata —
  disponível como serviço adicional com análise de binário.

## 7. Proveniência e reprodutibilidade

```
parser:        il2cpp_dump3.py v3.1.0-demo (v29 + descoberta dinâmica de módulos)
metadata:      sha256 7de17f18...51170 (v29, 9,1 MB)
binário:       sha256 f50a5aa1...c9a85 (arm64, 64 MB)
relmap:        430.827 realocações ELF (100% alinhadas)
gerado:        2026-12-01 UTC
```

Toda execução é reprodutível: mesmos insumos + mesmo parser = mesmo resultado.
