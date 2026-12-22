# agent-postmortem

Seu agente de IA para código repete os mesmos erros. Ler 150 MB de logs na mão é inviável. Pedir um resumo para um LLM gera invenções.

O agent-postmortem pega logs locais de CLIs de programação com IA e transforma em decisões com evidência conferida. Cada achado traz um trecho literal da fonte. Uma segunda passada tenta derrubar esse achado. Você decide no workbench offline. Só as decisões aprovadas voltam para o agente.

[![agent-postmortem: decisões verificadas por evidência a partir de logs de IA. Clique para ver a demo de 20 segundos.](docs/assets/social_preview.png)](https://github.com/pedrofernando0/agent-postmortem/releases/download/v0.1.0/demo_workbench.mp4)

[Ver a demo de 20 segundos (MP4, anexado ao release v0.1.0)](https://github.com/pedrofernando0/agent-postmortem/releases/download/v0.1.0/demo_workbench.mp4) · [Captura do workbench em tamanho real](docs/assets/demo_workbench.png)

O vídeo `demo_workbench.mp4` está anexado ao release `v0.1.0`.

*Workbench de demonstração com logs sintéticos em `examples/demo_sessions/`. Execuções reais ficam locais em `data/` e `runs/`.*

## Por que existe

As CLIs de IA salvam logs longos: prompts, chamadas de ferramenta, tentativas repetidas, becos sem saída, arquivos lidos, erros ignorados. As lições úteis ficam enterradas ali. Resumo de LLM soa convincente e inventa detalhe. Log bruto é grande demais para revisar.

O problema é o resumo solto, sem fonte. O agent-postmortem mantém a ligação entre afirmação e fonte:

1. Copia os logs brutos para um snapshot local, sem alterar o original.
2. Remove segredos e dados pessoais, depois divide em blocos pequenos.
3. Extrai achados com um trecho literal para cada um. Sem trecho conferido, sem achado.
4. Revisa os achados de forma adversarial: rejeita afirmação fraca, baixa a severidade, junta duplicados.
5. Revisa conflitos e dependências em um workbench HTML isolado.
6. Exporta as decisões aprovadas em JSON e entrega de volta ao seu agente.

## Pipeline

```mermaid
flowchart LR
    A["Snapshot"] --> B["Redact and Chunk"]
    B --> C["Verbatim Pass 1"]
    C --> D["Adversarial Pass 2"]
    D --> E["Human Decision Workbench"]
    E --> F["Agent Applies Approved JSON"]
```

Scripts em `pipeline/`:

- `pipeline/01_discover_snapshot.py` (descoberta e snapshot)
- `pipeline/02_normalize_redact_chunk.py` (normaliza, redige, divide em blocos)
- `pipeline/03_snapshot_rules.py` (congela as regras em snapshot)
- `pipeline/04_build_briefs.py` (monta briefs de extração)
- `pipeline/05_validate_verbatim.py` (validação literal)
- `pipeline/06_aggregate_and_adversarial.py` (agrega e roda a Passada 2 adversarial)
- `pipeline/06b_apply_pass2_and_brief_catalog.py` (aplica os veredictos da Passada 2 Angle A `keep|downgrade|reject|duplicate|unreviewed`, produz `pass2_consolidated.json`, gera o brief de autoria do catálogo para o seu agente e valida o esquema JSON do catálogo com `--validate-catalog`)
- `pipeline/07_build_workbench.py` (monta o workbench)

Rode em ordem numérica. Detalhes em [docs/methodology.md](docs/methodology.md).

Notas opcionais de triagem: `pipeline/optional_triage.md`.

## Início rápido

Pré-requisitos: Python 3.10+ (stdlib only). Nenhum pacote extra para instalar.

Rode a demo primeiro. Ela usa logs sintéticos em `examples/demo_sessions/`. Nada sai da sua máquina.

```bash
python3 scripts/setup.py --demo
python3 -m unittest discover -s tests -v
xdg-open examples/demo_workbench.html
```

No macOS, troque `xdg-open` por `open`. O workbench da demo é `examples/demo_workbench.html`. Regras da demo em `examples/demo_rules/AGENTS.md`. Decisões da demo em `examples/demo_decisions_catalog.json`.

Três comandos, risco zero: a demo não toca nos seus logs reais.

## Setup interativo

Duas formas de configurar uma execução:

- Assistente no terminal: `python3 scripts/setup.py` guia você por nome do projeto, idioma de saída, nível de privacidade, formato de data, CLIs em uso, pontos de dor, backend de auditoria, opções de redação e arquivos de regras. Ele não pede o tamanho de bloco; o `audit.config.json` gerado traz o ajuste padrão de blocos (`max_chars`: 45000), que você pode editar na mão. Ele grava `audit.config.json`. Use `--demo` para a config sintética: `python3 scripts/setup.py --demo`.
- Assistente web: abra `templates/setup_wizard.html` no navegador. Funciona offline, em inglês / pt-BR, e gera o mesmo JSON de config. Copie o resultado para `audit.config.json`.

Se preferir editar na mão, parta de `audit.config.example.json`. Nunca faça commit de `audit.config.json`. O arquivo está no `.gitignore` e pode conter caminhos locais.

Antes de rodar, confira config e entradas:

```bash
python3 scripts/privacy_audit.py
python3 scripts/privacy_audit.py --help
```

`scripts/privacy_audit.py` procura padrões de segredos e dados pessoais. Rode antes de publicar qualquer coisa, enviar um fork ou compartilhar um workbench.

## CLIs aceitas

Verificado em logs reais:

- Claude Code (JSONL)
- Antigravity / AGY (JSONL)

Adaptadores genéricos ou extensíveis pela comunidade:

- Codex CLI
- OpenCode
- Cursor
- Gemini CLI
- Aider
- JSONL / Markdown genérico

Status honesto aqui importa. Adaptadores além dos dois verificados são parsers para estender, não pipelines provados. Veja [docs/cli-adapters.md](docs/cli-adapters.md) para notas de formato, status por CLI e como criar um adaptador.

## Benchmark real de uso

Execução anonimizada de 21/12/2026 em máquina pessoal. Sem nome de projeto, empregador ou usuário. Os números abaixo vêm dessa execução.

| Métrica | Resultado |
| --- | --- |
| Sessões principais + subagentes | 20 + 130 = 150 transcripts |
| CLIs envolvidas | 2 |
| Logs brutos | 147.7 MB |
| Normalizado e redigido | 2.76 MB em 79 blocos (`<= 45 KB` cada) |
| Propostos na Passada 1 | 994 (993 conferidos literalmente, 1 em quarentena) |
| Verificação literal da Passada 1 | 99.9% conferido literal, 1 em quarentena |
| Lotes da Passada 2 Angle A | 46 |
| Rejeitados na Passada 2 Angle A | 344 achados |
| Severidade baixada na Passada 2 Angle A | 412 achados |
| Duplicados na Passada 2 Angle A | 48 achados |
| Mantidos sem alteração na Passada 2 Angle A | 186 achados |
| Sem revisão na Passada 2 Angle A (mantidos por padrão) | 3 achados |
| Sobreviventes no total após reponderação de severidade | 601 (186 + 412 + 3; severidade efetiva: 65 alta, 116 média, 420 baixa) |
| Falsos positivos extras pegos na revisão independente | 20 |
| Problemas perdidos ou subestimados achados na revisão independente | 12 |

Os veredictos da Passada 2 Angle A somam: 344 + 412 + 48 + 186 + 3 = 993 achados conferidos da Passada 1. Sobreviventes no total: 186 + 412 + 3 = 601.

O benchmark anonimizado de uso de 21/12/2026 é anterior aos scripts publicados e generalizados em `pipeline/` (incluindo `pipeline/06b_apply_pass2_and_brief_catalog.py`). Trate os números como registro daquela execução, não como saída literal dos scripts atuais.

Uma revisão independente sobre a Passada 2 pegou 20 falsos positivos extras e 12 problemas perdidos ou subestimados.

Saída: workbench HTML de decisão em arquivo único, offline (`file://`, zero rede), com avisos de conflito e dependência, atalhos de teclado, comparação antes/depois e exportação JSON de volta para o agente de IA.

A lição da Passada 2 é direta: boa parte dos achados iniciais não devia passar. Rejeitar e baixar severidade são parte do método, não sinal de falha.

## Como roda uma execução

1. Descobre e copia os arquivos de sessão para `data/` ou `runs/` (ambos no `.gitignore`).
2. Normaliza para texto, remove segredos e dados pessoais, divide em blocos de `<= 45 KB`.
3. A Passada 1 extrai candidatos com trecho literal. A conferência aceita correspondência exata ou correspondência com espaços normalizados contra o bloco de origem; trecho que não bate em nenhuma das duas formas vai para quarentena. O script `pipeline/04_build_briefs.py` grava `runs/queue_pass1.tsv`, com cada job, caminho do brief, caminho do bloco, caminho de saída e um `validator_cmd` pronto para `pipeline/05_validate_verbatim.py`; rode esse comando em vez de digitar caminhos temporários.
4. A Passada 2 relê os candidatos em lotes, com postura adversarial. Ela rejeita, baixa severidade ou marca duplicado.
5. O script `pipeline/06b_apply_pass2_and_brief_catalog.py` aplica os veredictos da Passada 2 Angle A (`keep|downgrade|reject|duplicate|unreviewed`) para produzir `pass2_consolidated.json`, gera o brief de autoria do catálogo para o seu agente e valida o esquema JSON do catálogo com `--validate-catalog`. Monte o catálogo de decisões a partir desse brief (`examples/demo_decisions_catalog.json` mostra o formato).
6. Renderiza `templates/workbench.html` com o seu catálogo para `runs/workbench.html` (não para um arquivo de workbench na raiz do repo): aprove, rejeite ou edite cada decisão. Exporte o JSON aprovado. Exemplo: `python3 pipeline/07_build_workbench.py --catalog runs/catalog.json --template templates/workbench.html --output runs/workbench.html`.
7. Entregue esse JSON ao agente com instrução direta para aplicar só o que foi aprovado.

Detalhe completo: [docs/methodology.md](docs/methodology.md).

## Privacidade

Local first. Zero telemetria. Redação ajuda, não substitui seu julgamento.

- Pipeline e workbench sem chamadas de rede. O workbench abre via `file://`.
- Logs brutos, snapshots, execuções e configs reais ficam fora do git (veja `.gitignore`).
- A redação remove padrões comuns de segredo e dado pessoal antes da Passada 1. Ela não pega tudo. Leia os blocos antes de compartilhar.
- Rode `scripts/privacy_audit.py` antes de publicar. Na dúvida, não publique a execução.
- Dados sintéticos em `examples/` podem ser compartilhados. Seus `data/` e `runs/` reais, não.

## Layout do repositório

- `README.md`, `README.pt-BR.md`
- `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `.gitignore`
- `.github/ISSUE_TEMPLATE/bug_report.md`, `.github/ISSUE_TEMPLATE/cli_adapter.md`
- `audit.config.example.json`
- `scripts/setup.py`, `scripts/privacy_audit.py`
- `templates/setup_wizard.html`, `templates/workbench.html`
- `pipeline/01_discover_snapshot.py` até `pipeline/07_build_workbench.py`, incluindo `pipeline/06b_apply_pass2_and_brief_catalog.py` entre `06_aggregate_and_adversarial.py` e `07_build_workbench.py`
- `pipeline/optional_triage.md`
- `examples/demo_sessions/`, `examples/demo_rules/AGENTS.md`, `examples/demo_decisions_catalog.json`, `examples/demo_workbench.html`
- `tests/test_pipeline.py`
- `docs/methodology.md`, `docs/cli-adapters.md`

## Roteiro

- [ ] Endurecer adaptadores genéricos (Codex, OpenCode, Cursor, Gemini CLI, Aider) com amostras da comunidade e testes
- [ ] Criar fixtures de conformância por adaptador: uma sessão sintética pequena por CLI
- [ ] Melhorar padrões de redação e adicionar checagem de privacidade antes do push
- [ ] Polir o workbench: filtros, visões salvas, vista de grafo de conflitos
- [ ] Presets de config por CLI em `audit.config.example.json`

## Contribuição

Contribuições são bem-vindas, em especial adaptadores de CLI da comunidade.

Leia [CONTRIBUTING.md](CONTRIBUTING.md) primeiro. Abra um bug com `.github/ISSUE_TEMPLATE/bug_report.md`. Proponha um adaptador com `.github/ISSUE_TEMPLATE/cli_adapter.md`.

PRs de adaptador ajudam mais quando trazem:

- Uma sessão pequena sintética ou totalmente redigida (sem logs reais, sem segredos, sem caminhos privados)
- Notas de formato: locais dos arquivos, formato JSONL/Markdown, campos de papel, campos de chamada de ferramenta
- Um teste no estilo de `tests/test_pipeline.py` que prova que o parse funciona
- Texto honesto de status: verificado, parcial ou stub

Siga [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Reporte segurança em privado, conforme [SECURITY.md](SECURITY.md). Nunca abra issue pública com segredos ou logs reais de sessão.

## Licença

MIT. Veja [LICENSE](LICENSE). Copyright (c) 2026 agent-postmortem contributors.

## Documentação

- [Metodologia](docs/methodology.md): passadas, verificação, quarentena, catálogo de decisões
- [Adaptadores de CLI](docs/cli-adapters.md): formatos aceitos e como criar um adaptador
