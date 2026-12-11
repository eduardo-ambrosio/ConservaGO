# Processed vegetation dataset

`vegetation_by_unit_go_1985_2025.csv` is derived from the MapBiomas Collection 11 export in `data/raw/gee/conservago_vegetation_by_unit_1985_2025_v2.csv`.

- Covers 27 state conservation units and the National Parks of Chapada dos Veadeiros and Emas in Goiás.
- Excludes Parque Nacional de Brasília because it is in the Federal District.
- Contains 1,189 rows: 29 units × 41 years (1985–2025).
- Target: annual native-vegetation area in hectares, based on MapBiomas classes 3, 4, 6, 7, 11, 12, and 77.
- Structural checks found no missing values, duplicate unit-year rows, negative areas, or vegetation areas exceeding the corresponding boundary area.

For a time-series evaluation, split training and test data chronologically by year to avoid leaking later observations into training.

The local PRODES geometries were also intersected with each target unit and saved as `prodes_area_by_unit_observed_year.csv`. Usable local layers cover 2008, 2010, 2012, and 2013–2025; the missing 2002–2006 GeoJSONs are Git LFS pointer files. The PRODES-augmented candidates were compared with vegetation-only models and a persistence baseline by `scripts/train_vegetation_model_with_prodes.py`. Fire and climate series are not available locally at adequate annual coverage per unit, so they were not imputed.
