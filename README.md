# Consulta Aberta

Transcreve a conversa com o paciente, redige o rascunho dos documentos e, depois da sua revisão, gera o PDF com assinatura digital. Feito para médicos, fisioterapeutas e outros profissionais que atendem.

É gratuito, de código aberto e roda no seu computador. *[English summary below](#english).*

[![testes](https://github.com/cortezsantanna/consulta-aberta/actions/workflows/testes.yml/badge.svg)](https://github.com/cortezsantanna/consulta-aberta/actions/workflows/testes.yml)

> **Versão 0.1, para testes com dados fictícios.** Não use em atendimentos reais. Ainda faltam a validação clínica, gravações de pessoas reais e testes com um provedor real de certificado. O uso da OpenAI foi testado só com um serviço simulado.

Os testes automáticos rodam em Windows e Linux a cada mudança. No Mac, passaram na primeira versão publicada, com Python 3.10. As execuções seguintes foram canceladas por falta de máquinas no GitHub e serão repetidas toda semana.

![Tela da conversa transcrita](docs/conversa.png)

## Por que este projeto existe

O Consulta Aberta é baseado no [Adjuva](https://adjuva.tech), um software pago e mais completo que criei e uso em consultas reais no meu consultório desde meados de 2026. Os dois seguem o mesmo fluxo: conversa, rascunho, revisão e assinatura. O módulo de assinatura digital veio do Adjuva. O restante foi escrito para este projeto, com opções gratuitas que rodam no próprio computador, e ainda não foi usado em consultas reais.

O Consulta Aberta é gratuito e aberto, para levar essa tecnologia a quem não pode pagar por ela: profissionais autônomos, clínicas pequenas e serviços públicos.

Menos tempo digitando significa mais atenção ao paciente. Créditos, testes e contribuições vão para melhorar a transcrição em português, reduzir erros e atender mais profissões.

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

## Avaliação

O projeto inclui oito consultas fictícias em português, com 89 fatos que os documentos deveriam conter e uma lista de afirmações plausíveis que ninguém disse. Qualquer pessoa pode repetir o teste:

```bash
python -m consulta_aberta.avaliacao
```

Primeiro resultado, com tudo gratuito e local (Whisper `large-v3-turbo` e um modelo pequeno, o Qwen3 de 4 bilhões de parâmetros):

| | Conversa digitada | Conversa falada |
|---|---|---|
| **Fatos omitidos ou errados** | 3 de 89 (3%) | 10 de 89 (11%) |
| **Afirmações da lista que ninguém disse** | 3 | 0 |
| **Atestado criado só quando devido** | 6 de 6 | 6 de 6 |
| **Palavras erradas na transcrição** | não se aplica | 10% em média |

**A voz foi a principal fonte de erro.** Alergia a dipirona virou alergia "a pirona", e nomes de testes e de remédios se perderam. Confira sempre remédios, doses, alergias e lado do corpo.

Como interpretar:

- As vozes são sintéticas, sem ruído nem sotaque. Com pessoas reais, o resultado pode ser pior.
- São poucos casos, e parte do programa e dos critérios foi ajustada com base neles. Isso não é uma validação.
- A contagem é automática e só detecta invenções previstas na lista. Um total zero não significa ausência de invenções.
- Os modelos da OpenAI ainda não foram avaliados.

Os textos completos estão em [`resultados`](resultados).

## Proteções

- O rascunho com um trecho `[confirmar: ...]` não pode ser aprovado.
- Mudar o texto cancela a aprovação. Mudar a conversa descarta os rascunhos.
- Atestado e pedido de exames só são redigidos se a IA citar uma frase que esteja mesmo na conversa. Se ela recusar, você pode escrever o documento.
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

A reproducible evaluation with eight fictitious visits is included. In the first run, with free local models and synthetic voices, 3 of 89 clinical facts were lost from typed conversations and 10 of 89 from spoken ones.

It runs on the user's own computer. Speech recognition (Whisper) and drafting (Ollama) can both run locally at no cost, or through the OpenAI API. Nothing is stored after the visit is closed.

### Why this project exists

Consulta Aberta is based on [Adjuva](https://adjuva.tech), a more complete paid product that I built and have used in real visits in my own practice since mid-2026. Both follow the same workflow: conversation, draft, review and signature. The digital signature module came from Adjuva. The rest was written for this project, with free options that run on the user's own computer, and has not yet been used in real visits.

Consulta Aberta is free and open, to bring this technology to those who cannot pay for it: independent professionals, small clinics and public services.

Less time typing means more attention to the patient. Credits, testing and contributions go toward better transcription in Portuguese, fewer errors and support for more professions.

**Status:** early release (0.1), for testing with fictitious data only. It has not been clinically validated.

**License:** Apache 2.0.
