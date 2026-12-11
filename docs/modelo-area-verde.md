# Modelo supervisionado de área verde

## Escopo e dados

- Alvo: porcentagem da área da UC classificada como vegetação nativa; a previsão também é convertida para hectares.
- Recorte: 27 UCs estaduais de Goiás e os Parques Nacionais da Chapada dos Veadeiros e das Emas. Parque Nacional de Brasília foi excluído por estar no DF.
- MapBiomas: 1.189 linhas (29 UCs × 41 anos, 1985–2025). O alvo soma as classes 3, 4, 6, 7, 11, 12 e 77 da legenda oficial. [MapBiomas Coleção 11](https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/).
- PRODES: 464 agregações UC-ano, em 16 anos disponíveis (2008, 2010, 2012 e 2013–2025). As geometrias locais de 2002–2006 são ponteiros Git LFS, não os dados. Para anos anteriores à primeira geometria disponível, PRODES é marcado como indisponível, nunca como desmatamento zero.
- Fogo e clima não foram acrescentados: não há séries anuais completas por UC nos arquivos locais atuais.

## Variáveis e treinamento

Foram comparadas versões com e sem PRODES. As variáveis comuns são unidade, ano, área do limite, área verde dos anos anteriores (defasagens de 1, 2, 3 e 5 anos), variação no ano anterior e média móvel de 3 anos. A versão PRODES também usa perda observada acumulada desde 2008 como porcentagem da área da UC, perda na última observação, anos desde essa observação e indicador de disponibilidade.

Os algoritmos avaliados são Ridge e Random Forest. A validação temporal usa 2019–2020, e o teste final usa 2021–2025. O teste principal simula atualização anual: para prever cada ano, só usa dados observados até o ano anterior. Também foi calculado um teste mais exigente de previsão aberta por cinco anos, sem atualizar os dados após 2020. A métrica principal é o MAE em pontos percentuais da área de cada UC.

## Resultado

Na validação, Random Forest sem PRODES foi selecionado, com MAE de **0,336 ponto percentual** em 2019–2020. A diferença para Random Forest com PRODES foi pequena (0,338), e os resultados de validação são baseados em apenas dois anos.

| Método no teste 2021–2025 | MAE (pontos percentuais) | RMSE (pontos percentuais) | MAE (ha) |
| --- | ---: | ---: | ---: |
| Random Forest selecionado na validação | 0,531 | 0,975 | 228,4 |
| Persistência (repete o ano anterior) | **0,395** | **0,851** | **156,3** |
| Ridge sem PRODES (comparação diagnóstica) | 0,513 | 0,915 | 162,9 |

O baseline de persistência foi mais preciso na métrica principal. Adicionar PRODES não trouxe melhora consistente no teste; por isso a versão escolhida pela validação não usa PRODES. No teste aberto de cinco anos, o Random Forest também ficou atrás do baseline (MAE 0,894 contra 0,691 ponto percentual).

**Conclusão:** há modelos supervisionados treinados e avaliados, mas ainda não há evidência de que o ML supere a linha de base. R² alto não muda essa conclusão; as séries de área verde são estáveis, então repetir o valor anterior já funciona bem. O modelo serve como protótipo acadêmico. Para uma aplicação que precise da previsão mais precisa hoje, o baseline é a escolha mais defensável até refinarmos o ML.

## Previsão demonstrativa

O arquivo de previsão para 2026 contém estimativas por UC, feitas pelo Random Forest final reajustado com dados até 2025. São previsões, não valores observados. As áreas de UCs podem se sobrepor, então não se deve somar suas previsões para anunciar uma área total única.

## Artefatos

- Agregação PRODES por UC e ano: `data/processed/prodes_area_by_unit_observed_year.csv`.
- Script de agregação espacial: `scripts/prepare_prodes_features.py`.
- Script de comparação e treinamento: `scripts/train_vegetation_model_with_prodes.py`.
- Métricas detalhadas: `data/processed/vegetation_model_metrics_v2.json`.
- Modelo final: `models/vegetation_area_forecaster_v2.joblib`.
- Previsão demonstrativa: `data/processed/vegetation_forecast_2026_v2.csv`.

## Limitações e próximos dados

Há 29 séries espaciais e poucas janelas de validação; as linhas UC-ano não são observações ecológicas independentes. O histórico PRODES local começa em 2008 e tem anos sem observação; a perda é calculada apenas onde existe geometria. Chuva, temperatura e cicatrizes de fogo anuais por UC podem ser testadas depois, mas precisam de histórico consistente e avaliação temporal equivalente. Variáveis novas não garantem melhora.
