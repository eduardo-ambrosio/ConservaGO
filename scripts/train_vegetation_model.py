"""Train and evaluate one-step/recursive vegetation-area forecasts."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/processed/vegetation_by_unit_go_1985_2025.csv"
OUTPUT_DIR = ROOT / "data/processed"
MODEL_DIR = ROOT / "models"
LAGS = (1, 2, 3, 5)
FEATURE_COLUMNS = ["unit_id", "year", "boundary_ha", "lag_1", "lag_2", "lag_3", "lag_5", "delta_1", "mean_3"]
NUMERIC_FEATURES = FEATURE_COLUMNS[1:]
TARGET = "vegetation_pct"


def load_data() -> pd.DataFrame:
    data = pd.read_csv(DATA_PATH)
    required = {"id", "name", "sphere", "year", "boundary_ha", "native_vegetation_ha"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Colunas ausentes no CSV: {sorted(missing)}")
    if data.duplicated(["id", "year"]).any():
        raise ValueError("Há linhas duplicadas para uma unidade e ano.")
    if data[list(required)].isna().any().any():
        raise ValueError("Há valores ausentes nas colunas essenciais.")
    if (data["boundary_ha"] <= 0).any():
        raise ValueError("Há unidades com área de limite não positiva.")
    if ((data["native_vegetation_ha"] < 0) | (data["native_vegetation_ha"] > data["boundary_ha"] * 1.001)).any():
        raise ValueError("A área verde está fora dos limites físicos da unidade.")
    data[TARGET] = 100 * data["native_vegetation_ha"] / data["boundary_ha"]
    return data.sort_values(["id", "year"]).reset_index(drop=True)


def build_supervised(data: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    for unit_id, group in data.groupby("id", sort=True):
        series = group.set_index("year")[TARGET].sort_index()
        boundary = float(group["boundary_ha"].iloc[0])
        metadata = group.iloc[0]
        years = series.index.to_list()
        for year in years:
            if any(year - lag not in series.index for lag in LAGS):
                continue
            history = {y: float(series.loc[y]) for y in years if y < year}
            rows.append({
                "unit_id": unit_id,
                "name": metadata["name"],
                "sphere": metadata["sphere"],
                "year": year,
                "boundary_ha": boundary,
                "lag_1": history[year - 1],
                "lag_2": history[year - 2],
                "lag_3": history[year - 3],
                "lag_5": history[year - 5],
                "delta_1": history[year - 1] - history[year - 2],
                "mean_3": float(np.mean([history[year - i] for i in (1, 2, 3)])),
                TARGET: float(series.loc[year]),
                "actual_ha": float(group.loc[group["year"].eq(year), "native_vegetation_ha"].iloc[0]),
            })
    return pd.DataFrame(rows).sort_values(["year", "unit_id"]).reset_index(drop=True)


def make_pipeline(model) -> Pipeline:
    prep = ColumnTransformer(
        transformers=[
            ("unit", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["unit_id"]),
            ("numeric", StandardScaler(), NUMERIC_FEATURES),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    return Pipeline([("features", prep), ("model", model)])


def make_features(unit_id: str, year: int, boundary_ha: float, history: dict[int, float]) -> dict:
    if any(year - lag not in history for lag in LAGS):
        raise ValueError(f"Histórico insuficiente para {unit_id} no ano {year}.")
    return {
        "unit_id": unit_id,
        "year": year,
        "boundary_ha": boundary_ha,
        "lag_1": history[year - 1],
        "lag_2": history[year - 2],
        "lag_3": history[year - 3],
        "lag_5": history[year - 5],
        "delta_1": history[year - 1] - history[year - 2],
        "mean_3": float(np.mean([history[year - i] for i in (1, 2, 3)])),
    }


def recursive_forecast(model, data: pd.DataFrame, start_history_through: int, end_year: int, model_name: str) -> pd.DataFrame:
    histories: dict[str, dict[int, float]] = {}
    unit_info: dict[str, dict] = {}
    for unit_id, group in data.groupby("id", sort=True):
        group = group.sort_values("year")
        histories[unit_id] = {
            int(row.year): float(getattr(row, TARGET))
            for row in group.itertuples(index=False)
            if int(row.year) <= start_history_through
        }
        first = group.iloc[0]
        unit_info[unit_id] = {"name": first["name"], "sphere": first["sphere"], "boundary_ha": float(first["boundary_ha"])}

    results: list[dict] = []
    for year in range(start_history_through + 1, end_year + 1):
        features = pd.DataFrame([
            make_features(unit_id, year, info["boundary_ha"], histories[unit_id])
            for unit_id, info in unit_info.items()
        ])
        if model is None:
            predicted = features["lag_1"].to_numpy(dtype=float)
        else:
            predicted = np.asarray(model.predict(features[FEATURE_COLUMNS]), dtype=float)
        predicted = np.clip(predicted, 0.0, 100.0)

        for idx, (unit_id, info) in enumerate(unit_info.items()):
            prediction_pct = float(predicted[idx])
            histories[unit_id][year] = prediction_pct
            results.append({
                "id": unit_id,
                "name": info["name"],
                "sphere": info["sphere"],
                "year": year,
                "boundary_ha": info["boundary_ha"],
                "prediction_pct": prediction_pct,
                "prediction_ha": info["boundary_ha"] * prediction_pct / 100,
                "model": model_name,
            })
    return pd.DataFrame(results)


def score(predictions: pd.DataFrame, actuals: pd.DataFrame) -> dict:
    joined = predictions.merge(actuals[["id", "year", TARGET, "native_vegetation_ha"]], on=["id", "year"], validate="one_to_one")
    errors_pct = joined["prediction_pct"] - joined[TARGET]
    errors_ha = joined["prediction_ha"] - joined["native_vegetation_ha"]
    return {
        "rows": int(len(joined)),
        "years": [int(joined["year"].min()), int(joined["year"].max())],
        "mae_percentage_points": float(mean_absolute_error(joined[TARGET], joined["prediction_pct"])),
        "rmse_percentage_points": float(mean_squared_error(joined[TARGET], joined["prediction_pct"]) ** 0.5),
        "r2_percentage": float(r2_score(joined[TARGET], joined["prediction_pct"])),
        "mae_hectares": float(mean_absolute_error(joined["native_vegetation_ha"], joined["prediction_ha"])),
        "rmse_hectares": float(mean_squared_error(joined["native_vegetation_ha"], joined["prediction_ha"]) ** 0.5),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    data = load_data()
    supervised = build_supervised(data)

    units = sorted(data["id"].unique())
    if len(units) != 29:
        raise ValueError(f"Esperava 29 unidades de Goiás; encontrei {len(units)}.")
    if "parques_nacionais_federais:1" in units:
        raise ValueError("Parque Nacional de Brasília/DF não deve entrar no recorte de Goiás.")

    candidates = {
        "ridge": make_pipeline(Ridge(alpha=10.0)),
        "random_forest": make_pipeline(RandomForestRegressor(
            n_estimators=400,
            min_samples_leaf=5,
            max_features=0.9,
            random_state=42,
            n_jobs=-1,
        )),
    }

    validation_actuals = data[data["year"].between(2019, 2020)]
    validation_results: dict[str, dict] = {}
    for name, model in candidates.items():
        model.fit(supervised.loc[supervised["year"] <= 2018, FEATURE_COLUMNS], supervised.loc[supervised["year"] <= 2018, TARGET])
        pred = recursive_forecast(model, data, 2018, 2020, name)
        validation_results[name] = score(pred, validation_actuals)

    best_name = min(candidates, key=lambda name: validation_results[name]["mae_percentage_points"])
    selected = candidates[best_name]
    fit_rows = supervised[supervised["year"] <= 2020]
    selected.fit(fit_rows[FEATURE_COLUMNS], fit_rows[TARGET])

    test_actuals = data[data["year"].between(2021, 2025)]
    test_predictions = recursive_forecast(selected, data, 2020, 2025, best_name)
    baseline_predictions = recursive_forecast(None, data, 2020, 2025, "persistence_baseline")
    test_predictions.to_csv(OUTPUT_DIR / "vegetation_test_predictions_2021_2025.csv", index=False, encoding="utf-8-sig")
    baseline_predictions.to_csv(OUTPUT_DIR / "vegetation_baseline_predictions_2021_2025.csv", index=False, encoding="utf-8-sig")

    metrics = {
        "dataset": str(DATA_PATH.relative_to(ROOT)),
        "scope": "27 Goiás state conservation units + National Parks of Chapada dos Veadeiros and Emas; Brasília excluded",
        "rows": int(len(data)),
        "units": int(data["id"].nunique()),
        "years": [int(data["year"].min()), int(data["year"].max())],
        "supervised_rows": int(len(supervised)),
        "features": FEATURE_COLUMNS,
        "target": "native_vegetation_ha / boundary_ha * 100",
        "validation": {"period": [2019, 2020], "models": validation_results, "selected_model": best_name},
        "test": {
            "period": [2021, 2025],
            "selected_model": score(test_predictions, test_actuals),
            "persistence_baseline": score(baseline_predictions, test_actuals),
        },
        "evaluation": "Recursive multi-year forecast: test predictions use only observations through 2020; later lags use earlier predictions.",
        "limitations": [
            "Only 29 distinct units and 41 annual observations per unit are available.",
            "The validation and test windows are short; the metrics are preliminary.",
            "A one-year model forecast does not establish long-term ecological change or causality.",
        ],
    }
    (OUTPUT_DIR / "vegetation_model_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    all_rows = supervised
    selected.fit(all_rows[FEATURE_COLUMNS], all_rows[TARGET])
    artifact = {
        "pipeline": selected,
        "model_name": best_name,
        "feature_columns": FEATURE_COLUMNS,
        "lag_years": LAGS,
        "scope": metrics["scope"],
        "trained_through_year": int(data["year"].max()),
        "target": metrics["target"],
    }
    joblib.dump(artifact, MODEL_DIR / "vegetation_area_forecaster.joblib")
    forecast_2026 = recursive_forecast(selected, data, 2025, 2026, best_name)
    forecast_2026.to_csv(OUTPUT_DIR / "vegetation_forecast_2026_by_unit.csv", index=False, encoding="utf-8-sig")

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\nModelo final: {MODEL_DIR / 'vegetation_area_forecaster.joblib'}")
    print(f"Previsão 2026: {OUTPUT_DIR / 'vegetation_forecast_2026_by_unit.csv'}")


if __name__ == "__main__":
    main()
