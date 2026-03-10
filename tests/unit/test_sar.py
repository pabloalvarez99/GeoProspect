import numpy as np
from geoprospect.structural_analysis.sar_structural import compute_sar_ratio

def test_sar_ratio_basic():
    vv = np.array([[100.0, 200.0]], dtype=np.float32)
    vh = np.array([[50.0, 100.0]], dtype=np.float32)
    np.testing.assert_allclose(compute_sar_ratio(vv, vh), [[2.0, 2.0]])

def test_sar_ratio_zero_vh():
    result = compute_sar_ratio(np.array([[100.0]]), np.array([[0.0]]))
    assert result[0, 0] == 0.0

def test_sar_ratio_clipped_at_10():
    vv = np.array([[1000.0]], dtype=np.float32)
    vh = np.array([[1.0]], dtype=np.float32)
    assert compute_sar_ratio(vv, vh)[0, 0] == 10.0

def test_sar_ratio_returns_float32():
    result = compute_sar_ratio(np.ones((2,2)), np.ones((2,2)))
    assert result.dtype == np.float32
