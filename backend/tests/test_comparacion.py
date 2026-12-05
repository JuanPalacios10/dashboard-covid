"""Pruebas del endpoint de comparación entre años y territorios."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.api.auth import get_current_user
from app.main import app
from app.services.comparacion import ComparacionService, get_comparacion_service
from app.services.kpis import KpiService

client = TestClient(app)


class FakeDashboardRepository:
    def __init__(self, documents: dict[str, dict[str, Any]]) -> None:
        self.documents = documents

    def get(self, doc_id: str) -> dict[str, Any] | None:
        return self.documents.get(doc_id)


class FakeKpiRepository:
    def __init__(self, documents: dict[str, dict[str, Any]]) -> None:
        self.documents = documents

    def get(self, doc_id: str) -> dict[str, Any] | None:
        return self.documents.get(doc_id)


def _kpi_document(casos: int = 1000, fallecidos: int = 30) -> dict[str, Any]:
    return {
        "_id": "2020",
        "scope": "nacional",
        "periodo": "anual",
        "anio": 2020,
        "fecha_corte": "2020-12-31",
        "actualizado_en": "2026-11-06T10:30:00+00:00",
        "casos_confirmados": casos,
        "fallecidos": fallecidos,
        "recuperados": casos - fallecidos,
        "activos": 0,
        "tasa_letalidad": round(fallecidos / casos, 6) if casos else 0.0,
        "tasa_recuperacion": 0.97,
        "fuente": "casos_covid",
        "version_esquema": 2,
    }


def _nacional_anio(anio: str, fechas: list[str], valores: list[int]) -> dict[str, Any]:
    return {
        "_id": f"series:nacional:{anio}",
        "tipo": "nacional",
        "anio": int(anio),
        "periodo": "anual",
        "granularidad": "diaria",
        "departamento": None,
        "fecha_corte": "2020-12-31",
        "fechas": fechas,
        "series": [
            {"codigo": "00", "nombre": "Nacional", "total": sum(valores), "valores": valores}
        ],
    }


def _nacional_acumulado() -> dict[str, Any]:
    return {
        "_id": "series:nacional:acumulado",
        "tipo": "nacional",
        "anio": None,
        "periodo": "acumulado",
        "granularidad": "mensual",
        "departamento": None,
        "fecha_corte": "2024-01-17",
        "fechas": ["2020-03", "2020-04"],
        "series": [
            {"codigo": "00", "nombre": "Nacional", "total": 20, "valores": [12, 8]}
        ],
    }


def _departamento_acumulado() -> dict[str, Any]:
    return {
        "_id": "series:departamento:05:acumulado",
        "tipo": "departamento",
        "anio": None,
        "periodo": "acumulado",
        "granularidad": "mensual",
        "departamento": {"codigo": "05", "nombre": "ANTIOQUIA"},
        "fecha_corte": "2024-01-17",
        "fechas": ["2020-03", "2020-04"],
        "series": [
            {"codigo": "05001", "nombre": "MEDELLIN", "total": 10, "valores": [4, 6]},
            {"codigo": "otros", "nombre": "Otros", "total": 5, "valores": [2, 3]},
        ],
    }


def _territorios_acumulado() -> dict[str, Any]:
    return {
        "_id": "territorios:acumulado",
        "periodo": "acumulado",
        "anio": None,
        "fecha_corte": "2024-01-17",
        "total": 200,
        "departamentos": [
            {
                "codigo": "05",
                "nombre": "ANTIOQUIA",
                "total": 120,
                "fallecidos": 12,
                "tasa_letalidad": 0.1,
                "participacion": 60.0,
            },
            {
                "codigo": "76",
                "nombre": "VALLE DEL CAUCA",
                "total": 80,
                "fallecidos": 16,
                "tasa_letalidad": 0.2,
                "participacion": 40.0,
            },
        ],
    }


def _territorios_anio() -> dict[str, Any]:
    doc = _territorios_acumulado()
    doc["_id"] = "territorios:2020"
    doc["periodo"] = "anual"
    doc["anio"] = 2020
    return doc


def _demografia_anio(anio: str, total: int = 1000) -> dict[str, Any]:
    return {
        "_id": f"demografia:{anio}",
        "periodo": "anual",
        "anio": int(anio),
        "fecha_corte": "2020-12-31",
        "total": total,
        "sexo": [
            {
                "nombre": "Femenino",
                "total": 500,
                "fallecidos": 10,
                "porcentaje": 50.0,
                "tasa_letalidad": 0.02,
            },
            {
                "nombre": "Masculino",
                "total": 500,
                "fallecidos": 20,
                "porcentaje": 50.0,
                "tasa_letalidad": 0.04,
            },
        ],
        "edad": [
            {
                "grupo": "60-69",
                "total": 100,
                "fallecidos": 10,
                "porcentaje": 10.0,
                "tasa_letalidad": 0.1,
            },
            {
                "grupo": "80+",
                "total": 50,
                "fallecidos": 20,
                "porcentaje": 5.0,
                "tasa_letalidad": 0.4,
            },
        ],
    }


def _documentos_anios() -> dict[str, dict[str, Any]]:
    return {
        "series:nacional:2020": _nacional_anio(
            "2020", ["2020-03-06", "2020-03-07"], [3, 4]
        ),
        "series:nacional:2023": _nacional_anio(
            "2023", ["2023-01-01", "2023-12-31"], [10, 20]
        ),
        "demografia:2020": _demografia_anio("2020"),
        "demografia:2023": _demografia_anio("2023", total=2000),
    }


def _kpis_anios() -> dict[str, dict[str, Any]]:
    kpi_2020 = _kpi_document(casos=1000, fallecidos=30)
    kpi_2023 = _kpi_document(casos=2000, fallecidos=20)
    kpi_2023["_id"] = "2023"
    kpi_2023["anio"] = 2023
    return {"2020": kpi_2020, "2023": kpi_2023}


def _override(service: ComparacionService) -> None:
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "usr_ejecutivo_001",
        "role": "ejecutivo",
    }
    app.dependency_overrides[get_comparacion_service] = lambda: service


def _service(
    documents: dict[str, dict[str, Any]],
    kpis: dict[str, dict[str, Any]],
) -> ComparacionService:
    return ComparacionService(
        FakeDashboardRepository(documents),
        KpiService(FakeKpiRepository(kpis)),
    )


def test_comparacion_sin_token_devuelve_401() -> None:
    response = client.get("/api/v1/comparacion/anios?anios=2020,2023")
    assert response.status_code == 401


def test_comparacion_anios_alinea_por_mes() -> None:
    _override(_service(_documentos_anios(), _kpis_anios()))

    try:
        response = client.get("/api/v1/comparacion/anios?anios=2020,2023")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["tipo"] == "anios"
    assert body["granularidad"] == "mensual"
    assert len(body["fechas"]) == 12
    assert body["fechas"][0] == "Ene"
    assert body["fechas_largas"][0] == "Enero"
    assert [item["clave"] for item in body["series"]] == ["2020", "2023"]
    # 2020: 7 casos en marzo; 2023: 10 en enero y 20 en diciembre.
    assert body["series"][0]["total"] == 7
    assert body["series"][0]["valores"][2] == 7
    assert body["series"][1]["total"] == 30
    assert body["series"][1]["valores"][0] == 10
    assert body["series"][1]["valores"][11] == 20
    assert body["kpis"][0]["casos"] == 1000
    assert body["kpis"][1]["casos"] == 2000
    assert [item["clave"] for item in body["demografia"]] == ["2020", "2023"]
    assert body["demografia"][0]["edad"][0]["grupo"] == "60-69"
    assert body["demografia"][0]["sexo"][0]["tasa_letalidad"] == 0.02
    assert body["demografia"][1]["total"] == 2000


def test_comparacion_territorios_superpone_series() -> None:
    documents = {
        "series:nacional:acumulado": _nacional_acumulado(),
        "series:departamento:05:acumulado": _departamento_acumulado(),
        "territorios:acumulado": _territorios_acumulado(),
    }
    kpis = {"nacional": _kpi_document(casos=200, fallecidos=20)}
    _override(_service(documents, kpis))

    try:
        response = client.get(
            "/api/v1/comparacion/territorios?departamentos=05&anio=acumulado"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["tipo"] == "territorios"
    assert body["granularidad"] == "mensual"
    assert body["fechas"] == ["Mar 20", "Abr 20"]
    assert [item["nombre"] for item in body["series"]] == [
        "Nacional",
        "ANTIOQUIA",
    ]
    # Departamento 05 suma municipios: [4+2, 6+3] = [6, 9].
    assert body["series"][1]["valores"] == [6, 9]
    assert body["series"][1]["total"] == 15
    assert [item["nombre"] for item in body["kpis"]] == ["Nacional", "ANTIOQUIA"]
    assert body["kpis"][1]["casos"] == 120
    assert len(body["territorios"]) == 2
    assert body["territorios"][0]["codigo"] == "05"


def test_comparacion_territorios_sin_nacional() -> None:
    documents = {
        "series:departamento:05:acumulado": _departamento_acumulado(),
        "territorios:acumulado": _territorios_acumulado(),
    }
    _override(_service(documents, {}))

    try:
        response = client.get(
            "/api/v1/comparacion/territorios"
            "?departamentos=05&anio=acumulado&incluir_nacional=false"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert [item["nombre"] for item in body["series"]] == ["ANTIOQUIA"]


def test_comparacion_anios_un_solo_anio_devuelve_400() -> None:
    _override(_service(_documentos_anios(), _kpis_anios()))

    try:
        response = client.get("/api/v1/comparacion/anios?anios=2020")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


def test_comparacion_anios_anio_invalido_devuelve_400() -> None:
    _override(_service(_documentos_anios(), _kpis_anios()))

    try:
        response = client.get("/api/v1/comparacion/anios?anios=2020,2019")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


def test_comparacion_territorios_sin_departamentos_devuelve_400() -> None:
    _override(_service({"territorios:acumulado": _territorios_acumulado()}, {}))

    try:
        response = client.get("/api/v1/comparacion/territorios?departamentos=,")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


def test_comparacion_territorios_departamentos_vacio_devuelve_422() -> None:
    _override(_service({"territorios:acumulado": _territorios_acumulado()}, {}))

    try:
        response = client.get("/api/v1/comparacion/territorios?departamentos=")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_comparacion_territorios_departamento_inexistente_devuelve_404() -> None:
    _override(_service({"territorios:acumulado": _territorios_acumulado()}, {}))

    try:
        response = client.get("/api/v1/comparacion/territorios?departamentos=98")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_comparacion_anios_departamento_inexistente_devuelve_404() -> None:
    documents = _documentos_anios()
    documents["territorios:2020"] = _territorios_anio()
    _override(_service(documents, _kpis_anios()))

    try:
        response = client.get(
            "/api/v1/comparacion/anios?anios=2020,2023&departamento=98"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_comparacion_anios_sin_agregados_devuelve_503() -> None:
    _override(_service({}, _kpis_anios()))

    try:
        response = client.get("/api/v1/comparacion/anios?anios=2020,2023")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
