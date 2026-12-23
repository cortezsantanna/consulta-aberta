# Como contribuir

Contribuições de profissionais de saúde e de desenvolvedores são bem-vindas. Você não precisa programar para ajudar.

## A regra mais importante

**Nunca envie dados, áudios ou documentos de pacientes reais**, nem mesmo sem o nome. Use só situações inventadas.

## Se você é profissional de saúde

- Conte um erro que o rascunho cometeu, recriando a situação com dados fictícios.
- Sugira um modelo de documento para a sua profissão.
- Proponha uma consulta fictícia para a avaliação.

Abra uma [issue](../../issues/new/choose) e descreva em palavras simples.

## Se você desenvolve

```bash
pip install -e ".[dev]"
pytest
```

1. Para mudanças grandes, abra uma issue antes.
2. Inclua um teste para cada correção.
3. Se mudar instruções da IA ou modelos de documento, rode a avaliação antes e depois e mostre os dois resultados no pull request:

```bash
python -m consulta_aberta.avaliacao
```

### Nova consulta fictícia

Os casos ficam em `src/consulta_aberta/avaliacao/casos.json`. Cada um tem a conversa, os fatos que o documento precisa conter (`fatos`) e afirmações plausíveis que ninguém disse (`nao_dito`). Os padrões são expressões regulares, sem acentos e em minúsculas.

## O que não aceitamos

- Mudanças que permitam gerar PDF sem revisão do profissional
- Envio de dados a serviços sem escolha clara do usuário
- Funções que decidam diagnóstico ou tratamento pelo profissional

Ao contribuir, você concorda em licenciar seu trabalho sob a Apache 2.0.
