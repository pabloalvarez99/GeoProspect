from abc import ABC, abstractmethod
import numpy as np


class BaseIndex(ABC):
    """Abstract base for spectral index calculators."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def compute(self, **bands: np.ndarray) -> np.ndarray: ...
