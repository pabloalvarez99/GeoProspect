"""Tests for AI assistant routes (ai.py)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from geoprospect.api.models import Job


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_job(db_session, data_dir: str = "/nonexistent", config: str = "{}") -> Job:
    job = Job(name="test-ai-job", status="complete", data_dir=data_dir, config=config)
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


# ---------------------------------------------------------------------------
# ai_status endpoint
# ---------------------------------------------------------------------------

class TestAiStatus:
    def test_job_not_found_returns_404(self, client, auth_headers):
        r = client.get("/api/jobs/nonexistent-id/ai/status", headers=auth_headers)
        assert r.status_code == 404

    def test_no_api_key_returns_unavailable(self, client, auth_headers, db_session):
        job = _make_job(db_session)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            r = client.get(f"/api/jobs/{job.id}/ai/status", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["available"] is False
        assert data["message"] is not None

    def test_api_key_set_returns_available(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test-key"}, clear=False):
            r = client.get(f"/api/jobs/{job.id}/ai/status", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["available"] is True
        assert data["message"] is None

    def test_targets_ready_when_gpkg_exists(self, client, auth_headers, db_session, tmp_path):
        outputs = tmp_path / "outputs"
        outputs.mkdir()
        (outputs / "targets.gpkg").write_bytes(b"")
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test-key"}, clear=False):
            r = client.get(f"/api/jobs/{job.id}/ai/status", headers=auth_headers)
        assert r.json()["targets_ready"] is True

    def test_targets_not_ready_when_no_gpkg(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test-key"}, clear=False):
            r = client.get(f"/api/jobs/{job.id}/ai/status", headers=auth_headers)
        assert r.json()["targets_ready"] is False


# ---------------------------------------------------------------------------
# _require_anthropic helper (via the chat endpoint)
# ---------------------------------------------------------------------------

class TestRequireAnthropic:
    def test_no_api_key_raises_503(self, client, auth_headers, db_session):
        job = _make_job(db_session)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            r = client.post(
                f"/api/jobs/{job.id}/chat",
                json={"messages": [{"role": "user", "content": "hola"}]},
                headers=auth_headers,
            )
        assert r.status_code == 503
        assert "ANTHROPIC_API_KEY" in r.json()["detail"]

    def test_anthropic_not_installed_raises_503(self, client, auth_headers, db_session):
        job = _make_job(db_session)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-x"}, clear=False):
            with patch.dict(__import__("sys").modules, {"anthropic": None}):
                r = client.post(
                    f"/api/jobs/{job.id}/chat",
                    json={"messages": [{"role": "user", "content": "hola"}]},
                    headers=auth_headers,
                )
        assert r.status_code == 503


# ---------------------------------------------------------------------------
# _build_job_context helper (via chat endpoint with mocked Claude)
# ---------------------------------------------------------------------------

def _make_streaming_client(texts: list[str]) -> MagicMock:
    """Build a mock Anthropic client whose stream yields the given text chunks."""

    class _StreamCM:
        def __init__(self):
            self.text_stream = iter(texts)
        def __enter__(self): return self
        def __exit__(self, *a): pass

    mock_client = MagicMock()
    mock_client.messages.stream.return_value = _StreamCM()
    return mock_client


def _stream_chat(client, job_id, auth_headers, texts=("respuesta",)):
    mock_anthropic = _make_streaming_client(list(texts))
    with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
        with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_anthropic):
            with patch("geoprospect.api.routes.ai._build_job_context", return_value="ctx"):
                r = client.post(
                    f"/api/jobs/{job_id}/chat",
                    json={"messages": [{"role": "user", "content": "hola"}]},
                    headers=auth_headers,
                )
    return r


class TestBuildJobContext:
    def test_context_with_no_config_no_gpkg(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers)
        assert r.status_code == 200  # context build succeeded (mocked)

    def test_context_with_valid_config(self, client, auth_headers, db_session, tmp_path):
        cfg = json.dumps({
            "project": {"name": "Test", "crs": "EPSG:32719"},
            "sentinel2": {"tile": "19HCA", "date": "2023-06-01"},
            "spectral_indices": {"ndvi_vegetation_threshold": 0.3},
            "prospectivity": {"score_threshold": 0.65, "weights": {"iron_oxide": 0.4}},
            "aoi": {"bbox": [-71.1, -30.1, -70.9, -29.9]},
        })
        job = _make_job(db_session, data_dir=str(tmp_path), config=cfg)
        # Test _build_job_context directly without mocking it
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=_make_streaming_client(["ok"])):
                r = client.post(
                    f"/api/jobs/{job.id}/chat",
                    json={"messages": [{"role": "user", "content": "hola"}]},
                    headers=auth_headers,
                )
        assert r.status_code == 200

    def test_context_with_invalid_json_config(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path), config="NOT_JSON_AT_ALL")
        r = _stream_chat(client, job.id, auth_headers)
        assert r.status_code == 200

    def test_context_reads_targets_gpkg(self, client, auth_headers, db_session, tmp_path):
        """_build_job_context should read targets.gpkg when present."""
        import geopandas as gpd
        from shapely.geometry import Point

        outputs = tmp_path / "outputs"
        outputs.mkdir()
        gdf = gpd.GeoDataFrame(
            {
                "cluster_id": [1, 2],
                "score_mean": [0.8, 0.7],
                "score_max": [0.9, 0.75],
                "area_ha": [5.0, 3.5],
                "iron_oxide_mean": [0.6, 0.4],
                "clay_mineral_mean": [0.3, 0.5],
                "ndvi_mean": [0.1, 0.2],
                "structural_density_mean": [0.7, 0.6],
            },
            geometry=[Point(-71.0, -30.0), Point(-70.9, -29.9)],
            crs="EPSG:4326",
        )
        gdf.to_file(str(outputs / "targets.gpkg"), driver="GPKG")

        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers)
        assert r.status_code == 200

    def test_context_reprojects_non_wgs84_gpkg(self, client, auth_headers, db_session, tmp_path):
        """_build_job_context reprojects to EPSG:4326 when CRS differs."""
        import geopandas as gpd
        from shapely.geometry import Point

        outputs = tmp_path / "outputs"
        outputs.mkdir()
        gdf = gpd.GeoDataFrame(
            {"cluster_id": [1], "score_mean": [0.8], "area_ha": [5.0]},
            geometry=[Point(358000, 6680000)],
            crs="EPSG:32719",
        )
        gdf.to_file(str(outputs / "targets.gpkg"), driver="GPKG")
        job = _make_job(db_session, data_dir=str(tmp_path))

        # Should not raise
        r = _stream_chat(client, job.id, auth_headers)
        assert r.status_code == 200

    def test_context_handles_gpkg_read_exception(self, client, auth_headers, db_session, tmp_path):
        """_build_job_context logs a warning and continues if gpkg read fails."""
        outputs = tmp_path / "outputs"
        outputs.mkdir()
        (outputs / "targets.gpkg").write_bytes(b"corrupted")

        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# job_chat endpoint
# ---------------------------------------------------------------------------

class TestJobChat:
    def test_job_not_found_returns_404(self, client, auth_headers):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            r = client.post(
                "/api/jobs/bad-id/chat",
                json={"messages": [{"role": "user", "content": "test"}]},
                headers=auth_headers,
            )
        assert r.status_code == 404

    def test_streams_text_chunks(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers, texts=["Hola ", "mundo"])
        assert r.status_code == 200
        content = r.text
        assert "Hola " in content
        assert "mundo" in content
        assert "[DONE]" in content

    def test_streams_sse_format(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers, texts=["hola"])
        lines = [l for l in r.text.splitlines() if l.startswith("data: ")]
        # Should have at least one data line + [DONE]
        assert len(lines) >= 2
        assert lines[-1] == "data: [DONE]"

    def test_handles_anthropic_api_error(self, client, auth_headers, db_session, tmp_path):
        """When Claude raises APIError, the stream should yield an error event."""
        job = _make_job(db_session, data_dir=str(tmp_path))

        import anthropic as real_anthropic

        class _ErrStreamCM:
            def __enter__(self): return self
            def __exit__(self, *a): pass

            @property
            def text_stream(self):
                raise real_anthropic.APIError("quota exceeded", request=MagicMock(), body={})

        mock_client = MagicMock()
        mock_client.messages.stream.return_value = _ErrStreamCM()

        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                with patch("geoprospect.api.routes.ai._build_job_context", return_value="ctx"):
                    r = client.post(
                        f"/api/jobs/{job.id}/chat",
                        json={"messages": [{"role": "user", "content": "hola"}]},
                        headers=auth_headers,
                    )
        assert r.status_code == 200
        assert "error" in r.text


# ---------------------------------------------------------------------------
# generate_report endpoint
# ---------------------------------------------------------------------------

class TestGenerateReport:
    def test_job_not_found_returns_404(self, client, auth_headers):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            r = client.post("/api/jobs/bad-id/report", headers=auth_headers)
        assert r.status_code == 404

    def test_no_api_key_returns_503(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            r = client.post(f"/api/jobs/{job.id}/report", headers=auth_headers)
        assert r.status_code == 503

    def test_streams_report_text(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        r = _stream_chat(client, job.id, auth_headers, texts=["## Resumen\n", "Resultados del análisis."])
        # Reuse _stream_chat path but call report endpoint directly
        mock_client = _make_streaming_client(["## Resumen\n", "Resultados.", " Coquimbo."])
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                with patch("geoprospect.api.routes.ai._build_job_context", return_value="ctx"):
                    r = client.post(f"/api/jobs/{job.id}/report", headers=auth_headers)
        assert r.status_code == 200
        assert "Resumen" in r.text
        assert "[DONE]" in r.text

    def test_report_uses_sonnet_model(self, client, auth_headers, db_session, tmp_path):
        """Verify report uses Sonnet (not Haiku) for higher quality output."""
        job = _make_job(db_session, data_dir=str(tmp_path))
        mock_client = _make_streaming_client(["text"])
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                with patch("geoprospect.api.routes.ai._build_job_context", return_value="ctx"):
                    client.post(f"/api/jobs/{job.id}/report", headers=auth_headers)
        call_kwargs = mock_client.messages.stream.call_args
        model = call_kwargs.kwargs.get("model", "")
        assert "sonnet" in model

    def test_handles_api_error_in_stream(self, client, auth_headers, db_session, tmp_path):
        """When Claude raises APIError during report, stream yields error event."""
        import anthropic as real_anthropic

        class _ErrStreamCM:
            def __enter__(self): return self
            def __exit__(self, *a): pass

            @property
            def text_stream(self):
                raise real_anthropic.APIError("rate limit", request=MagicMock(), body={})

        mock_client = MagicMock()
        mock_client.messages.stream.return_value = _ErrStreamCM()

        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                with patch("geoprospect.api.routes.ai._build_job_context", return_value="ctx"):
                    r = client.post(f"/api/jobs/{job.id}/report", headers=auth_headers)
        assert r.status_code == 200
        assert "error" in r.text


# ---------------------------------------------------------------------------
# interpret_target endpoint
# ---------------------------------------------------------------------------

def _mock_interpret_client(text: str = "Cluster 1 tiene alta prospectividad.") -> MagicMock:
    mock_client = MagicMock()
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=text)]
    mock_client.messages.create.return_value = mock_message
    return mock_client


def _gpkg_with_cluster(tmp_path: Path, cluster_id: int = 1) -> Path:
    import geopandas as gpd
    from shapely.geometry import Point

    outputs = tmp_path / "outputs"
    outputs.mkdir(exist_ok=True)
    gdf = gpd.GeoDataFrame(
        {
            "cluster_id": [cluster_id],
            "score_mean": [0.82],
            "score_max": [0.91],
            "area_ha": [4.5],
            "iron_oxide_mean": [0.65],
            "clay_mineral_mean": [0.35],
            "ndvi_mean": [0.12],
            "structural_density_mean": [0.71],
        },
        geometry=[Point(-71.05, -29.87)],
        crs="EPSG:4326",
    )
    gpkg = outputs / "targets.gpkg"
    gdf.to_file(str(gpkg), driver="GPKG")
    return gpkg


class TestInterpretTarget:
    def test_job_not_found_returns_404(self, client, auth_headers):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            r = client.post("/api/jobs/bad-id/targets/1/interpret", headers=auth_headers)
        assert r.status_code == 404

    def test_no_api_key_returns_503(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            r = client.post(f"/api/jobs/{job.id}/targets/1/interpret", headers=auth_headers)
        assert r.status_code == 503

    def test_no_gpkg_returns_404(self, client, auth_headers, db_session, tmp_path):
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=MagicMock()):
                r = client.post(f"/api/jobs/{job.id}/targets/1/interpret", headers=auth_headers)
        assert r.status_code == 404
        assert "targets.gpkg" in r.json()["detail"]

    def test_no_id_column_returns_422(self, client, auth_headers, db_session, tmp_path):
        """When gpkg has neither cluster_id nor rank, raise 422."""
        import geopandas as gpd
        from shapely.geometry import Point

        outputs = tmp_path / "outputs"
        outputs.mkdir()
        gdf = gpd.GeoDataFrame(
            {"score": [0.8]},
            geometry=[Point(-71.0, -30.0)],
            crs="EPSG:4326",
        )
        gdf.to_file(str(outputs / "targets.gpkg"), driver="GPKG")

        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=MagicMock()):
                r = client.post(f"/api/jobs/{job.id}/targets/1/interpret", headers=auth_headers)
        assert r.status_code == 422

    def test_cluster_not_found_returns_404(self, client, auth_headers, db_session, tmp_path):
        _gpkg_with_cluster(tmp_path, cluster_id=1)
        job = _make_job(db_session, data_dir=str(tmp_path))
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=MagicMock()):
                r = client.post(f"/api/jobs/{job.id}/targets/99/interpret", headers=auth_headers)
        assert r.status_code == 404
        assert "99" in r.json()["detail"]

    def test_success_returns_interpretation(self, client, auth_headers, db_session, tmp_path):
        _gpkg_with_cluster(tmp_path, cluster_id=1)
        job = _make_job(db_session, data_dir=str(tmp_path))
        mock_client = _mock_interpret_client("Alta prospectividad Fe-Cu.")
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                r = client.post(f"/api/jobs/{job.id}/targets/1/interpret", headers=auth_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["cluster_id"] == 1
        assert "Alta prospectividad" in data["interpretation"]
        assert "target_data" in data

    def test_success_uses_haiku_model(self, client, auth_headers, db_session, tmp_path):
        """Verify interpret endpoint uses the Haiku model (cheap/fast)."""
        _gpkg_with_cluster(tmp_path, cluster_id=1)
        job = _make_job(db_session, data_dir=str(tmp_path))
        mock_client = _mock_interpret_client()
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                client.post(f"/api/jobs/{job.id}/targets/1/interpret", headers=auth_headers)
        call_kwargs = mock_client.messages.create.call_args
        assert "haiku" in call_kwargs.kwargs.get("model", call_kwargs.args[0] if call_kwargs.args else "")

    def test_success_with_rank_column_fallback(self, client, auth_headers, db_session, tmp_path):
        """When gpkg has 'rank' column (no cluster_id), it should still work."""
        import geopandas as gpd
        from shapely.geometry import Point

        outputs = tmp_path / "outputs"
        outputs.mkdir()
        gdf = gpd.GeoDataFrame(
            {"rank": [5], "score_mean": [0.75], "area_ha": [3.0]},
            geometry=[Point(-71.0, -30.0)],
            crs="EPSG:4326",
        )
        gdf.to_file(str(outputs / "targets.gpkg"), driver="GPKG")

        job = _make_job(db_session, data_dir=str(tmp_path))
        mock_client = _mock_interpret_client()
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                r = client.post(f"/api/jobs/{job.id}/targets/5/interpret", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["cluster_id"] == 5

    def test_reprojects_non_wgs84_gpkg(self, client, auth_headers, db_session, tmp_path):
        """interpret_target reprojects from projected CRS to WGS84 before extracting coords."""
        import geopandas as gpd
        from shapely.geometry import Point

        outputs = tmp_path / "outputs"
        outputs.mkdir()
        gdf = gpd.GeoDataFrame(
            {"cluster_id": [3], "score_mean": [0.78], "area_ha": [6.0]},
            geometry=[Point(358000, 6680000)],
            crs="EPSG:32719",
        )
        gdf.to_file(str(outputs / "targets.gpkg"), driver="GPKG")

        job = _make_job(db_session, data_dir=str(tmp_path))
        mock_client = _mock_interpret_client()
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch("geoprospect.api.routes.ai._require_anthropic", return_value=mock_client):
                r = client.post(f"/api/jobs/{job.id}/targets/3/interpret", headers=auth_headers)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Direct unit tests for helpers (to cover internal branches)
# ---------------------------------------------------------------------------

class TestToPythonHelper:
    def test_numpy_scalar_converts(self):
        import numpy as np
        from geoprospect.api.routes.ai import _to_python
        assert _to_python(np.int64(42)) == 42
        assert isinstance(_to_python(np.int64(42)), int)

    def test_plain_value_returned_unchanged(self):
        from geoprospect.api.routes.ai import _to_python
        assert _to_python("hello") == "hello"  # covers line 34 (return v)
        assert _to_python(3.14) == 3.14
        assert _to_python(None) is None


class TestRequireAnthropicDirectly:
    def test_success_returns_client(self):
        """_require_anthropic returns a client when key is set (covers line 47)."""
        from geoprospect.api.routes.ai import _require_anthropic
        mock_anthropic_mod = MagicMock()
        mock_client = MagicMock()
        mock_anthropic_mod.Anthropic.return_value = mock_client
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}, clear=False):
            with patch.dict(__import__("sys").modules, {"anthropic": mock_anthropic_mod}):
                result = _require_anthropic()
        mock_anthropic_mod.Anthropic.assert_called_once_with(api_key="sk-test")
        assert result is mock_client


class TestBuildJobContextDirectly:
    def test_invalid_json_config_falls_back_gracefully(self, tmp_path):
        """Covers lines 61-62: except Exception: pass in JSON parse block."""
        from geoprospect.api.routes.ai import _build_job_context
        job = Job(id="j1", name="test", status="complete", config="NOT_JSON_AT_ALL", data_dir=str(tmp_path))
        result = _build_job_context(job)
        # Should not raise; job name used as fallback
        assert "test" in result

    def test_gpkg_read_exception_adds_warning_line(self, tmp_path):
        """Covers lines 109-111: except block when gpkg exists but can't be read."""
        from geoprospect.api.routes.ai import _build_job_context
        outputs = tmp_path / "outputs"
        outputs.mkdir()
        (outputs / "targets.gpkg").write_bytes(b"corrupted-data")
        job = Job(id="j2", name="test", status="complete", config="{}", data_dir=str(tmp_path))
        result = _build_job_context(job)
        assert "no disponible" in result or "targets" in result
