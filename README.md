# ConservaGO

Aplicacao academica para explorar dados ambientais e comparar Unidades de Conservacao (UCs) em Goias. O sistema combina um mapa interativo, indicadores de queimadas e desmatamento, historico de cobertura vegetal e comparacao de duas areas.

## Executar a aplicacao pronta

Com Python 3 instalado, na raiz do repositorio:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Abra `http://127.0.0.1:8000`. No Windows, use `py` se `python` nao estiver disponivel. A aplicacao e estatica; os dados e a biblioteca Leaflet necessarios para a consulta estao em `dist/`.

## Desenvolver e gerar a publicacao

Requisitos: Node.js 20 ou superior e Python 3.10 ou superior.

```bash
npm ci
npm run build
```

A interface-fonte esta em `src/`, rotinas em `scripts/`, dados processados em `data/generated/` e `data/processed/`, e modelos em `models/`. O build atualiza `dist/`. As dependencias Python para rotinas de geoprocessamento estao em `requirements.txt`.

## O que o sistema oferece

- Quatro modos: resumo e estimativas; mapa de vegetacao; ocorrencias de fogo e desmatamento; comparacao entre duas UCs.
- Cinco graficos comparativos, com valores em hectares ou percentual.
- Camadas de queimadas, PRODES, limites das UCs e municipios.
- Historico MapBiomas de cobertura vegetal para 29 unidades, de 1985 a 2025, e estimativa agregada experimental para 2026.
- Series de PRODES (geometrias disponiveis de 2008 a 2026) e alertas DETER em arquivos processados. O DETER nao tem controle de exibicao no mapa desta versao. Os arquivos PRODES de 2002, 2004 e 2006 nao estao neste checkout e nao aparecem no seletor.

## Limites da previsao

A estimativa de vegetacao usa Random Forest para prever a proporcao agregada de cobertura nativa por unidade. No teste temporal de 2021-2025, a persistencia (repetir o ultimo valor observado) teve erro menor que o modelo. A previsao e experimental e nao deve ser tratada como comprovadamente melhor ou como orientacao operacional. Os contornos espaciais disponiveis sao preliminares ou exploratorios e nao possuem validacao independente documentada. A aplicacao nao calcula risco de incendio.

Os dados de queimadas de 2026 cobrem janeiro a agosto. Periodos e metodologias de queimadas, PRODES e DETER diferem e devem ser interpretados separadamente. Fontes, processamento, metricas e limitacoes estao em `docs/modelo-area-verde.md`, `docs/architecture.md` e `docs/entrega-ciclo-2.md`.

## Verificacao

```bash
npm test
python -m unittest discover -s tests -p "test_*.py"
```

Os arquivos brutos de entrada nao estao incluidos; a publicacao contem os dados processados usados pela aplicacao. Consulte a documentacao para fontes e atribuicoes.
