# Consulta Aberta

Transcreve a conversa com o paciente, redige o rascunho dos documentos e, depois da sua revisão, gera o PDF com assinatura digital. Feito para médicos, fisioterapeutas e outros profissionais que atendem.

É gratuito, de código aberto e roda no seu computador. *[English summary below](#english).*

[![testes](https://github.com/cortezsantanna/consulta-aberta/actions/workflows/testes.yml/badge.svg)](https://github.com/cortezsantanna/consulta-aberta/actions/workflows/testes.yml)

> **Versão 0.1, para testes com dados fictícios.** Não use em atendimentos reais. Ainda faltam a validação clínica, gravações de pessoas reais e testes com um provedor real de certificado. O uso da OpenAI foi testado só com um serviço simulado.

![Tela da conversa transcrita](docs/conversa.png)

## Como funciona

1. **Consentimento:** o atendimento só começa depois que o paciente concorda.
2. **Conversa:** você grava, envia um áudio ou digita. A transcrição pode ser corrigida.
3. **Rascunho:** a IA redige o documento só com o que foi dito.
4. **Revisão:** você lê, corrige e aprova. Sem isso, não existe PDF.
5. **Assinatura:** o PDF pode ser assinado com certificado ICP-Brasil em nuvem.

| Profissão | Documentos |
|---|---|
| Medicina | Prontuário, solicitação de exames, atestado |
| Fisioterapia | Evolução e relatório |
| Outras | Registro de atendimento |
| Todas | Orientações ao paciente |

![Rascunho aberto para revisão](docs/documento.png)

## Custo e privacidade

| | Grátis, no seu computador | Pago, pela internet |
|---|---|---|
| **Voz para texto** | Whisper (padrão) | OpenAI |
| **Redação** | [Ollama](https://ollama.com) | OpenAI |
| **Para onde os dados vão** | Não saem do computador | São enviados ao serviço |

A assinatura depende de um certificado e do cadastro da aplicação no provedor, que podem ter custo. O provedor recebe só um código do PDF, não o documento.

O programa guarda tudo em memória. O áudio é apagado depois da transcrição, e o atendimento some quando você o encerra ou fecha o programa. **Ele não é um prontuário eletrônico:** guarde os PDFs no sistema que você já usa, pelo prazo exigido por lei.

## Experimente em modo de demonstração

Você precisa do [Python](https://www.python.org/downloads/) 3.10 ou mais recente.

**Mac e Linux:**

```bash
git clone https://github.com/cortezsantanna/consulta-aberta
cd consulta-aberta
./iniciar.command --demo
```

**Windows (PowerShell):**

```powershell
git clone https://github.com/cortezsantanna/consulta-aberta
cd consulta-aberta
py -m venv .venv
.venv\Scripts\pip install .
.venv\Scripts\consulta-aberta --demo
```

O programa abre no navegador. Na demonstração, a transcrição é real, os documentos são textos prontos e a assinatura é simulada.

## Uso completo e gratuito

1. Instale o [Ollama](https://ollama.com) e baixe um modelo: `ollama pull qwen3:8b`
2. Copie `.env.exemplo` para `.env` e ajuste o que quiser.
3. Rode `./iniciar.command`, sem `--demo`.

Na primeira gravação, o modelo de transcrição é baixado (cerca de 1,6 GB). Os modelos locais ficam mais rápidos em computadores com boa memória e placa de vídeo.

Para usar a OpenAI, preencha `OPENAI_API_KEY` no `.env` e escolha `openai` em `TRANSCRICAO`, em `REDACAO` ou nas duas. Antes, confira as regras de privacidade do serviço e as suas obrigações legais.

## Qualidade: o que já observamos

Fizemos um único teste informal, com uma consulta fictícia de um minuto e vozes sintéticas, em um computador sem placa de vídeo. Ele não mede o desempenho com pessoas reais.

| Transcrição local | Palavras erradas | Tempo para 62 s de áudio |
|---|---|---|
| `base` | 23% | 7 s |
| `small` | 11% | 17 s |
| `large-v3-turbo` (padrão) | 6% | 27 s |

- Todos erraram "dipirona", que virou "de pirona". **Confira sempre remédios, doses, alergias e lado do corpo.**
- Informar termos em `VOCABULARIO` reduziu os erros do modelo `small` para 6%.
- Na redação, um modelo pequeno (Qwen3 de 4 bilhões de parâmetros) acrescentou detalhes que não foram ditos, como "sensação de instabilidade".
- Ele também redigiu um atestado que ninguém mencionou. Por isso, atestado e pedido de exames agora só são criados se a IA citar uma frase que esteja mesmo na conversa.

## Proteções

- O rascunho com um trecho `[confirmar: ...]` não pode ser aprovado.
- Mudar o texto cancela a aprovação. Mudar a conversa descarta os rascunhos.
- A assinatura só vale para o texto aprovado e exige que o CPF do certificado seja o informado.
- O programa só atende o próprio computador e não aceita pedidos de outros sites.

A opção "Pedir segunda leitura" compara o documento com a conversa. Ela ajuda, mas também erra e não substitui a sua revisão.

## Seus próprios modelos de documento

Crie uma pasta, indique-a em `MODELOS_EXTRA` e coloque nela arquivos `.txt` como os de [`src/consulta_aberta/modelos`](src/consulta_aberta/modelos). Um arquivo com o mesmo nome substitui o original. Em `profissoes`, use `medico`, `fisioterapeuta`, `outro` ou `todos`.

## Assinatura digital

O projeto inclui a biblioteca [`icp_nuvem`](src/icp_nuvem), que segue a API padrão dos provedores de certificado em nuvem (DOC-ICP-17.01) e pode ser usada em outros programas. Limites atuais:

- Aceita só certificados RSA e contas com um único certificado.
- Não inclui a política de assinatura da ICP-Brasil (AD-RB).
- Não grava os identificadores de documento de saúde pedidos pelo [guia do ITI](https://validar.iti.gov.br/guia-desenvolvedor.html). Sem eles, o validador não reconhece o arquivo como documento de saúde.
- Não serve para receitas de medicamentos.

## Próximos passos

- Validar a assinatura com um provedor real e no validador do ITI
- Ampliar a avaliação com vozes reais, sotaques e ruído de consultório
- Comparar modelos locais e da OpenAI nas mesmas consultas
- Identificar quem fala na transcrição
- Criar modelos para outras profissões

## Como contribuir

Relatos de erro, modelos de documento e testes em outros computadores ajudam muito, mesmo de quem não programa. Veja o [guia de contribuição](CONTRIBUTING.md) e a [política de segurança](SECURITY.md). **Nunca envie dados, áudios ou documentos de pacientes reais.**

## Autoria e licença

Criado por João Paulo Cortez, médico e desenvolvedor, também fundador do [Adjuva](https://adjuva.tech), um produto comercial separado. O desenvolvimento tem apoio de IA. Este projeto não tem vínculo com a OpenAI, o Ollama, o ITI ou provedores de certificado.

Licença [Apache 2.0](LICENSE). O programa é fornecido sem garantias. A decisão clínica, a revisão e o cumprimento da lei cabem ao profissional.

---

## English

Consulta Aberta ("Open Visit") turns a spoken health visit in Brazilian Portuguese into draft documents that the professional must review before a PDF exists. The PDF can then be signed with a Brazilian ICP-Brasil cloud certificate. It serves physicians, physiotherapists and other health workers.

It runs on the user's own computer. Speech recognition (Whisper) and drafting (Ollama) can both run locally at no cost, or through the OpenAI API. Nothing is stored after the visit is closed.

**Status:** early release (0.1), for testing with fictitious data only. It has not been clinically validated.

**License:** Apache 2.0.
