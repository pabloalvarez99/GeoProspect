import numpy as np
from geoprospect.spectral_indices.aloh import compute_aloh
from geoprospect.spectral_indices.carbonate import compute_carbonate

def test_aloh_ratio():
    b5 = np.array([[1000.0]], dtype=np.float32)
    b6 = np.array([[500.0]], dtype=np.float32)
    np.testing.assert_allclose(compute_aloh(b5, b6), [[2.0]])

def test_aloh_zero_denominator():
    assert compute_aloh(np.array([[1000.0]]), np.array([[0.0]]))[0, 0] == 0.0

def test_carbonate_ratio():
    b13 = np.array([[800.0]], dtype=np.float32)
    b14 = np.array([[400.0]], dtype=np.float32)
    np.testing.assert_allclose(compute_carbonate(b13, b14), [[2.0]])

def test_indices_return_float32():
    assert compute_aloh(np.ones((2,2)), np.ones((2,2))).dtype == np.float32
    assert compute_carbonate(np.ones((2,2)), np.ones((2,2))).dtype == np.float32
