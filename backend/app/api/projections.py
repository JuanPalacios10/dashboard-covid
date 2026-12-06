"""Endpoint de proyecciones por año y territorio."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from ..database import DatabaseError
from ..services.auth import UserRole
from ..services.dashboard import DepartamentoNotFoundError
from ..services.kpis import KpiNotFoundError, PeriodoInvalidoError
from ..services.ml_projections import (
    MLProyeccionService,
    get_ml_proyeccion_service,
)
from ..services.projections import (
    ProyeccionNotFoundError,
    ProyeccionService,
    ProyeccionValidationError,
    get_proyeccion_service,
)
from .auth import require_roles

router = APIRouter(prefix="/proyecciones", tags=["proyecciones"])


class DepartamentoRef(BaseModel):
    codigo: str
    nombre: str


class CalidadProyeccion(BaseModel):
    nivel: str
    dias_base: int = Field(ge=0)
    dias_con_datos: int = Field(ge=0)
    mensaje: str


class BaseProyeccion(BaseModel):
    fechas: list[str]
    casos_diarios: list[int]
    promedio_7d: list[float]
    activos_diarios: list[int]
    activos_al_corte: int = Field(ge=0)
    promedio_7d_actual: float = Field(ge=0)
    r_estimado: float = Field(ge=0)


class ObservadoPosterior(BaseModel):
    fechas: list[str]
    casos_diarios: list[int]


class Banda(BaseModel):
    inferior: list[float]
    superior: list[float]


class ResumenEscenario(BaseModel):
    nuevos_30d: int = Field(ge=0)
    nuevos_60d: int = Field(ge=0)
    nuevos_90d: int = Field(ge=0)
    nuevos_180d: int = Field(ge=0)
    nuevos_365d: int = Field(ge=0)
    pico_activos: int = Field(ge=0)
    fecha_pico: date
    pico_nuevos: int = Field(ge=0)
    fecha_pico_nuevos: date


class EscenarioProyeccion(BaseModel):
    id: str
    nombre: str
    r_base: float = Field(ge=0)
    medidas: float = Field(ge=0, le=100)
    r_efectivo: float = Field(ge=0)
    nuevos: list[float]
    activos: list[float]
    banda_nuevos: Banda
    banda_activos: Banda
    resumen: ResumenEscenario


class BacktestProyeccion(BaseModel):
    fechas: list[str]
    observado: list[int]
    proyectado: list[float]
    mae: float = Field(ge=0)
    smape: float | None = Field(default=None, ge=0)
    observado_total: int = Field(ge=0)
    proyectado_total: float = Field(ge=0)
    desviacion_total: float | None = None
    dias_comparados: int = Field(ge=0)


class ModeloMLInfo(BaseModel):
    algoritmo: str
    nombre: str
    n_estimators: int = Field(ge=1)
    max_depth: int | None = None
    ventana_lags: int = Field(ge=1)
    dias_entrenamiento: int = Field(ge=0)
    muestras_entrenamiento: int = Field(ge=0)
    caracteristicas: int = Field(ge=0)


class HistoricoRecienteML(BaseModel):
    fechas: list[str]
    casos_diarios: list[int]
    promedio_7d: list[float]
    promedio_7d_actual: float = Field(ge=0)


class MetricaModelo(BaseModel):
    mae: float = Field(ge=0)
    rmse: float = Field(ge=0)
    smape: float | None = Field(default=None, ge=0)
    r2: float | None = None


class ModeloComparado(MetricaModelo):
    id: str
    nombre: str
    es_principal: bool


class ValidacionTemporalML(BaseModel):
    dias_validacion: int = Field(ge=0)
    fechas: list[str]
    observado: list[float]
    predicho_rf: list[float]
    predicho_baseline: list[float]
    metricas: MetricaModelo
    mejor_modelo: str
    comparativa_modelos: list[ModeloComparado]


class ImportanciaVariable(BaseModel):
    variable: str
    etiqueta: str
    importancia: float = Field(ge=0)


class AnalisisTendenciaML(BaseModel):
    direccion: str
    variacion_porcentual: float
    promedio_7d_final: float = Field(ge=0)
    promedio_7d_14d: float = Field(ge=0)
    promedio_diario_predicho: float = Field(ge=0)
    total_acumulado_predicho: int = Field(ge=0)
    pico_predicho: int = Field(ge=0)
    fecha_pico_predicho: date
    nivel_confianza: str
    resumen_analista: str


class BacktestML(BaseModel):
    fechas: list[str]
    observado: list[int]
    predicho: list[float]
    mae: float = Field(ge=0)
    rmse: float = Field(ge=0)
    smape: float | None = Field(default=None, ge=0)
    observado_total: int = Field(ge=0)
    predicho_total: float = Field(ge=0)
    desviacion_total: float | None = None
    dias_comparados: int = Field(ge=0)


class ProyeccionMLResponse(BaseModel):
    modelo: ModeloMLInfo
    periodo: str
    anio: int | None
    departamento: DepartamentoRef | None
    fecha_corte: date
    horizonte: int
    historico_reciente: HistoricoRecienteML
    fechas_prediccion: list[str]
    predichos: list[float]
    tendencia_suavizada: list[float]
    banda_confianza: Banda
    validacion_temporal: ValidacionTemporalML
    importancia_variables: list[ImportanciaVariable]
    analisis_tendencia: AnalisisTendenciaML
    backtest_posterior: BacktestML | None


class ProyeccionResponse(BaseModel):
    periodo: str
    anio: int | None
    departamento: DepartamentoRef | None
    fecha_corte: date
    horizonte: int
    r_estimado: float = Field(ge=0)
    calidad: CalidadProyeccion
    base: BaseProyeccion
    observado_posterior: ObservadoPosterior | None
    fechas_proyeccion: list[str]
    escenarios: list[EscenarioProyeccion]
    backtest: BacktestProyeccion | None


def _coerce_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    raise ValueError(f"Fecha no válida: {value!r}")


def _to_response(payload: dict[str, Any]) -> ProyeccionResponse:
    try:
        return ProyeccionResponse(
            periodo=str(payload["periodo"]),
            anio=payload.get("anio"),
            departamento=payload.get("departamento"),
            fecha_corte=_coerce_date(payload["fecha_corte"]),
            horizonte=int(payload["horizonte"]),
            r_estimado=float(payload["r_estimado"]),
            calidad=CalidadProyeccion(**payload["calidad"]),
            base=BaseProyeccion(**payload["base"]),
            observado_posterior=(
                ObservadoPosterior(**payload["observado_posterior"])
                if payload.get("observado_posterior")
                else None
            ),
            fechas_proyeccion=payload["fechas_proyeccion"],
            escenarios=[
                EscenarioProyeccion(**scenario)
                for scenario in payload["escenarios"]
            ],
            backtest=(
                BacktestProyeccion(**payload["backtest"])
                if payload.get("backtest")
                else None
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "La base de proyección está incompleta o es inválida. "
                "Vuelva a ejecutar la consolidación del tablero."
            ),
        ) from exc


def _to_ml_response(payload: dict[str, Any]) -> ProyeccionMLResponse:
    try:
        analisis_raw = dict(payload["analisis_tendencia"])
        analisis_raw["fecha_pico_predicho"] = _coerce_date(
            analisis_raw["fecha_pico_predicho"]
        )
        return ProyeccionMLResponse(
            modelo=ModeloMLInfo(**payload["modelo"]),
            periodo=str(payload["periodo"]),
            anio=payload.get("anio"),
            departamento=payload.get("departamento"),
            fecha_corte=_coerce_date(payload["fecha_corte"]),
            horizonte=int(payload["horizonte"]),
            historico_reciente=HistoricoRecienteML(**payload["historico_reciente"]),
            fechas_prediccion=payload["fechas_prediccion"],
            predichos=payload["predichos"],
            tendencia_suavizada=payload["tendencia_suavizada"],
            banda_confianza=Banda(**payload["banda_confianza"]),
            validacion_temporal=ValidacionTemporalML(**payload["validacion_temporal"]),
            importancia_variables=[
                ImportanciaVariable(**item)
                for item in payload["importancia_variables"]
            ],
            analisis_tendencia=AnalisisTendenciaML(**analisis_raw),
            backtest_posterior=(
                BacktestML(**payload["backtest_posterior"])
                if payload.get("backtest_posterior")
                else None
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "La base de proyección ML está incompleta o es inválida. "
                "Vuelva a ejecutar la consolidación del tablero."
            ),
        ) from exc


def _call_projection(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        return fn(*args, **kwargs)
    except (PeriodoInvalidoError, ProyeccionValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DepartamentoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (ProyeccionNotFoundError, KpiNotFoundError, DatabaseError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=ProyeccionResponse,
    status_code=status.HTTP_200_OK,
    summary="Proyecciones por año y territorio",
    description=(
        "Proyecta casos nuevos y activos usando la base histórica "
        "precalculada. Acepta ``anio=acumulado`` o ``2020``–``2024``, "
        "``departamento``, ``horizonte`` 30/60/90/180/365, ``r`` y ``medidas``."
    ),
)
def get_proyecciones(
    response: Response,
    _current_user: Annotated[
        dict[str, Any],
        Depends(
            require_roles(
                [UserRole.ADMIN, UserRole.ANALISTA, UserRole.EJECUTIVO]
            )
        ),
    ],
    service: Annotated[ProyeccionService, Depends(get_proyeccion_service)],
    anio: Annotated[
        str,
        Query(description="Período: 'acumulado' o un año entre 2020 y 2024."),
    ] = "acumulado",
    departamento: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=2,
            description="Código DIVIPOLA de departamento, por ejemplo 05.",
        ),
    ] = None,
    horizonte: Annotated[
        int,
        Query(description="Horizonte de proyección: 30, 60, 90, 180 o 365 días."),
    ] = 365,
    r: Annotated[
        float | None,
        Query(description="R base de la simulación personalizada."),
    ] = None,
    medidas: Annotated[
        float,
        Query(description="Rigor de las medidas sanitarias (0-100)."),
    ] = 40,
) -> ProyeccionResponse:
    """Consulta la base precalculada y ejecuta el modelo de proyección."""

    payload = _call_projection(
        service.get,
        periodo=anio,
        departamento=departamento,
        horizonte=horizonte,
        r=r,
        medidas=medidas,
    )
    response.headers["Cache-Control"] = "no-store"
    return _to_response(payload)


@router.get(
    "/ml",
    response_model=ProyeccionMLResponse,
    status_code=status.HTTP_200_OK,
    summary="Predicción de tendencias con Machine Learning (Analista / Admin)",
    description=(
        "Entrena un modelo Random Forest Regressor sobre la serie diaria "
        "histórica precalculada y genera predicciones de tendencia, bandas "
        "de confianza, validación temporal e importancia de variables."
    ),
)
def get_proyecciones_ml(
    response: Response,
    _current_user: Annotated[
        dict[str, Any],
        Depends(require_roles([UserRole.ADMIN, UserRole.ANALISTA])),
    ],
    service: Annotated[MLProyeccionService, Depends(get_ml_proyeccion_service)],
    anio: Annotated[
        str,
        Query(description="Período: 'acumulado' o un año entre 2020 y 2024."),
    ] = "acumulado",
    departamento: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=2,
            description="Código DIVIPOLA de departamento, por ejemplo 05.",
        ),
    ] = None,
    horizonte: Annotated[
        int,
        Query(description="Horizonte de predicción ML: 14, 30, 60, 90, 180 o 365 días."),
    ] = 30,
    n_estimators: Annotated[
        int,
        Query(description="Número de árboles del Random Forest (20-500)."),
    ] = 150,
    max_depth: Annotated[
        int | None,
        Query(description="Profundidad máxima de los árboles (3-30, o 0 para sin límite)."),
    ] = 12,
    ventana_lags: Annotated[
        int,
        Query(description="Ventana de rezagos temporales en días (7-30)."),
    ] = 14,
) -> ProyeccionMLResponse:
    """Ejecuta el modelo Random Forest para predicción de tendencias del analista."""

    payload = _call_projection(
        service.predict,
        periodo=anio,
        departamento=departamento,
        horizonte=horizonte,
        n_estimators=n_estimators,
        max_depth=max_depth,
        ventana_lags=ventana_lags,
    )
    response.headers["Cache-Control"] = "no-store"
    return _to_ml_response(payload)
