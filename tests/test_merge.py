import datetime

import numpy as np
import pytest
from spacepy import pycdf

from cdfwriter import CDFWriter


START = datetime.datetime(2025, 1, 1)


def write_cdf(path, seconds, signal, pitch=None, fill=None, include_signal=True,
              pitch_type=pycdf.const.CDF_REAL8, calibration=None, energy=None):
    writer = CDFWriter("test", str(path))
    writer.set_file_naming_convention("%Y%m%d")
    writer.set_merge_if_exists(True)
    writer.add_variable("epoch", pycdf.const.CDF_TIME_TT2000)
    writer.add_variable_data(
        "epoch", [START + datetime.timedelta(seconds=s) for s in seconds], True
    )
    if include_signal:
        writer.add_variable("signal", pycdf.const.CDF_REAL8)
        writer.add_variable_data("signal", signal, True)
    if pitch is not None:
        writer.add_variable("pitch", pitch_type, [2])
        if fill is not None:
            writer.add_variable_attribute("FILLVAL", "pitch", fill)
        writer.add_variable_data("pitch", pitch, True)
    if calibration is not None:
        writer.add_variable("calibration", pycdf.const.CDF_REAL8, variance=False)
        if calibration != "missing":
            writer.add_variable_data("calibration", calibration, True)
    if energy is not None:
        writer.add_constant("energy", pycdf.const.CDF_REAL8, [2])
        writer.add_constant_data("energy", energy)
    writer.close()


def test_new_variable_fills_only_surviving_legacy_records(tmp_path):
    write_cdf(tmp_path, [0, 2, 4], [10, 12, 14])
    write_cdf(
        tmp_path, [1, 2, 3], [21, 22, 23],
        [[101, 102], [201, 202], [301, 302]], fill=-999.0,
    )
    with pycdf.CDF(str(tmp_path / "test_20250101_v0.0.0.cdf")) as cdf:
        assert list(cdf["epoch"][...]) == [
            START + datetime.timedelta(seconds=s) for s in range(5)
        ]
        np.testing.assert_array_equal(cdf["signal"][...], [10, 21, 22, 23, 14])
        np.testing.assert_array_equal(
            cdf["pitch"][...],
            [[-999, -999], [101, 102], [201, 202], [301, 302], [-999, -999]],
        )


def test_new_variable_needs_no_fill_when_new_records_replace_all_old(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    write_cdf(tmp_path, [0, 1], [3, 4], [[5, 6], [7, 8]])
    with pycdf.CDF(str(tmp_path / "test_20250101_v0.0.0.cdf")) as cdf:
        np.testing.assert_array_equal(cdf["signal"][...], [3, 4])
        np.testing.assert_array_equal(cdf["pitch"][...], [[5, 6], [7, 8]])


def test_missing_fill_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="without FILLVAL: pitch"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6], [7, 8]])
    assert path.read_bytes() == original


def test_existing_variable_not_in_new_schema_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="existing variables are not defined.*signal"):
        write_cdf(tmp_path, [1, 2], None, [[5, 6], [7, 8]], -999, False)
    assert path.read_bytes() == original


def test_mismatched_new_record_count_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="New record count.*pitch"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6]], -999)
    assert path.read_bytes() == original


def test_duplicate_new_records_keep_last_and_resize(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    write_cdf(tmp_path, [1, 1, 1], [3, 4, 5], [[6, 7], [8, 9], [10, 11]], -999)
    with pycdf.CDF(str(tmp_path / "test_20250101_v0.0.0.cdf")) as cdf:
        assert list(cdf["epoch"][...]) == [START, START + datetime.timedelta(seconds=1)]
        np.testing.assert_array_equal(cdf["signal"][...], [1, 5])
        np.testing.assert_array_equal(cdf["pitch"][...], [[-999, -999], [10, 11]])


def test_incompatible_variable_type_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2], [[5, 6], [7, 8]])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="incompatible variable definitions: pitch"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6], [7, 8]],
                  pitch_type=pycdf.const.CDF_INT4)
    assert path.read_bytes() == original


def test_unrepresentable_fill_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="Invalid FILLVAL.*pitch"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6], [7, 8]], -1,
                  pitch_type=pycdf.const.CDF_UINT1)
    assert path.read_bytes() == original


def test_mismatched_legacy_record_count_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2])
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    with pycdf.CDF(str(path)) as cdf:
        cdf.readonly(False)
        cdf["signal"] = [1]
    original = path.read_bytes()
    with pytest.raises(ValueError, match="Existing record count.*signal"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6], [7, 8]], -999)
    assert path.read_bytes() == original


def test_missing_static_data_preserves_original_file(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2], calibration=42.0)
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="without new data: calibration"):
        write_cdf(tmp_path, [1, 2], [3, 4], [[5, 6], [7, 8]], -999,
                  calibration="missing")
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "old_value,new_value,name",
    [({"energy": [10, 20]}, {"energy": [10, 30]}, "energy"),
     ({"calibration": 42}, {"calibration": 43}, "calibration")],
)
def test_changed_static_data_rejected_when_old_records_remain(
        tmp_path, old_value, new_value, name):
    write_cdf(tmp_path, [0, 1], [1, 2], **old_value)
    path = tmp_path / "test_20250101_v0.0.0.cdf"
    original = path.read_bytes()
    with pytest.raises(ValueError, match="non-record-varying.*" + name):
        write_cdf(tmp_path, [1, 2], [3, 4], **new_value)
    assert path.read_bytes() == original


def test_unchanged_static_data_allows_retained_old_records(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2], energy=[10, 20], calibration=float("nan"))
    write_cdf(tmp_path, [1, 2], [3, 4], energy=[10, 20], calibration=float("nan"))
    with pycdf.CDF(str(tmp_path / "test_20250101_v0.0.0.cdf")) as cdf:
        np.testing.assert_array_equal(cdf["signal"][...], [1, 3, 4])
        np.testing.assert_array_equal(cdf["energy"][...], [10, 20])
        assert np.isnan(cdf["calibration"][...])


def test_changed_static_data_allowed_when_all_old_records_replaced(tmp_path):
    write_cdf(tmp_path, [0, 1], [1, 2], energy=[10, 20])
    write_cdf(tmp_path, [0, 1, 2], [3, 4, 5], energy=[10, 30])
    with pycdf.CDF(str(tmp_path / "test_20250101_v0.0.0.cdf")) as cdf:
        np.testing.assert_array_equal(cdf["signal"][...], [3, 4, 5])
        np.testing.assert_array_equal(cdf["energy"][...], [10, 30])
