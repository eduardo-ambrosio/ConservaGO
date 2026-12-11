"""Compare vegetation-only and PRODES-augmented supervised forecasts."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/processed/vegetation_by_unit_go_1985_2025.csv"
PRODES_PATH = ROOT / "data/processed/prodes_area_by_unit_observed_year.csv"
OUTPUT_DIR = ROOT / "data/processed"
MODEL_DIR = ROOT / "models"
LAGS = (1, 2, 3, 5)
BASE_FEATURES = ["unit_id", "year", "boundary_ha", "lag_1", "lag_2", "lag_3", "lag_5", "delta_1", "mean_3"]
PRODES_FEATURES = ["prodes_cumulative_pct_boundary", "prodes_latest_loss_pct_boundary", "prodes_years_since_update", "prodes_available"]
ALL_FEATURES = BASE_FEATURES + PRODES_FEATURES
TARGET = "vegetation_pct"


def prodes_state(prodes: pd.DataFrame, unit_id: str, target_year: int, available_through: int | None = None) -> dict:
    cutoff = target_year - 1
    if available_through is not None:
        cutoff = min(cutoff, available_through)
    observed = prodes[(prodes["id"] == unit_id) & (prodes["year"] <= cutoff)].sort_values("year")
    if observed.empty:
        return {
            "prodes_cumulative_pct_boundary": 0.0,
            "prodes_latest_loss_pct_boundary": 0.0,
            "prodes_years_since_update": 0.0,
            "prodes_available": 0.0,
        }
    boundary = float(observed["boundary_ha"].iloc[0])
    latest = observed.iloc[-1]
    return {
        "prodes_cumulative_pct_boundary": float(observed["prodes_loss_ha"].sum() / boundary * 100),
        "prodes_latest_loss_pct_boundary": float(latest["prodes_loss_ha"] / boundary * 100),
        "prodes_years_since_update": float(cutoff - int(latest["year"])),
        "prodes_available": 1.0,
    }


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    data = pd.read_csv(DATA_PATH)
    prodes = pd.read_csv(PRODES_PATH)
    required = {"id", "name", "sphere", "year", "boundary_ha", "native_vegetation_ha"}
    if required - set(data.columns):
        raise ValueError(f"Colunas ausentes na cobertura: {sorted(required - set(data.columns))}")
    if data.duplicated(["id", "year"]).any() or data[list(required)].isna().any().any():
        raise ValueError("A base de cobertura contém duplicatas ou valores ausentes.")
    if prodes.duplicated(["id", "year"]).any() or prodes.isna().any().any():
        raise ValueError("A tabela PRODES contém duplicatas ou valores ausentes.")
    if data["id"].nunique() != 29 or "parques_nacionais_federais:1" in set(data["id"]):
        raise ValueError("O recorte deve conter 29 UCs de Goiás e excluir o Parque Nacional de Brasília.")
    data[TARGET] = 100 * data["native_vegetation_ha"] / data["boundary_ha"]
    unit_areas = data[["id", "boundary_ha"]].drop_duplicates("id")
    prodes = prodes.merge(unit_areas, on="id", how="left", validate="many_to_one")
    if prodes["boundary_ha"].isna().any():
        raise ValueError("A tabela PRODES contém unidades sem correspondência na base de vegetação.")
    return data.sort_values(["id", "year"]).reset_index(drop=True), prodes


def build_supervised(data: pd.DataFrame, prodes: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    for unit_id, group in data.groupby("id", sort=True):
        group = group.sort_values("year")
        series = group.set_index("year")[TARGET]
        boundary = float(group["boundary_ha"].iloc[0])
        for row in group.itertuples(index=False):
            year = int(row.year)
            if any(year - lag not in series.index for lag in LAGS):
                continue
            history = {year - lag: float(series.loc[year - lag]) for lag in LAGS}
            latest_three = [float(series.loc[year - lag]) for lag in (1, 2, 3)]
            features = {
                "unit_id": unit_id,
                "year": year,
                "boundary_ha": boundary,
                "lag_1": history[year - 1],
                "lag_2": history[year - 2],
                "lag_3": history[year - 3],
                "lag_5": history[year - 5],
                "delta_1": history[year - 1] - history[year - 2],
                "mean_3": float(np.mean(latest_three)),
                **prodes_state(prodes, unit_id, year),
                TARGET: float(getattr(row, TARGET)),
                "actual_ha": float(getattr(row, "native_vegetation_ha")),
                "name": getattr(row, "name"),
                "sphere": getattr(row, "sphere"),
            }
            rows.append(features)
    return pd.DataFrame(rows).sort_values(["year", "unit_id"]).reset_index(drop=True)


def make_pipeline(estimator, feature_columns: list[str]) -> Pipeline:
    numeric = [column for column in feature_columns if column != "unit_id"]
    prep = ColumnTransformer(
        [
            ("unit", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["unit_id"]),
            ("numeric", StandardScaler(), numeric),
        ],
        verbose_feature_names_out=False,
    )
    return Pipeline([("features", prep), ("model", estimator)])


def make_row(unit_id: str, target_year: int, boundary: float, history: dict[int, float], prodes: pd.DataFrame, available_through: int | None) -> dict:
    return {
        "unit_id": unit_id,
        "year": target_year,
        "boundary_ha": boundary,
        "lag_1": history[target_year - 1],
        "lag_2": history[target_year - 2],
        "lag_3": history[target_year - 3],
        "lag_5": history[target_year - 5],
        "delta_1": history[target_year - 1] - history[target_year - 2],
        "mean_3": float(np.mean([history[target_year - i] for i in (1, 2, 3)])),
        **prodes_state(prodes, unit_id, target_year, available_through),
    }


def forecast(model, data: pd.DataFrame, prodes: pd.DataFrame, origin_year: int, end_year: int, model_name: str, feature_columns: list[str]) -> pd.DataFrame:
    histories: dict[str, dict[int, float]] = {}
    info: dict[str, dict] = {}
    for unit_id, group in data.groupby("id", sort=True):
        group = group.sort_values("year")
        histories[unit_id] = {int(r.year): float(getattr(r, TARGET)) for r in group.itertuples(index=False) if int(r.year) <= origin_year}
        first = group.iloc[0]
        info[unit_id] = {"name": first["name"], "sphere": first["sphere"], "boundary_ha": float(first["boundary_ha"])}

    rows: list[dict] = []
    for year in range(origin_year + 1, end_year + 1):
        x = pd.DataFrame([
            make_row(unit_id, year, unit["boundary_ha"], histories[unit_id], prodes, origin_year)
            for unit_id, unit in info.items()
        ])
        yhat = x["lag_1"].to_numpy(dtype=float) if model is None else np.asarray(model.predict(x[feature_columns]), dtype=float)
        yhat = np.clip(yhat, 0, 100)
        for index, (unit_id, unit) in enumerate(info.items()):
            pct = float(yhat[index])
            histories[unit_id][year] = pct
            rows.append({
                "id": unit_id,
                "name": unit["name"],
                "sphere": unit["sphere"],
                "year": year,
                "boundary_ha": unit["boundary_ha"],
                "prediction_pct": pct,
                "prediction_ha": unit["boundary_ha"] * pct / 100,
                "model": model_name,
            })
    return pd.DataFrame(rows)


def rolling_one_step(model, data: pd.DataFrame, prodes: pd.DataFrame, first_year: int, last_year: int, model_name: str, feature_columns: list[str]) -> pd.DataFrame:
    """Predict each year using only observed target and PRODES data through the prior year."""
    rows: list[dict] = []
    for year in range(first_year, last_year + 1):
        info: list[dict] = []
        for unit_id, group in data.groupby("id", sort=True):
            group = group.sort_values("year")
            history = {int(r.year): float(getattr(r, TARGET)) for r in group.itertuples(index=False) if int(r.year) < year}
            first = group.iloc[0]
            features = make_row(unit_id, year, float(first["boundary_ha"]), history, prodes, year - 1)
            info.append({
                **features,
                "id": unit_id,
                "name": first["name"],
                "sphere": first["sphere"],
                "boundary_ha": float(first["boundary_ha"]),
            })
        frame = pd.DataFrame(info)
        yhat = frame["lag_1"].to_numpy(dtype=float) if model is None else np.asarray(model.predict(frame[feature_columns]), dtype=float)
        yhat = np.clip(yhat, 0, 100)
        for index, row in frame.reset_index(drop=True).iterrows():
            pct = float(yhat[index])
            rows.append({
                "id": row["id"],
                "name": row["name"],
                "sphere": row["sphere"],
                "year": year,
                "boundary_ha": float(row["boundary_ha"]),
                "prediction_pct": pct,
                "prediction_ha": float(row["boundary_ha"]) * pct / 100,
                "model": model_name,
            })
    return pd.DataFrame(rows)


def score(pred: pd.DataFrame, actual: pd.DataFrame) -> dict:
    joined = pred.merge(actual[["id", "year", TARGET, "native_vegetation_ha"]], on=["id", "year"], validate="one_to_one")
    return {
        "rows": int(len(joined)),
        "years": [int(joined.year.min()), int(joined.year.max())],
        "mae_percentage_points": float(mean_absolute_error(joined[TARGET], joined["prediction_pct"])),
        "rmse_percentage_points": float(mean_squared_error(joined[TARGET], joined["prediction_pct"]) ** 0.5),
        "r2_percentage": float(r2_score(joined[TARGET], joined["prediction_pct"])),
        "mae_hectares": float(mean_absolute_error(joined["native_vegetation_ha"], joined["prediction_ha"])),
        "rmse_hectares": float(mean_squared_error(joined["native_vegetation_ha"], joined["prediction_ha"]) ** 0.5),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    data, prodes = load_inputs()
    supervised = build_supervised(data, prodes)

    candidates = {
        "ridge_with_prodes": (make_pipeline(Ridge(alpha=10.0), ALL_FEATURES), ALL_FEATURES),
        "random_forest_with_prodes": (
            make_pipeline(RandomForestRegressor(n_estimators=400, min_samples_leaf=5, max_features=0.9, random_state=42, n_jobs=-1), ALL_FEATURES),
            ALL_FEATURES,
        ),
        "ridge_vegetation_only": (make_pipeline(Ridge(alpha=10.0), BASE_FEATURES), BASE_FEATURES),
        "random_forest_vegetation_only": (
            make_pipeline(RandomForestRegressor(n_estimators=400, min_samples_leaf=5, max_features=0.9, random_state=42, n_jobs=-1), BASE_FEATURES),
            BASE_FEATURES,
        ),
    }

    validation_actuals = data[data.year.between(2019, 2020)]
    validation: dict[str, dict] = {}
    for name, (model, columns) in candidates.items():
        train = supervised[supervised.year <= 2018]
        model.fit(train[columns], train[TARGET])
        predicted = rolling_one_step(model, data, prodes, 2019, 2020, name, columns)
        validation[name] = score(predicted, validation_actuals)

    selected_name = min(candidates, key=lambda name: validation[name]["mae_percentage_points"])
    selected, selected_features = candidates[selected_name]
    fit = supervised[supervised.year <= 2020]
    selected.fit(fit[selected_features], fit[TARGET])

    test_actuals = data[data.year.between(2021, 2025)]
    test_scores: dict[str, dict] = {}
    test_predictions: dict[str, pd.DataFrame] = {}
    for name, (model, columns) in candidates.items():
        train = supervised[supervised.year <= 2020]
        model.fit(train[columns], train[TARGET])
        predicted = rolling_one_step(model, data, prodes, 2021, 2025, name, columns)
        test_predictions[name] = predicted
        test_scores[name] = score(predicted, test_actuals)
    selected_test = test_predictions[selected_name]
    baseline_test = rolling_one_step(None, data, prodes, 2021, 2025, "persistence_baseline", BASE_FEATURES)
    open_loop_test = forecast(selected, data, prodes, 2020, 2025, selected_name, selected_features)
    open_loop_baseline = forecast(None, data, prodes, 2020, 2025, "persistence_baseline", BASE_FEATURES)
    selected_test.to_csv(OUTPUT_DIR / "vegetation_test_predictions_v2_2021_2025.csv", index=False, encoding="utf-8-sig")
    baseline_test.to_csv(OUTPUT_DIR / "vegetation_baseline_predictions_v2_2021_2025.csv", index=False, encoding="utf-8-sig")

    metrics = {
        "scope": "27 Goiás state conservation units + National Parks of Chapada dos Veadeiros and Emas; Brasília excluded",
        "vegetation_rows": int(len(data)),
        "prodes_rows": int(len(prodes)),
        "prodes_units": int(prodes.id.nunique()),
        "prodes_observed_years": sorted(int(year) for year in prodes.year.unique()),
        "prodes_interpretation": "Observed PRODES polygon area clipped to each UC. The local files only contain usable geometries from 2008 onward; earlier years are flagged unavailable, not zero.",
        "features_with_prodes": ALL_FEATURES,
        "prodes_features": PRODES_FEATURES,
        "validation": {"period": [2019, 2020], "scores": validation, "selected_model": selected_name},
        "test": {
            "period": [2021, 2025],
            "protocol": "Rolling one-step-ahead: for each year, observed target and PRODES inputs through the preceding year are available.",
            "candidate_scores": test_scores,
            "selected_model": test_scores[selected_name],
            "persistence_baseline": score(baseline_test, test_actuals),
            "open_loop_five_year": {
                "selected_model": score(open_loop_test, test_actuals),
                "persistence_baseline": score(open_loop_baseline, test_actuals),
            },
        },
        "forecast_protocol": "The main test emulates annual refreshes. A separate open-loop five-year test freezes PRODES at 2020 and feeds predicted vegetation lags forward.",
        "limitations": [
            "PRODES source years before 2008 are unavailable as geometries in the local project files; 2009 and 2011 are not reporting years in the local layer sequence.",
            "Fire and climate histories by UC are not present locally and were not fabricated or added.",
            "There are 29 spatial units; unit-year rows are not independent observations.",
            "The short validation/test windows make results preliminary.",
        ],
    }
    (OUTPUT_DIR / "vegetation_model_metrics_v2.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    selected.fit(supervised[selected_features], supervised[TARGET])
    artifact = {
        "pipeline": selected,
        "model_name": selected_name,
        "feature_columns": selected_features,
        "lag_years": LAGS,
        "prodes_feature_columns": PRODES_FEATURES if "with_prodes" in selected_name else [],
        "scope": metrics["scope"],
        "trained_through_year": 2025,
        "target": "native_vegetation_ha / boundary_ha * 100",
    }
    joblib.dump(artifact, MODEL_DIR / "vegetation_area_forecaster_v2.joblib")
    forecast(selected, data, prodes, 2025, 2026, selected_name, selected_features).to_csv(
        OUTPUT_DIR / "vegetation_forecast_2026_v2.csv", index=False, encoding="utf-8-sig"
    )

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"Modelo: {MODEL_DIR / 'vegetation_area_forecaster_v2.joblib'}")


if __name__ == "__main__":
    main()
