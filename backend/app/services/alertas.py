"""Servicio de evaluación de alertas y semáforos de riesgo epidemiológico."""

from __future__ import annotations

from enum import Enum
from typing import Any

from fastapi import Depends

from .dashboard import DashboardService, get_dashboard_service

# Umbrales de referencia epidemiológica coherentes con métricas INS / Ministerio de Salud (Colombia)
UMBRAL_LETALIDAD_ALTO = 0.03  # >= 3.0% supera la media histórica nacional (~2.0-2.3%)
UMBRAL_LETALIDAD_MODERADO = 0.02  # >= 2.0% en torno a la media nacional
UMBRAL_ACTIVOS_ALTO = 0.05  # >= 5.0% de casos confirmados aún activos
UMBRAL_ACTIVOS_MODERADO = 0.02  # >= 2.0% de casos activos

_ORDEN_NIVEL = {"alto": 3, "moderado": 2, "bajo": 1}


class NivelRiesgo(str, Enum):
    """Niveles del semáforo de riesgo epidemiológico."""

    ALTO = "alto"
    MODERADO = "moderado"
    BAJO = "bajo"


def clasificar_letalidad(tasa_letalidad: float) -> NivelRiesgo:
    """Clasifica el nivel de riesgo según la tasa de letalidad (CFR)."""
    if tasa_letalidad >= UMBRAL_LETALIDAD_ALTO:
        return NivelRiesgo.ALTO
    if tasa_letalidad >= UMBRAL_LETALIDAD_MODERADO:
        return NivelRiesgo.MODERADO
    return NivelRiesgo.BAJO


def clasificar_activos(proporcion_activos: float) -> NivelRiesgo:
    """Clasifica el nivel de presión asistencial según la proporción de casos activos."""
    if proporcion_activos >= UMBRAL_ACTIVOS_ALTO:
        return NivelRiesgo.ALTO
    if proporcion_activos >= UMBRAL_ACTIVOS_MODERADO:
        return NivelRiesgo.MODERADO
    return NivelRiesgo.BAJO


def _mayor_riesgo(a: NivelRiesgo, b: NivelRiesgo) -> NivelRiesgo:
    return a if _ORDEN_NIVEL[a.value] >= _ORDEN_NIVEL[b.value] else b


class AlertasService:
    """Evalúa semáforos de riesgo nacional y territorial a partir de agregados del tablero."""

    def __init__(self, dashboard_service: DashboardService | None = None) -> None:
        self.dashboard_service = dashboard_service or get_dashboard_service()

    def evaluar(
        self,
        periodo: str | None = None,
        departamento: str | None = None,
        top: int = 8,
    ) -> dict[str, Any]:
        """Calcula el semáforo nacional y los departamentos prioritarios para el período."""
        dashboard_data = self.dashboard_service.get(
            periodo=periodo,
            departamento=departamento,
        )
        kpis = dashboard_data["kpis"]
        confirmados = max(int(kpis.get("casos_confirmados", 0)), 0)
        activos = max(int(kpis.get("activos", 0)), 0)
        tasa_letalidad = float(kpis.get("tasa_letalidad", 0.0))
        proporcion_activos = (activos / confirmados) if confirmados > 0 else 0.0

        riesgo_letalidad = clasificar_letalidad(tasa_letalidad)
        riesgo_activos = clasificar_activos(proporcion_activos)
        nivel_nacional = _mayor_riesgo(riesgo_letalidad, riesgo_activos)

        departamentos = dashboard_data.get("territorios", {}).get("departamentos", [])
        evaluados: list[dict[str, Any]] = []
        conteo = {NivelRiesgo.ALTO.value: 0, NivelRiesgo.MODERADO.value: 0, NivelRiesgo.BAJO.value: 0}

        for dep in departamentos:
            dep_letalidad = float(dep.get("tasa_letalidad", 0.0))
            nivel = clasificar_letalidad(dep_letalidad)
            conteo[nivel.value] += 1
            evaluados.append(
                {
                    "codigo": str(dep.get("codigo", "")),
                    "nombre": str(dep.get("nombre", "")),
                    "total_casos": int(dep.get("total", 0)),
                    "fallecidos": int(dep.get("fallecidos", 0)),
                    "tasa_letalidad": round(dep_letalidad, 4),
                    "participacion": float(dep.get("participacion", 0.0)),
                    "nivel": nivel.value,
                }
            )

        if departamento:
            norm_dep = departamento.strip()
            if norm_dep.isdigit():
                norm_dep = norm_dep.zfill(2)
            evaluados = [item for item in evaluados if item["codigo"] == norm_dep]

        evaluados.sort(
            key=lambda item: (
                -_ORDEN_NIVEL[item["nivel"]],
                -item["tasa_letalidad"],
                -item["total_casos"],
            )
        )

        return {
            "periodo": dashboard_data["periodo"],
            "anio": dashboard_data["anio"],
            "fecha_corte": dashboard_data["fecha_corte"],
            "nacional": {
                "nivel": nivel_nacional.value,
                "tasa_letalidad": round(tasa_letalidad, 4),
                "proporcion_activos": round(proporcion_activos, 4),
                "tasa_recuperacion": round(float(kpis.get("tasa_recuperacion", 0.0)), 4),
            },
            "umbrales": {
                "letalidad_alto": UMBRAL_LETALIDAD_ALTO,
                "letalidad_moderado": UMBRAL_LETALIDAD_MODERADO,
                "activos_alto": UMBRAL_ACTIVOS_ALTO,
                "activos_moderado": UMBRAL_ACTIVOS_MODERADO,
            },
            "resumen_niveles": conteo,
            "departamentos": evaluados[: max(1, top)],
        }


def get_alertas_service(
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> AlertasService:
    """Proveedor de dependencia FastAPI para AlertasService."""
    return AlertasService(dashboard_service=dashboard_service)
