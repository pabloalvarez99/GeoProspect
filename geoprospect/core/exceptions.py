class GeoProspectError(Exception):
    """Base exception for GeoProspect."""


class IngestError(GeoProspectError):
    """Raised when data ingestion fails."""


class PreprocessError(GeoProspectError):
    """Raised during preprocessing."""


class IndexCalculationError(GeoProspectError):
    """Raised during spectral index calculation."""


class StructuralAnalysisError(GeoProspectError):
    """Raised during structural analysis."""


class ProspectivityError(GeoProspectError):
    """Raised during prospectivity modeling."""


class ExportError(GeoProspectError):
    """Raised during export."""


class ReportError(GeoProspectError):
    """Raised during report generation."""
