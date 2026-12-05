"""Endpoints de comparación entre años y entre territorios."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from ..database import DatabaseError
from ..services.auth import UserRole
from ..services.comparacion import (
    ComparacionNotFoundError,
    ComparacionService,
    ComparacionValidationError,
    get_comparacion_service,
)
from ..services.dashboard import DepartamentoNotFoundError
from ..services.kpis import KpiNotFoundError, PeriodoInvalidoError
from .auth import require_roles

router = APIRouter(prefix="/comparacion", tags=["comparacion"])


class ComparacionSerie(BaseModel):
    clave: str
    nombre: str
    total: int = Field(ge=0)
    valores: list[int]


class ComparacionKpi(BaseModel):
    clave: str
    nombre: str
    casos: int = Field(ge=0)
    fallecidos: int = Field(ge=0)
    tasa_letalidad: float = Field(ge=0, le=1)


class ComparacionTerritorio(BaseModel):
    codigo: str
    nombre: str
    casos: int = Field(ge=0)
    fallecidos: int = Field(ge=0)
    tasa_letalidad: float = Field(ge=0, le=1)
    participacion: float = Field(ge=0, le=100)


class ComparacionDepartamento(BaseModel):
    codigo: str
    nombre: str


class ComparacionSexoItem(BaseModel):
    nombre: str
    total: int = Field(ge=0)
    fallecidos: int = Field(ge=0)
    porcentaje: float = Field(ge=0, le=100)
    tasa_letalidad: float = Field(ge=0, le=1)


class ComparacionEdadItem(BaseModel):
    grupo: str
    total: int = Field(ge=0)
    fallecidos: int = Field(ge=0)
    porcentaje: float = Field(ge=0, le=100)
    tasa_letalidad: float = Field(ge=0, le=1)


class ComparacionDemografia(BaseModel):
    clave: str
    nombre: str
    total: int = Field(ge=0)
    sexo: list[ComparacionSexoItem]
    edad: list[ComparacionEdadItem]


class ComparacionResponse(BaseModel):
    tipo: str
    granularidad: str
    fechas: list[str]
    fechas_largas: list[str]
    series: list[ComparacionSerie]
    kpis: list[ComparacionKpi]
    demografia: list[ComparacionDemografia] = []
    territorios: list[ComparacionTerritorio]
    departamento: ComparacionDepartamento | None = None
    periodo: str | None = None


def _to_response(payload: dict[str, Any]) -> ComparacionResponse:
    try:
        return ComparacionResponse(
            tipo=str(payload["tipo"]),
            granularidad=str(payload["granularidad"]),
            fechas=payload["fechas"],
            fechas_largas=payload["fechas_largas"],
            series=[ComparacionSerie(**item) for item in payload["series"]],
            kpis=[ComparacionKpi(**item) for item in payload["kpis"]],
            demografia=[
                ComparacionDemografia(**item)
                for item in payload.get("demografia", [])
            ],
            territorios=[
                ComparacionTerritorio(**item)
                for item in payload["territorios"]
            ],
            departamento=payload.get("departamento"),
            periodo=payload.get("periodo"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Los agregados para la comparación están incompletos o son "
                "inválidos. Vuelva a ejecutar la consolidación del tablero."
            ),
        ) from exc


@router.get(
    "/anios",
    response_model=ComparacionResponse,
    status_code=status.HTTP_200_OK,
    summary="Comparar años",
    description=(
        "Compara dos o más años (2020-2024) agregando las series a "
        "granularidad mensual (Ene-Dic). Acepta ``anios`` separados por coma y, "
        "opcionalmente, ``departamento``."
    ),
)
def comparar_anios(
    response: Response,
    _current_user: Annotated[
        dict[str, Any],
        Depends(
            require_roles(
                [UserRole.ADMIN, UserRole.ANALISTA, UserRole.EJECUTIVO]
            )
        ),
    ],
    service: Annotated[ComparacionService, Depends(get_comparacion_service)],
    anios: Annotated[
        str,
        Query(
            min_length=1,
            description="Años a comparar separados por coma, p. ej. 2020,2023.",
        ),
    ],
    departamento: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=2,
            description="Código DIVIPOLA de departamento, por ejemplo 05.",
        ),
    ] = None,
) -> ComparacionResponse:
    """Compara series de casos por año."""

    try:
        payload = service.comparar_anios(anios, departamento)
    except (PeriodoInvalidoError, ComparacionValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DepartamentoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (ComparacionNotFoundError, KpiNotFoundError, DatabaseError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    response.headers["Cache-Control"] = "no-store"
    return _to_response(payload)


@router.get(
    "/territorios",
    response_model=ComparacionResponse,
    status_code=status.HTTP_200_OK,
    summary="Comparar territorios",
    description=(
        "Compara dos o más departamentos sobre el mismo eje temporal. Acepta "
        "``departamentos`` separados por coma, ``anio`` ('acumulado' o 2020-2024) "
        "y ``incluir_nacional`` para agregar la curva nacional."
    ),
)
def comparar_territorios(
    response: Response,
    _current_user: Annotated[
        dict[str, Any],
        Depends(
            require_roles(
                [UserRole.ADMIN, UserRole.ANALISTA, UserRole.EJECUTIVO]
            )
        ),
    ],
    service: Annotated[ComparacionService, Depends(get_comparacion_service)],
    departamentos: Annotated[
        str,
        Query(
            min_length=1,
            description="Códigos DIVIPOLA separados por coma, p. ej. 05,76.",
        ),
    ],
    anio: Annotated[
        str,
        Query(description="Período: 'acumulado' o un año entre 2020 y 2024."),
    ] = "acumulado",
    incluir_nacional: Annotated[
        bool,
        Query(description="Agregar la serie nacional como referencia."),
    ] = True,
) -> ComparacionResponse:
    """Compara series de casos entre territorios."""

    try:
        payload = service.comparar_territorios(
            departamentos, anio, incluir_nacional
        )
    except (PeriodoInvalidoError, ComparacionValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DepartamentoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (ComparacionNotFoundError, KpiNotFoundError, DatabaseError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    response.headers["Cache-Control"] = "no-store"
    return _to_response(payload)
