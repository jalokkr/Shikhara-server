import sqlite3
from pathlib import Path

from scripts.build_region_mbtiles import build_mbtiles, make_solid_png


def test_build_mbtiles_placeholder_archive(tmp_path: Path) -> None:
    out = tmp_path / "sample-valley.mbtiles"
    count = build_mbtiles(
        output_path=out,
        name="Triund Sample Valley",
        bbox=(76.28, 32.22, 76.38, 32.28),
        min_zoom=10,
        max_zoom=12,
    )
    assert out.exists()
    assert count > 0

    conn = sqlite3.connect(str(out))
    try:
        meta = dict(conn.execute("SELECT name, value FROM metadata").fetchall())
        assert meta["format"] == "png"
        assert meta["name"] == "Triund Sample Valley"
        assert meta["minzoom"] == "10"
        assert meta["maxzoom"] == "12"
        row_count = conn.execute("SELECT COUNT(*) FROM tiles").fetchone()[0]
        assert row_count == count
        sample_blob = conn.execute("SELECT tile_data FROM tiles LIMIT 1").fetchone()[0]
        assert sample_blob[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        conn.close()


def test_build_mbtiles_from_local_tiles_dir(tmp_path: Path) -> None:
    tiles_dir = tmp_path / "tiles"
    tile_file = tiles_dir / "10" / "729" / "414.png"
    tile_file.parent.mkdir(parents=True, exist_ok=True)
    png = make_solid_png(16, 16, (10, 120, 100))
    tile_file.write_bytes(png)

    out = tmp_path / "custom.mbtiles"
    count = build_mbtiles(
        output_path=out,
        name="Custom Local Pack",
        bbox=(76.28, 32.22, 76.38, 32.28),
        min_zoom=10,
        max_zoom=10,
        tiles_dir=tiles_dir,
    )
    assert count == 1
