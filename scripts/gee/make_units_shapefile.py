"""Package the local unit GeoJSON properties as a GEE-friendly zipped shapefile."""

from __future__ import annotations

import csv
import json
import shutil
import struct
import zipfile
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/raw/gee/units_upload.csv"
OUTPUT_DIR = ROOT / "data/raw/gee/units_go_shapefile"
ZIP_PATH = ROOT / "data/raw/gee/units_go_shapefile.zip"
DOWNLOADS_COPY = Path.home() / "Downloads/units_go_shapefile.zip"
BASE = "units_go"


def signed_area(ring: list[list[float]]) -> float:
    return sum(
        ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
        for i in range(len(ring) - 1)
    ) / 2


def orient_ring(ring: list[list[float]], clockwise: bool) -> list[tuple[float, float]]:
    points = [(float(p[0]), float(p[1])) for p in ring]
    is_clockwise = signed_area(ring) < 0
    if is_clockwise != clockwise:
        points.reverse()
    return points


def polygon_parts(geometry: dict) -> list[list[tuple[float, float]]]:
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    result = []
    for polygon in polygons:
        for ring_index, ring in enumerate(polygon):
            result.append(orient_ring(ring, clockwise=(ring_index == 0)))
    return result


def polygon_record(geometry: dict) -> tuple[bytes, tuple[float, float, float, float]]:
    parts = polygon_parts(geometry)
    points = [point for ring in parts for point in ring]
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    bounds = (min(xs), min(ys), max(xs), max(ys))
    starts = []
    count = 0
    for ring in parts:
        starts.append(count)
        count += len(ring)

    content = bytearray(struct.pack("<i4d2i", 5, *bounds, len(parts), len(points)))
    content.extend(struct.pack("<" + "i" * len(starts), *starts))
    for x, y in points:
        content.extend(struct.pack("<2d", x, y))
    return bytes(content), bounds


def shapefile_header(file_words: int, bounds: tuple[float, float, float, float]) -> bytes:
    xmin, ymin, xmax, ymax = bounds
    return (
        struct.pack(">7i", 9994, 0, 0, 0, 0, 0, file_words)
        + struct.pack("<2i8d", 1000, 5, xmin, ymin, xmax, ymax, 0, 0, 0, 0)
    )


def write_shapefile(rows: list[dict]) -> tuple[int, tuple[float, float, float, float]]:
    records = []
    all_bounds = []
    for row in rows:
        geometry = json.loads(row["geo"])
        content, bounds = polygon_record(geometry)
        records.append(content)
        all_bounds.append(bounds)

    bounds = (
        min(b[0] for b in all_bounds),
        min(b[1] for b in all_bounds),
        max(b[2] for b in all_bounds),
        max(b[3] for b in all_bounds),
    )
    shp_words = (100 + sum(8 + len(content) for content in records)) // 2
    shx_words = (100 + 8 * len(records)) // 2

    shp_path = OUTPUT_DIR / f"{BASE}.shp"
    shx_path = OUTPUT_DIR / f"{BASE}.shx"
    with shp_path.open("wb") as shp, shx_path.open("wb") as shx:
        shp.write(shapefile_header(shp_words, bounds))
        shx.write(shapefile_header(shx_words, bounds))
        offset_words = 50
        for number, content in enumerate(records, start=1):
            content_words = len(content) // 2
            shp.write(struct.pack(">2i", number, content_words))
            shp.write(content)
            shx.write(struct.pack(">2i", offset_words, content_words))
            offset_words += 4 + content_words

    field_specs = [("id", 64), ("name", 254), ("sphere", 32)]
    values = [[row["id"], row["name"], row["sphere"]] for row in rows]
    lengths = [max(size, max(len(str(row[i]).encode("utf-8")) for row in values)) for i, size in enumerate([s for _, s in field_specs])]
    if any(length > 254 for length in lengths):
        raise ValueError("A DBF text field exceeds the 254-byte limit.")

    today = date.today()
    header_length = 32 + 32 * len(field_specs) + 1
    record_length = 1 + sum(lengths)
    dbf_header = bytearray(32)
    dbf_header[0] = 3
    dbf_header[1:4] = bytes((today.year % 100, today.month, today.day))
    dbf_header[4:8] = struct.pack("<I", len(rows))
    dbf_header[8:10] = struct.pack("<H", header_length)
    dbf_header[10:12] = struct.pack("<H", record_length)

    dbf_path = OUTPUT_DIR / f"{BASE}.dbf"
    with dbf_path.open("wb") as dbf:
        dbf.write(dbf_header)
        for (field_name, _), length in zip(field_specs, lengths):
            descriptor = bytearray(32)
            descriptor[:len(field_name)] = field_name.encode("ascii")
            descriptor[11] = ord("C")
            descriptor[16] = length
            dbf.write(descriptor)
        dbf.write(b"\r")
        for row in values:
            dbf.write(b" ")
            for value, length in zip(row, lengths):
                dbf.write(str(value).encode("utf-8").ljust(length, b" "))
        dbf.write(b"\x1a")

    (OUTPUT_DIR / f"{BASE}.prj").write_text(
        'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
        'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]',
        encoding="ascii",
    )
    (OUTPUT_DIR / f"{BASE}.cpg").write_text("UTF-8", encoding="ascii")
    return len(records), bounds


def main() -> None:
    rows = list(csv.DictReader(SOURCE.open(encoding="utf-8-sig", newline="")))
    if len(rows) != 30:
        raise ValueError(f"Expected 30 unit boundaries, got {len(rows)}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    count, bounds = write_shapefile(rows)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for suffix in ("shp", "shx", "dbf", "prj", "cpg"):
            archive.write(OUTPUT_DIR / f"{BASE}.{suffix}", f"{BASE}.{suffix}")
    DOWNLOADS_COPY.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ZIP_PATH, DOWNLOADS_COPY)
    print(f"Wrote {count} polygon records; bounds={bounds}; archive={ZIP_PATH.stat().st_size} bytes")


if __name__ == "__main__":
    main()
