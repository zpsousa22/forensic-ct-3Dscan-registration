# Integração de Dados de TC e Scan 3D na Documentação Médico-Legal

Código da dissertação de mestrado (ISEP / INMLCF, I.P.): uma aplicação que guarda os casos, as TC e os scans 3D numa base de dados e alinha automaticamente o scan à pele extraída da TC, avaliando o alinhamento numa zona do corpo definida a partir do osso.

## Requisitos

- Python 3.13 (a tese foi feita num ambiente conda) com `tkinter` instalado
- MySQL 8.0 ou superior (o esquema usa `utf8mb4_0900_ai_ci` e restrições `CHECK`)
- Os pacotes de `requirements.txt`

## Instalação

```
pip install -r requirements.txt
```

## Base de dados

1. Cria a estrutura (sem dados) no MySQL, por exemplo na linha de comandos do MySQL:
   ```
   SOURCE db/schema.sql;
   ```
   Isto cria a base `tese_oficial` com todas as tabelas. Os ficheiros em `db/migrations/` são só o histórico das alterações ao esquema; numa base nova **não** é preciso corrê-los.
2. Copia `.env.example` para `.env` e preenche os dados de ligação:
   ```
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=...
   DB_PASSWORD=...
   DB_NAME=tese_oficial
   ```
   O `.env` não vai para o git.
3. Cria a conta de administrador (pede o nome e a password no terminal):
   ```
   python -m db.create_admin
   ```
   O script imprime o ID de utilizador que se escreve no ecrã de login.

## Arrancar a aplicação

Na pasta do projeto:

```
python start.py
```

Os ficheiros dos casos (DICOM, scans, resultados) ficam na pasta `assets/`, criada pela própria aplicação. Esta pasta **não** faz parte do repositório, porque contém dados dos casos.

## Estrutura

| Pasta / ficheiro | Conteúdo |
|---|---|
| `start.py`, `main.py` | Arranque da aplicação |
| `UI/` | Janelas (Tkinter) |
| `crc/` | Acesso à base de dados e regras da aplicação (casos, utilizadores, permissões, auditoria, alinhamentos) |
| `pipeline/` | Leitura da TC e do scan, extração da pele, definição da zona e alinhamento (`alignment/`) |
| `db/` | `schema.sql`, `create_admin.py` e o histórico de migrações |
| `tests/` | Testes das funções de qualidade, distâncias, transformações e refinamento |
| `experiments/` | Scripts que geram os resultados e as figuras da tese |

## Testes

Na pasta do projeto, por exemplo:

```
python -m tests.test_quality
python -m tests.test_distances
python -m tests.test_transforms
python -m tests.test_fine_base
```

## Scripts da tese (`experiments/`)

Correm-se na pasta do projeto com `python -m experiments.<nome>`. Precisam da base de dados com os casos e da pasta `assets/`, por isso só funcionam na máquina onde os dados existem. O cabeçalho de cada script explica as opções.

| Script | O que faz |
|---|---|
| `results_table` | Tabela de resultados a partir da base de dados |
| `plot_resultados_casos` | Figuras agregadas dos resultados, por caso |
| `plot_grosseiro_casos` | Qualidade do alinhamento grosseiro (PCA e FPFH), por caso |
| `plot_caracteristicas_casos` | Mediana na zona, por caso, separada pelo estado de autorização |
| `plot_imc_mediana` | IMC contra a mediana na zona |
| `pca_hipoteses_casos` | Valores próprios das duas peles e orientações testadas no PCA |
| `figura_zona_casos` | Zona de avaliação em vários casos |
| `run_recovery`, `plot_recovery` | Teste de recuperação do refinamento e respetiva figura |
| `fpfh_repeatability` | Repetibilidade do FPFH |
| `validate_open3d` | Validação do refinamento próprio contra o Open3D |
| `alinhar_casos` | Realinha todos os casos de teste com a zona final, para os números da tese saírem da mesma versão do método. **Altera a base de dados e apaga os alinhamentos antigos de cada caso**: usa-se primeiro com `--so-ver` |
