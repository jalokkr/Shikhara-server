"""Build a valid SQLite MBTiles archive for a trail region.

Supports either:
  1. Importing local XYZ PNG tiles from a directory: <dir>/<z>/<x>/<y>.png
  2. Generating a lightweight offline placeholder grid MBTiles archive (zero external scraping)
     for dev/emulator testing.

NOTE: Do NOT bulk-scrape tile.openstreetmap.org! Respect OSM's tile usage policy.
Use an authorized tile provider, OpenFreeMap, Protomaps, or your own rendered tiles.
"""

from __future__ import annotations

import argparse
import math
import sqlite3
import struct
import zlib
from pathlib import Path


def deg2num(lat_deg: float, lon_deg: float, zoom: int) -> tuple[int, int]:
    lat_rad = math.radians(lat_deg)
    n = 1 << zoom
    xtile = int((lon_deg + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, xtile)), max(0, min(n - 1, ytile))


def xyz_to_tms_y(y_xyz: int, zoom: int) -> int:
    return (1 << zoom) - 1 - y_xyz


def make_solid_png(width: int = 256, height: int = 256, rgb: tuple[int, int, int] = (226, 232, 240)) -> bytes:
    """Create a tiny valid RGB PNG using Python stdlib only (no Pillow needed)."""
    r, g, b = rgb
    raw = b"".join(b"\x00" + bytes([r, g, b]) * width for _ in range(height))

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=9))
        + chunk(b"IEND", b"")
    )


def init_mbtiles_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS metadata (
            name TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS tiles (
            zoom_level INTEGER NOT NULL,
            tile_column INTEGER NOT NULL,
            tile_row INTEGER NOT NULL,
            tile_data BLOB NOT NULL,
            PRIMARY KEY (zoom_level, tile_column, tile_row)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS tile_index
            ON tiles (zoom_level, tile_column, tile_row);
        """
    )


def build_mbtiles(
    output_path: Path,
    name: str,
    bbox: tuple[float, float, float, float],
    min_zoom: int,
    max_zoom: int,
    tiles_dir: Path | None = None,
    description: str = "Shikhara offline region tile pack",
) -> int:
    min_lon, min_lat, max_lon, max_lat = bbox
    if min_lon >= max_lon or min_lat >= max_lat:
        raise ValueError("Invalid bbox: min values must be less than max values")
    if min_zoom < 0 or max_zoom < min_zoom:
        raise ValueError("Invalid zoom range")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    placeholder = make_solid_png()
    center_lon = (min_lon + max_lon) / 2.0
    center_lat = (min_lat + max_lat) / 2.0
    inserted = 0

    conn = sqlite3.connect(str(output_path))
    try:
        init_mbtiles_schema(conn)
        metadata = {
            "name": name,
            "type": "baselayer",
            "version": "1.0.0",
            "description": description,
            "format": "png",
            "bounds": f"{min_lon},{min_lat},{max_lon},{max_lat}",
            "center": f"{center_lon:.5f},{center_lat:.5f},{min_zoom}",
            "minzoom": str(min_zoom),
            "maxzoom": str(max_zoom),
        }
        conn.executemany(
            "INSERT OR REPLACE INTO metadata (name, value) VALUES (?, ?)",
            list(metadata.items()),
        )

        for z in range(min_zoom, max_zoom + 1):
            x0, y1 = deg2num(min_lat, min_lon, z)
            x1, y0 = deg2num(max_lat, max_lon, z)
            for x in range(min(x0, x1), max(x0, x1) + 1):
                for y_xyz in range(min(y0, y1), max(y0, y1) + 1):
                    if tiles_dir is not None:
                        tile_path = tiles_dir / str(z) / str(x) / f"{y_xyz}.png"
                        if not tile_path.exists():
                            continue
                        data = tile_path.read_bytes()
                    else:
                        data = placeholder
                    conn.execute(
                        "INSERT OR REPLACE INTO tiles (zoom_level, tile_column, tile_row, tile_data) VALUES (?, ?, ?, ?)",
                        (z, x, xyz_to_tms_y(y_xyz, z), data),
                    )
                    inserted += 1
        conn.commit()
    finally:
        conn.close()
    return inserted


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build an MBTiles archive for a Shikhara region.")
    parser.add_argument("--name", required=True, help="Region display name")
    parser.add_argument("--bbox", required=True, help="min_lon,min_lat,max_lon,max_lat")
    parser.add_argument("--min-zoom", type=int, default=10)
    parser.add_argument("--max-zoom", type=int, default=13)
    parser.add_argument("--tiles-dir", type=Path, default=None, help="Local XYZ PNG directory (<z>/<x>/<y>.png)")
    parser.add_argument("--output", type=Path, required=True, help="Output .mbtiles path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    parts = [float(p.strip()) for p in args.bbox.split(",")]
    if len(parts) != 4:
        raise SystemExit("Error: --bbox must be min_lon,min_lat,max_lon,max_lat")
    count = build_mbtiles(
        output_path=args.output,
        name=args.name,
        bbox=(parts[0], parts[1], parts[2], parts[3]),
        min_zoom=args.min_zoom,
        max_zoom=args.max_zoom,
        tiles_dir=args.tiles_dir,
    )
    print(f"Built {args.output} with {count} tile(s).")


if __name__ == "__main__":
    main()
