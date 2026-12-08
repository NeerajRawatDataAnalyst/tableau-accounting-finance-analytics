"""Generator determinism and sample-data contract."""
import hashlib
from pathlib import Path

import generate_data

SAMPLE = Path(__file__).resolve().parents[2] / "sample-data"


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_generator_is_deterministic_and_matches_committed_data(tmp_path):
    generate_data.generate(tmp_path)
    for f in sorted(SAMPLE.glob("*.csv")) + [SAMPLE / "planted_signals.json"]:
        assert _digest(f) == _digest(tmp_path / f.name), f.name


def test_sample_files_under_5mb():
    assert all(f.stat().st_size < 5 * 1024 * 1024 for f in SAMPLE.iterdir())


def test_row_counts(con):
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("dim_customer", "dim_vendor", "dim_cost_center", "fact_ar_invoice", "fact_ap_bill")}
    assert counts["dim_customer"] == 120 and counts["dim_cost_center"] == 12
    assert counts["fact_ar_invoice"] > 5000 and counts["fact_ap_bill"] > 2500
