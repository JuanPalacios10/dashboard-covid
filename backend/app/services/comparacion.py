"""Servicio de comparación entre años y entre territorios.

La comparación no recalcula agregados ni consulta ``casos_covid``. Lee los
documentos ya preagregados en ``dashboard_agregados`` y ``kpis_gerenciales`` y
alinea las series para pintarlas superpuestas o en barras agrupadas.

* Comparar años: agrega las series diarias a 12 buckets mensuales (Ene-Dic)
  para alinear naturalmente períodos distintos.
* Comparar territorios: usa el eje temporal original (ya alineado) de cada
  departamento y suma las series municipales para obtener la curva total.
"""

from __future__ import annotations

from typing import Any

from .dashboard import (
    DashboardRepository,
    DashboardRepositoryProtocol,
    DepartamentoNotFoundError,
)
from .kpis import KpiService, get_kpi_service

ANIOS_VALIDOS = frozenset({"2020", "2021", "2022", "2023", "2024"})

MES_CORTO = (
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
)
MES_LARGO = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)


class ComparacionValidationError(ValueError):
    """Parámetros de comparación inválidos."""


class ComparacionNotFoundError(Exception):
    """Faltan agregados del tablero para construir la comparación."""


def _normalize_departamento(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.isdigit():
        return normalized.zfill(2)
    return normalized


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _sum_valores(document: dict[str, Any]) -> list[int]:
    """Suma todas las series de un documento por posición temporal.

    Para los documentos nacionales hay una única serie; para los de
    departamento hay varias (top municipios + "Otros"), cuya suma es la curva
    total del departamento.
    """

    length = len(document.get("fechas", []))
    totals = [0] * length
    for item in document.get("series", []):
        valores = item.get("valores", [])
        for index in range(min(length, len(valores))):
            totals[index] += _int(valores[index])
    return totals


def _monthly_totals(fechas: list[str], valores: list[int]) -> list[int]:
    """Agrega valores diarios o mensuales a 12 buckets de mes de calendario."""

    monthly = [0] * 12
    for fecha, value in zip(fechas, valores):
        try:
            month = int(fecha[5:7]) - 1
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= month < 12:
            monthly[month] += value
    return monthly


def _fecha_corta(value: str) -> str:
    if len(value) >= 10:
        month = int(value[5:7]) - 1
        day = str(int(value[8:10]))
        return f"{day} {MES_CORTO[month].lower()}"
    if len(value) >= 7:
        month = int(value[5:7]) - 1
        return f"{MES_CORTO[month]} {value[2:4]}"
    return value


def _fecha_larga(value: str) -> str:
    if len(value) >= 10:
        month = int(value[5:7]) - 1
        day = str(int(value[8:10]))
        return f"{day} de {MES_LARGO[month].lower()} de {value[0:4]}"
    if len(value) >= 7:
        month = int(value[5:7]) - 1
        return f"{MES_LARGO[month]} {value[0:4]}"
    return value


def _kpi_item(clave: str, nombre: str, document: dict[str, Any]) -> dict[str, Any]:
    return {
        "clave": clave,
        "nombre": nombre,
        "casos": _int(document.get("casos_confirmados", 0)),
        "fallecidos": _int(document.get("fallecidos", 0)),
        "tasa_letalidad": round(
            _float(document.get("tasa_letalidad", 0)), 6
        ),
    }


class ComparacionService:
    """Compone vistas comparativas a partir de documentos preagregados."""

    def __init__(
        self,
        repository: DashboardRepositoryProtocol | None = None,
        kpi_service: KpiService | None = None,
    ) -> None:
        self.repository = repository or DashboardRepository()
        self.kpi_service = kpi_service or get_kpi_service()

    def comparar_anios(
        self,
        anios: str | None,
        departamento: str | None = None,
    ) -> dict[str, Any]:
        years = _split_list(anios)
        invalid = [year for year in years if year not in ANIOS_VALIDOS]
        if invalid:
            raise ComparacionValidationError(
                "Los años deben estar entre 2020 y 2024: "
                f"{', '.join(invalid)}."
            )
        if len(set(years)) < 2:
            raise ComparacionValidationError(
                "Seleccione al menos dos años distintos para comparar."
            )

        years = sorted(set(years), key=lambda value: int(value))
        normalized_departamento = _normalize_departamento(departamento)

        dept_name: str | None = None
        if normalized_departamento:
            territorios = self.repository.get(f"territorios:{years[0]}")
            known: dict[str, str] = {}
            if territorios is not None:
                known = {
                    str(item.get("codigo")): str(item.get("nombre", ""))
                    for item in territorios.get("departamentos", [])
                }
            if normalized_departamento not in known:
                raise DepartamentoNotFoundError(
                    "El departamento solicitado no existe en el dataset."
                )
            dept_name = known[normalized_departamento]

        series: list[dict[str, Any]] = []
        kpis: list[dict[str, Any]] = []
        demografia: list[dict[str, Any]] = []
        for year in years:
            doc_id = (
                f"series:departamento:{normalized_departamento}:{year}"
                if normalized_departamento
                else f"series:nacional:{year}"
            )
            document = self.repository.get(doc_id)
            if document is None:
                raise ComparacionNotFoundError(
                    "Faltan agregados del tablero para comparar el año "
                    f"'{year}'. Ejecute la consolidación del tablero."
                )
            valores = _sum_valores(document)
            monthly = _monthly_totals(
                document.get("fechas", []), valores
            )
            series.append(
                {
                    "clave": year,
                    "nombre": year,
                    "total": sum(monthly),
                    "valores": monthly,
                }
            )
            kpis.append(_kpi_item(year, year, self.kpi_service.get(year)))
            demo_document = self.repository.get(f"demografia:{year}")
            if demo_document is not None:
                demografia.append(
                    {
                        "clave": year,
                        "nombre": year,
                        "total": _int(demo_document.get("total", 0)),
                        "sexo": demo_document.get("sexo", []),
                        "edad": demo_document.get("edad", []),
                    }
                )

        return {
            "tipo": "anios",
            "granularidad": "mensual",
            "fechas": list(MES_CORTO),
            "fechas_largas": list(MES_LARGO),
            "series": series,
            "kpis": kpis,
            "demografia": demografia,
            "territorios": [],
            "departamento": (
                {"codigo": normalized_departamento, "nombre": dept_name}
                if normalized_departamento
                else None
            ),
            "periodo": None,
        }

    def comparar_territorios(
        self,
        departamentos: str | None,
        anio: str = "acumulado",
        incluir_nacional: bool = True,
    ) -> dict[str, Any]:
        normalized_periodo = self.kpi_service.normalize_periodo(anio)
        codes = [
            _normalize_departamento(code) for code in _split_list(departamentos)
        ]
        codes = [code for code in codes if code is not None]
        codes = list(dict.fromkeys(codes))
        if not codes:
            raise ComparacionValidationError(
                "Seleccione al menos un departamento para comparar."
            )

        territorios_document = self.repository.get(
            f"territorios:{normalized_periodo}"
        )
        known: dict[str, str] = {}
        ranking: list[dict[str, Any]] = []
        if territorios_document is not None:
            for item in territorios_document.get("departamentos", []):
                code = str(item.get("codigo"))
                known[code] = str(item.get("nombre", ""))
                ranking.append(
                    {
                        "codigo": code,
                        "nombre": str(item.get("nombre", "")),
                        "casos": _int(item.get("total", 0)),
                        "fallecidos": _int(item.get("fallecidos", 0)),
                        "tasa_letalidad": round(
                            _float(item.get("tasa_letalidad", 0)), 6
                        ),
                        "participacion": round(
                            _float(item.get("participacion", 0)), 4
                        ),
                    }
                )

        unknown = [code for code in codes if code not in known]
        if unknown:
            raise DepartamentoNotFoundError(
                "Uno o más departamentos no existen en el dataset: "
                f"{', '.join(unknown)}."
            )

        series: list[dict[str, Any]] = []
        kpis: list[dict[str, Any]] = []
        fechas: list[str] | None = None
        fechas_largas: list[str] | None = None
        granularidad = "diaria"

        def add_series(clave: str, nombre: str, document: dict[str, Any]) -> None:
            nonlocal fechas, fechas_largas, granularidad
            valores = _sum_valores(document)
            doc_fechas = document.get("fechas", [])
            if fechas is None:
                fechas = [_fecha_corta(fecha) for fecha in doc_fechas]
                fechas_largas = [_fecha_larga(fecha) for fecha in doc_fechas]
                granularidad = str(document.get("granularidad", "diaria"))
            series.append(
                {
                    "clave": clave,
                    "nombre": nombre,
                    "total": sum(valores),
                    "valores": valores,
                }
            )

        if incluir_nacional:
            nacional = self.repository.get(
                f"series:nacional:{normalized_periodo}"
            )
            if nacional is None:
                raise ComparacionNotFoundError(
                    "Faltan agregados del tablero para el período "
                    f"'{normalized_periodo}'. Ejecute la consolidación del tablero."
                )
            add_series("nacional", "Nacional", nacional)
            kpis.append(
                _kpi_item(
                    "nacional",
                    "Nacional",
                    self.kpi_service.get(normalized_periodo),
                )
            )

        for code in codes:
            document = self.repository.get(
                f"series:departamento:{code}:{normalized_periodo}"
            )
            if document is None:
                raise ComparacionNotFoundError(
                    "Faltan agregados del tablero para el departamento "
                    f"'{code}'. Ejecute la consolidación del tablero."
                )
            add_series(code, known[code], document)
            entry = next(
                (item for item in ranking if item["codigo"] == code), None
            )
            if entry is not None:
                kpis.append(
                    {
                        "clave": code,
                        "nombre": entry["nombre"],
                        "casos": entry["casos"],
                        "fallecidos": entry["fallecidos"],
                        "tasa_letalidad": entry["tasa_letalidad"],
                    }
                )
            else:
                kpis.append(
                    _kpi_item(
                        code,
                        known[code],
                        {
                            "casos_confirmados": 0,
                            "fallecidos": 0,
                            "tasa_letalidad": 0.0,
                        },
                    )
                )

        return {
            "tipo": "territorios",
            "granularidad": granularidad,
            "fechas": fechas or [],
            "fechas_largas": fechas_largas or [],
            "series": series,
            "kpis": kpis,
            "demografia": [],
            "territorios": ranking,
            "departamento": None,
            "periodo": normalized_periodo,
        }


def get_comparacion_service() -> ComparacionService:
    """Proveedor de dependencia para FastAPI."""

    return ComparacionService()
