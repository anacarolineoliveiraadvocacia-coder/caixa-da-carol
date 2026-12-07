# central/dados — dados REAIS (não versionados)

Tudo nesta pasta, exceto este arquivo, é ignorado pelo git (o repositório é
público). Aqui ficam:

- `CENTRAL_FINANCEIRA_2027.xlsx` — a planilha de trabalho (criada com
  `python3 central/central.py iniciar`);
- `backups/` — cópia automática antes de cada gravação;
- `lotes/` — lotes de fatura/extrato e texto extraído dos PDFs;
- `relatorios/` — fechamentos mensais;
- `para-app/` — pacotes `cfin-intercambio` para importar no app;
- `perfil.json` — `{"nomes_proprios": ["..."]}` para reconhecer transferências
  entre contas próprias;
- `regras_extra.json` — regras pessoais de classificação (opcional).

Guarde uma cópia desta pasta fora do repositório (Drive/OneDrive) — ela é o
seu banco de dados.
