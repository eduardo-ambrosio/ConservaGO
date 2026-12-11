"""Aggregate available annual PRODES polygons to Goiás conservation units."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree
from shapely import make_valid


ROOT = Path(__file__).resolve().parents[1]
MAP_DIR = ROOT / "data/generated/map"
BOUNDARIES = MAP_DIR / "boundaries.geojson"
OUTPUT = ROOT / "data/processed/prodes_area_by_unit_observed_year.csv"
EXCLUDED_UNIT_ID = "parques_nacionais_federais:1"  # Parque Nacional de Brasília (DF)
AREA_CRS = "EPSG:5880"  # SIRGAS 2000 / Brazil Polyconic, metres


def main() -> None:
    source = json.loads(BOUNDARIES.read_text(encoding="utf-8"))
    units = [f for f in source["units"]["features"] if f["properties"]["id"] != EXCLUDED_UNIT_ID]
    if len(units) != 29:
        raise ValueError(f"Esperava 29 unidades de Goiás; encontrei {len(units)}.")

    project = Transformer.from_crs("EPSG:4326", AREA_CRS, always_xy=True).transform
    unit_info = []
    unit_geometries = []
    for feature in units:
        geometry = transform(project, make_valid(shape(feature["geometry"])))
        unit_info.append(feature["properties"])
        unit_geometries.append(geometry)
    tree = STRtree(unit_geometries)

    files: list[tuple[int, Path]] = []
    for path in MAP_DIR.glob("desmatamento_prodes_*.geojson"):
        match = re.search(r"_(\d{4})\.geojson$", path.name)
        if not match:
            continue
        year = int(match.group(1))
        if 2008 <= year <= 2025:
            if path.read_text(encoding="utf-8", errors="replace").startswith("version https://git-lfs.github.com/spec/v1"):
                continue
            files.append((year, path))
    files.sort()
    if not files:
        raise FileNotFoundError("Nenhum GeoJSON PRODES local de 2008 a 2025 foi encontrado.")

    rows: list[dict] = []
    for year, path in files:
        collection = json.loads(path.read_text(encoding="utf-8"))
        totals = [0.0] * len(units)
        for feature in collection["features"]:
            raw_geometry = feature.get("geometry")
            if not raw_geometry:
                continue
            geometry = transform(project, make_valid(shape(raw_geometry)))
            if geometry.is_empty or geometry.area <= 0:
                continue
            for index in tree.query(geometry, predicate="intersects"):
                intersection = geometry.intersection(unit_geometries[int(index)])
                if not intersection.is_empty:
                    totals[int(index)] += intersection.area / 10000.0

        for info, area_ha in zip(unit_info, totals):
            rows.append({
                "id": info["id"],
                "name": info["name"],
                "year": year,
                "prodes_loss_ha": area_ha,
                "source_file": path.name,
            })
        print(f"{year}: {len(collection['features'])} polígonos processados")

    result = pd.DataFrame(rows).sort_values(["id", "year"]).reset_index(drop=True)
    if result.duplicated(["id", "year"]).any() or result.isna().any().any():
        raise ValueError("A tabela PRODES agregada tem duplicatas ou valores ausentes.")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    print(f"Salvo: {OUTPUT}")
    print(f"Unidades: {result['id'].nunique()}; anos observados: {sorted(result['year'].unique().tolist())}; linhas: {len(result)}")


if __name__ == "__main__":
    main()
