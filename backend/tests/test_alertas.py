"""Pruebas unitarias y de API para el servicio de alertas y semáforos ejecutivos."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.auth import get_current_user
from app.main import app
from app.services.alertas import AlertasService, get_alertas_service


class _FakeDashboardService:
    def get(self, periodo: str | None = None, departamento: str | None = None) -> dict:
        return {
            "periodo": "acumulado",
            "anio": None,
            "fecha_corte": "2024-06-30",
            "actualizado_en": datetime(2024, 7, 1, tzinfo=UTC),
            "kpis": {
                "casos_confirmados": 1000,
                "fallecidos": 22,
                "recuperados": 950,
                "activos": 28,
                "tasa_letalidad": 0.022,
                "tasa_recuperacion": 0.95,
            },
            "territorios": {
                "departamentos": [
                    {
                        "codigo": "05",
                        "nombre": "ANTIOQUIA",
                        "total": 500,
                        "fallecidos": 8,
                        "tasa_letalidad": 0.016,
                        "participacion": 50.0,
                    },
                    {
                        "codigo": "11",
                        "nombre": "BOGOTA",
                        "total": 300,
                        "fallecidos": 7,
                        "tasa_letalidad": 0.0233,
                        "participacion": 30.0,
                    },
                    {
                        "codigo": "76",
                        "nombre": "VALLE",
                        "total": 200,
                        "fallecidos": 7,
                        "tasa_letalidad": 0.035,
                        "participacion": 20.0,
                    },
                ]
            },
        }


def test_alertas_service_clasifica_umbrales_minsalud() -> None:
    service = AlertasService(dashboard_service=_FakeDashboardService())
    result = service.evaluar(periodo="acumulado", top=5)

    assert result["nacional"]["nivel"] == "moderado"
    assert result["resumen_niveles"] == {"alto": 1, "moderado": 1, "bajo": 1}
    assert result["departamentos"][0]["codigo"] == "76"
    assert result["departamentos"][0]["nivel"] == "alto"
    assert result["departamentos"][1]["nivel"] == "moderado"
    assert result["departamentos"][2]["nivel"] == "bajo"


def test_alertas_endpoint_requiere_rol_ejecutivo_o_admin() -> None:
    app.dependency_overrides[get_alertas_service] = lambda: AlertasService(
        dashboard_service=_FakeDashboardService()
    )
    client = TestClient(app)

    # Analista no tiene permiso -> 403
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "usr_analista",
        "email": "analista@covid.com",
        "role": "analista",
        "is_active": True,
    }
    resp_forbidden = client.get("/api/v1/kpis/alertas")
    assert resp_forbidden.status_code == 403

    # Ejecutivo tiene permiso -> 200
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "usr_ejecutivo",
        "email": "ejecutivo@covid.com",
        "role": "ejecutivo",
        "is_active": True,
    }
    resp_ok = client.get("/api/v1/kpis/alertas")
    assert resp_ok.status_code == 200
    body = resp_ok.json()
    assert body["nacional"]["nivel"] == "moderado"
    assert len(body["departamentos"]) == 3
