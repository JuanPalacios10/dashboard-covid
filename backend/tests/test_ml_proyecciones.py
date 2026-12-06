"""Pruebas del servicio y endpoint de predicción ML (Random Forest)."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_current_user
from app.main import app
from app.services.dashboard import DepartamentoNotFoundError
from app.services.kpis import KpiService
from app.services.ml_projections import (
    MLProyeccionService,
    clear_ml_projection_cache,
    get_ml_proyeccion_service,
)
from app.services.projections import (
    ProyeccionNotFoundError,
    ProyeccionValidationError,
)

client = TestClient(app)


class FakeDashboardRepository:
    def __init__(self, documents: dict[str, dict[str, Any]]) -> None:
        self.documents = documents

    def get(self, doc_id: str) -> dict[str, Any] | None:
        return self.documents.get(doc_id)


class FakeKpiRepository:
    def get(self, doc_id: str) -> dict[str, Any] | None:
        return None


def _synthetic_daily_series(
    start: date,
    days: int,
    *,
    scale: float = 1.0,
) -> tuple[list[str], list[int]]:
    fechas: list[str] = []
    valores: list[int] = []
    for i in range(days):
        current = start + timedelta(days=i)
        fechas.append(current.isoformat())
        wave = 120.0 + 90.0 * math.sin(2.0 * math.pi * i / 45.0)
        weekly = 1.15 if current.weekday() in (1, 2, 3) else 0.85
        valores.append(max(0, round(wave * weekly * scale)))
    return fechas, valores


def _documents(
    *,
    days_2021: int = 180,
    include_series: bool = True,
    zero_series: bool = False,
) -> dict[str, dict[str, Any]]:
    start_2021 = date(2021, 1, 1)
    fechas_2021, vals_2021 = _synthetic_daily_series(start_2021, days_2021)
    if zero_series:
        vals_2021 = [0] * days_2021

    cutoff = start_2021 + timedelta(days=days_2021 - 1)
    base_fechas = fechas_2021[-min(56, days_2021) :]
    base_vals = vals_2021[-min(56, days_2021) :]
    avg_7d = sum(base_vals[-7:]) / min(7, len(base_vals))

    posterior_fechas, posterior_vals = _synthetic_daily_series(
        cutoff + timedelta(days=1), 15
    )

    docs: dict[str, dict[str, Any]] = {
        "proyeccion:nacional:2021": {
            "_id": "proyeccion:nacional:2021",
            "tipo": "nacional",
            "periodo": "anual",
            "anio": 2021,
            "fecha_corte": datetime(cutoff.year, cutoff.month, cutoff.day, tzinfo=UTC),
            "departamento": None,
            "calidad": {
                "nivel": "alta",
                "dias_base": len(base_fechas),
                "dias_con_datos": len(base_fechas) if not zero_series else 0,
                "mensaje": f"Base de {len(base_fechas)} días.",
            },
            "base": {
                "fechas": base_fechas,
                "casos_diarios": base_vals,
                "activos_diarios": [v * 5 for v in base_vals],
                "activos_al_corte": base_vals[-1] * 5,
                "promedio_7d_actual": round(avg_7d, 2),
                "max_7d_periodo": float(max(base_vals) if base_vals else 0),
                "r_estimado": 1.12,
            },
            "observado_posterior": {
                "fechas": posterior_fechas,
                "casos_diarios": posterior_vals,
            },
        },
        "proyeccion:departamento:05:2021": {
            "_id": "proyeccion:departamento:05:2021",
            "tipo": "departamento",
            "periodo": "anual",
            "anio": 2021,
            "fecha_corte": datetime(cutoff.year, cutoff.month, cutoff.day, tzinfo=UTC),
            "departamento": {"codigo": "05", "nombre": "ANTIOQUIA"},
            "calidad": {
                "nivel": "alta",
                "dias_base": len(base_fechas),
                "dias_con_datos": len(base_fechas) if not zero_series else 0,
                "mensaje": f"Base de {len(base_fechas)} días.",
            },
            "base": {
                "fechas": base_fechas,
                "casos_diarios": [max(0, v // 4) for v in base_vals],
                "activos_diarios": [v for v in base_vals],
                "activos_al_corte": base_vals[-1],
                "promedio_7d_actual": round(avg_7d / 4, 2),
                "max_7d_periodo": float(max(base_vals) // 4 if base_vals else 0),
                "r_estimado": 1.05,
            },
            "observado_posterior": None,
        },
        "territorios:2021": {
            "_id": "territorios:2021",
            "departamentos": [
                {"codigo": "05", "nombre": "ANTIOQUIA", "total": 1000}
            ],
        },
    }

    if include_series:
        fechas_2020, vals_2020 = _synthetic_daily_series(date(2020, 10, 1), 92)
        if zero_series:
            vals_2020 = [0] * 92
        docs["series:nacional:2020"] = {
            "_id": "series:nacional:2020",
            "tipo": "nacional",
            "granularidad": "diaria",
            "fechas": fechas_2020,
            "series": [{"codigo": "00", "nombre": "Nacional", "valores": vals_2020}],
        }
        docs["series:nacional:2021"] = {
            "_id": "series:nacional:2021",
            "tipo": "nacional",
            "granularidad": "diaria",
            "fechas": fechas_2021,
            "series": [{"codigo": "00", "nombre": "Nacional", "valores": vals_2021}],
        }
        docs["series:departamento:05:2021"] = {
            "_id": "series:departamento:05:2021",
            "tipo": "departamento",
            "granularidad": "diaria",
            "fechas": fechas_2021,
            "series": [
                {
                    "codigo": "05001",
                    "nombre": "MEDELLIN",
                    "valores": [v // 6 for v in vals_2021],
                },
                {
                    "codigo": "otros",
                    "nombre": "Otros",
                    "valores": [v // 12 for v in vals_2021],
                },
            ],
        }
        docs["proyeccion:nacional:acumulado"] = {
            **docs["proyeccion:nacional:2021"],
            "_id": "proyeccion:nacional:acumulado",
            "periodo": "acumulado",
            "anio": None,
            "observado_posterior": None,
        }

    return docs


def _service(
    documents: dict[str, dict[str, Any]] | None = None,
    use_cache: bool = False,
) -> MLProyeccionService:
    return MLProyeccionService(
        FakeDashboardRepository(documents if documents is not None else _documents()),
        KpiService(FakeKpiRepository()),
        use_cache=use_cache,
    )


def _override(role: str = "analista", documents: dict[str, dict[str, Any]] | None = None) -> None:
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": f"usr_{role}_001",
        "role": role,
    }
    app.dependency_overrides[get_ml_proyeccion_service] = lambda: _service(documents)


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    clear_ml_projection_cache()


def test_ml_random_forest_entrena_y_predice_tendencia() -> None:
    payload = _service().predict(
        periodo="2021",
        departamento=None,
        horizonte=30,
        n_estimators=60,
        max_depth=10,
        ventana_lags=14,
    )

    assert payload["modelo"]["algoritmo"] == "RandomForestRegressor"
    assert payload["modelo"]["n_estimators"] == 60
    assert payload["modelo"]["max_depth"] == 10
    assert payload["modelo"]["dias_entrenamiento"] == 92 + 180
    assert payload["horizonte"] == 30
    assert len(payload["fechas_prediccion"]) == 30
    assert len(payload["predichos"]) == 30
    assert len(payload["tendencia_suavizada"]) == 30

    lower = payload["banda_confianza"]["inferior"]
    upper = payload["banda_confianza"]["superior"]
    assert len(lower) == 30 and len(upper) == 30
    for low, pred, high in zip(lower, payload["predichos"], upper):
        assert 0.0 <= low <= pred <= high

    val = payload["validacion_temporal"]
    assert val["dias_validacion"] > 0
    assert len(val["comparativa_modelos"]) == 3
    assert {m["id"] for m in val["comparativa_modelos"]} == {
        "random_forest",
        "ridge",
        "media_movil",
    }

    importances = payload["importancia_variables"]
    assert len(importances) >= 5
    assert sum(item["importancia"] for item in importances) == pytest.approx(100.0, abs=0.5)

    analisis = payload["analisis_tendencia"]
    assert analisis["direccion"] in {"creciente", "estable", "decreciente"}
    assert analisis["nivel_confianza"] in {"alta", "media", "baja"}
    assert "Random Forest" in analisis["resumen_analista"]

    backtest = payload["backtest_posterior"]
    assert backtest is not None
    assert backtest["dias_comparados"] == 15
    assert backtest["mae"] >= 0


def test_ml_soporta_departamento_y_acumulado() -> None:
    service = _service()

    dept_payload = service.predict(periodo="2021", departamento="5", horizonte=14)
    assert dept_payload["departamento"] == {"codigo": "05", "nombre": "ANTIOQUIA"}
    assert len(dept_payload["predichos"]) == 14

    acum_payload = service.predict(periodo="acumulado", horizonte=60)
    assert acum_payload["periodo"] == "acumulado"
    assert acum_payload["anio"] is None
    assert len(acum_payload["predichos"]) == 60
    assert acum_payload["backtest_posterior"] is None


def test_ml_fallback_sin_series_anuales_y_serie_cero() -> None:
    only_base = _service(_documents(include_series=False))
    payload = only_base.predict(periodo="2021", horizonte=30, n_estimators=40)
    assert payload["modelo"]["dias_entrenamiento"] == 56
    assert len(payload["predichos"]) == 30

    zeros = _service(_documents(zero_series=True))
    zero_payload = zeros.predict(periodo="2021", horizonte=14)
    assert zero_payload["predichos"] == [0.0] * 14
    assert zero_payload["analisis_tendencia"]["direccion"] == "estable"
    assert zero_payload["analisis_tendencia"]["nivel_confianza"] == "baja"


def test_ml_fallback_serie_muy_corta() -> None:
    short_docs = _documents(days_2021=10, include_series=False)
    payload = _service(short_docs).predict(periodo="2021", horizonte=14)
    assert payload["modelo"]["dias_entrenamiento"] == 10
    assert len(payload["predichos"]) == 14
    assert payload["analisis_tendencia"]["nivel_confianza"] == "baja"


def test_ml_valida_parametros_y_errores() -> None:
    service = _service()
    with pytest.raises(ProyeccionValidationError):
        service.predict(periodo="2021", horizonte=45)
    with pytest.raises(ProyeccionValidationError):
        service.predict(periodo="2021", n_estimators=5)
    with pytest.raises(ProyeccionValidationError):
        service.predict(periodo="2021", max_depth=2)
    with pytest.raises(ProyeccionValidationError):
        service.predict(periodo="2021", ventana_lags=3)
    with pytest.raises(DepartamentoNotFoundError):
        service.predict(periodo="2021", departamento="98")

    missing = _documents()
    missing.pop("proyeccion:nacional:2021")
    with pytest.raises(ProyeccionNotFoundError):
        _service(missing).predict(periodo="2021")


def test_ml_endpoint_autorizacion_y_contrato() -> None:
    assert client.get("/api/v1/proyecciones/ml").status_code == 401

    _override(role="ejecutivo")
    try:
        resp_forbidden = client.get("/api/v1/proyecciones/ml?anio=2021")
    finally:
        app.dependency_overrides.clear()
    assert resp_forbidden.status_code == 403

    _override(role="analista")
    try:
        resp_ok = client.get(
            "/api/v1/proyecciones/ml?anio=2021&horizonte=30&n_estimators=50&max_depth=0&ventana_lags=14"
        )
    finally:
        app.dependency_overrides.clear()

    assert resp_ok.status_code == 200
    body = resp_ok.json()
    assert body["modelo"]["algoritmo"] == "RandomForestRegressor"
    assert body["modelo"]["max_depth"] is None
    assert len(body["predichos"]) == 30
    assert len(body["validacion_temporal"]["comparativa_modelos"]) == 3


def test_ml_endpoint_errores_http() -> None:
    _override(role="admin")
    try:
        resp_bad = client.get("/api/v1/proyecciones/ml?anio=2021&horizonte=99")
        resp_not_found = client.get("/api/v1/proyecciones/ml?anio=2021&departamento=98")
    finally:
        app.dependency_overrides.clear()

    assert resp_bad.status_code == 400
    assert resp_not_found.status_code == 404
