"""Servicio de predicción de tendencias epidemiológicas con Machine Learning (Random Forest)."""

from __future__ import annotations

import math
from collections import OrderedDict
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .dashboard import (
    DashboardRepository,
    DashboardRepositoryProtocol,
    DepartamentoNotFoundError,
)
from .kpis import KpiService, get_kpi_service
from .projections import (
    ProyeccionNotFoundError,
    ProyeccionValidationError,
    _moving_average,
    _normalize_departamento,
)

HORIZONTES_ML_VALIDOS = frozenset({14, 30, 60, 90, 180, 365})
MIN_VENTANA_LAGS = 7
MAX_VENTANA_LAGS = 30
MIN_ESTIMATORS = 20
MAX_ESTIMATORS = 500
MIN_MAX_DEPTH = 3
MAX_MAX_DEPTH = 30
Z_80 = 1.2815515655
_CACHE_MAX_SIZE = 64

_FEATURE_LABELS: dict[str, str] = {
    "lag_1": "Casos del día anterior (t-1)",
    "lag_2": "Casos hace 2 días (t-2)",
    "lag_3": "Casos hace 3 días (t-3)",
    "lag_7": "Rezago semanal (t-7)",
    "lag_ventana": "Rezago de ventana larga",
    "ma_7": "Promedio móvil 7 días",
    "ma_ventana": "Promedio móvil de ventana",
    "std_7": "Volatilidad reciente (7 días)",
    "tendencia_7d": "Impulso de tendencia (7d vs ventana)",
    "delta_1d": "Variación diaria (t-1 vs t-2)",
    "dia_semana": "Estacionalidad semanal (día)",
    "mes": "Estacionalidad mensual",
}

_MODEL_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_CACHE_LOCK = Lock()


def clear_ml_projection_cache() -> None:
    """Limpia la caché en memoria de predicciones ML."""

    with _CACHE_LOCK:
        _MODEL_CACHE.clear()


def _parse_cutoff(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    raise ProyeccionNotFoundError("La fecha de corte de la proyección no es válida.")


def _extract_series_daily_totals(document: dict[str, Any]) -> dict[str, int]:
    """Extrae totales diarios por fecha ISO desde un documento ``series:*``."""

    if document.get("granularidad") != "diaria":
        return {}
    dates = document.get("fechas") or []
    series_list = document.get("series") or []
    if not dates or not series_list:
        return {}

    totals = [0] * len(dates)
    for item in series_list:
        values = item.get("valores") or []
        for idx in range(min(len(dates), len(values))):
            try:
                totals[idx] += max(0, int(values[idx]))
            except (TypeError, ValueError):
                continue

    return {
        str(date_str)[:10]: totals[idx]
        for idx, date_str in enumerate(dates)
        if date_str
    }


def _fill_daily_gaps(
    date_map: dict[str, int],
    cutoff: date,
) -> tuple[list[date], list[int]]:
    """Ordena la serie diaria y rellena huecos de calendario hasta el corte."""

    if not date_map:
        return [], []
    cutoff_iso = cutoff.isoformat()
    filtered = {k: max(0, int(v)) for k, v in date_map.items() if k <= cutoff_iso}
    if not filtered:
        return [], []

    min_date = date.fromisoformat(min(filtered))
    total_days = (cutoff - min_date).days + 1
    if total_days > 2500:
        min_date = cutoff - timedelta(days=2499)
        total_days = 2500

    dates: list[date] = []
    values: list[int] = []
    for offset in range(total_days):
        current = min_date + timedelta(days=offset)
        dates.append(current)
        values.append(filtered.get(current.isoformat(), 0))
    return dates, values


def _build_feature_row(
    history: list[float],
    idx: int,
    target_date: date,
    lag_window: int,
) -> list[float]:
    """Construye el vector causal de características para el índice ``idx``."""

    lag_1 = float(history[idx - 1])
    lag_2 = float(history[idx - 2]) if idx >= 2 else lag_1
    lag_3 = float(history[idx - 3]) if idx >= 3 else lag_2
    lag_7 = float(history[idx - 7]) if idx >= 7 else lag_3
    lag_w = float(history[idx - lag_window]) if idx >= lag_window else lag_7

    win_7 = history[max(0, idx - 7) : idx]
    win_long = history[max(0, idx - lag_window) : idx]
    ma_7 = float(sum(win_7) / len(win_7))
    ma_long = float(sum(win_long) / len(win_long))
    variance = sum((v - ma_7) ** 2 for v in win_7) / len(win_7)
    std_7 = math.sqrt(max(0.0, variance))

    momentum = (ma_7 - ma_long) / (ma_long + 1.0)
    delta_1 = lag_1 - lag_2

    dow = target_date.weekday()
    month = target_date.month
    dow_angle = 2.0 * math.pi * dow / 7.0
    month_angle = 2.0 * math.pi * (month - 1) / 12.0

    return [
        lag_1,
        lag_2,
        lag_3,
        lag_7,
        lag_w,
        ma_7,
        ma_long,
        std_7,
        momentum,
        delta_1,
        math.sin(dow_angle),
        math.cos(dow_angle),
        math.sin(month_angle),
        math.cos(month_angle),
    ]


_FEATURE_NAMES = [
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_7",
    "lag_ventana",
    "ma_7",
    "ma_ventana",
    "std_7",
    "tendencia_7d",
    "delta_1d",
    "dia_semana_sin",
    "dia_semana_cos",
    "mes_sin",
    "mes_cos",
]


def _build_training_matrix(
    dates: list[date],
    values: list[int],
    lag_window: int,
) -> tuple[np.ndarray, np.ndarray, int]:
    """Construye la matriz supervisada (X, y) respetando el orden temporal."""

    lookback = max(lag_window, 7)
    if len(values) <= lookback + 4:
        lookback = max(3, min(lookback, len(values) // 2))

    rows: list[list[float]] = []
    targets: list[float] = []
    history = [float(v) for v in values]

    for idx in range(lookback, len(values)):
        rows.append(_build_feature_row(history, idx, dates[idx], lag_window))
        targets.append(float(values[idx]))

    return np.asarray(rows, dtype=np.float64), np.asarray(targets, dtype=np.float64), lookback


def _recursive_predict(
    model: Any,
    seed_values: list[int],
    start_date: date,
    steps: int,
    lag_window: int,
    collect_trees: bool = False,
) -> tuple[list[float], list[float], list[float]]:
    """Predice ``steps`` días hacia adelante de forma autorregresiva."""

    history = [float(v) for v in seed_values]
    preds: list[float] = []
    tree_p10: list[float] = []
    tree_p90: list[float] = []

    estimators = getattr(model, "estimators_", None) if collect_trees else None

    for step in range(steps):
        target_date = start_date + timedelta(days=step)
        idx = len(history)
        x_row = np.asarray(
            [_build_feature_row(history, idx, target_date, lag_window)],
            dtype=np.float64,
        )
        pred = max(0.0, float(model.predict(x_row)[0]))
        preds.append(pred)

        if estimators:
            tree_preds = np.asarray(
                [max(0.0, float(tree.predict(x_row)[0])) for tree in estimators],
                dtype=np.float64,
            )
            tree_p10.append(float(np.percentile(tree_preds, 10)))
            tree_p90.append(float(np.percentile(tree_preds, 90)))
        else:
            tree_p10.append(pred)
            tree_p90.append(pred)

        history.append(pred)

    return preds, tree_p10, tree_p90


def _compute_metrics(actual: list[float], predicted: list[float]) -> dict[str, Any]:
    """Calcula MAE, RMSE, sMAPE y R² entre observado y predicho."""

    n = min(len(actual), len(predicted))
    if n == 0:
        return {"mae": 0.0, "rmse": 0.0, "smape": None, "r2": None}

    y_true = np.asarray(actual[:n], dtype=np.float64)
    y_pred = np.asarray(predicted[:n], dtype=np.float64)
    errors = y_pred - y_true
    abs_errors = np.abs(errors)

    mae = float(np.mean(abs_errors))
    rmse = float(np.sqrt(np.mean(errors ** 2)))

    denom = np.abs(y_true) + np.abs(y_pred)
    nonzero = denom > 0
    smape = (
        float(np.mean(2.0 * abs_errors[nonzero] / denom[nonzero] * 100.0))
        if np.any(nonzero)
        else 0.0
    )

    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    if ss_tot > 1e-9:
        ss_res = float(np.sum(errors ** 2))
        r2 = max(-1.0, min(1.0, 1.0 - ss_res / ss_tot))
    else:
        r2 = 1.0 if rmse < 1e-6 else 0.0

    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "smape": round(smape, 2),
        "r2": round(r2, 4),
    }


def _aggregate_feature_importances(
    model: RandomForestRegressor,
    lag_window: int,
) -> list[dict[str, Any]]:
    """Agrupa las importancias de características con etiquetas legibles."""

    raw = np.asarray(model.feature_importances_, dtype=np.float64)
    grouped: dict[str, float] = {}
    for name, value in zip(_FEATURE_NAMES, raw):
        if name.startswith("dia_semana_"):
            key = "dia_semana"
        elif name.startswith("mes_"):
            key = "mes"
        else:
            key = name
        grouped[key] = grouped.get(key, 0.0) + float(value)

    total = sum(grouped.values()) or 1.0
    items: list[dict[str, Any]] = []
    for key, val in grouped.items():
        if key == "lag_ventana":
            label = f"Rezago ventana (t-{lag_window})"
        elif key == "ma_ventana":
            label = f"Promedio móvil {lag_window} días"
        else:
            label = _FEATURE_LABELS.get(key, key)
        items.append(
            {
                "variable": key,
                "etiqueta": label,
                "importancia": round(val / total * 100.0, 2),
            }
        )
    items.sort(key=lambda item: item["importancia"], reverse=True)
    return items


def _smooth_forecast_7d(
    historical: list[int],
    predicted: list[float],
) -> list[float]:
    """Calcula el promedio móvil 7d continuo sobre la transición histórico -> futuro."""

    tail = [float(v) for v in historical[-6:]]
    combined = tail + [float(v) for v in predicted]
    offset = len(tail)
    smoothed: list[float] = []
    for idx in range(offset, len(combined)):
        window = combined[max(0, idx - 6) : idx + 1]
        smoothed.append(round(sum(window) / len(window), 2))
    return smoothed


def _create_rf(n_estimators: int, max_depth: int | None) -> RandomForestRegressor:
    return RandomForestRegressor(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )


class MLProyeccionService:
    """Entrena y evalúa modelos Random Forest para predicción de tendencias."""

    def __init__(
        self,
        repository: DashboardRepositoryProtocol | None = None,
        kpi_service: KpiService | None = None,
        use_cache: bool = True,
    ) -> None:
        self.repository = repository or DashboardRepository()
        self.kpi_service = kpi_service or get_kpi_service()
        self.use_cache = use_cache

    def _validate_params(
        self,
        periodo: str | None,
        departamento: str | None,
        horizonte: int,
        n_estimators: int,
        max_depth: int | None,
        ventana_lags: int,
    ) -> tuple[str, str | None, int | None]:
        normalized_periodo = self.kpi_service.normalize_periodo(periodo)
        normalized_departamento = _normalize_departamento(departamento)

        if horizonte not in HORIZONTES_ML_VALIDOS:
            raise ProyeccionValidationError(
                "El horizonte ML debe ser 14, 30, 60, 90, 180 o 365 días."
            )
        if not MIN_ESTIMATORS <= n_estimators <= MAX_ESTIMATORS:
            raise ProyeccionValidationError(
                f"El número de árboles debe estar entre {MIN_ESTIMATORS} y {MAX_ESTIMATORS}."
            )

        resolved_depth: int | None = None if max_depth in (None, 0) else int(max_depth)
        if resolved_depth is not None and not MIN_MAX_DEPTH <= resolved_depth <= MAX_MAX_DEPTH:
            raise ProyeccionValidationError(
                f"La profundidad máxima debe ser 0 (sin límite) o estar entre {MIN_MAX_DEPTH} y {MAX_MAX_DEPTH}."
            )
        if not MIN_VENTANA_LAGS <= ventana_lags <= MAX_VENTANA_LAGS:
            raise ProyeccionValidationError(
                f"La ventana de rezagos debe estar entre {MIN_VENTANA_LAGS} y {MAX_VENTANA_LAGS} días."
            )

        return normalized_periodo, normalized_departamento, resolved_depth

    def _load_documents(
        self,
        normalized_periodo: str,
        normalized_departamento: str | None,
    ) -> dict[str, Any]:
        if normalized_departamento:
            doc_id = (
                f"proyeccion:departamento:"
                f"{normalized_departamento}:{normalized_periodo}"
            )
        else:
            doc_id = f"proyeccion:nacional:{normalized_periodo}"

        document = self.repository.get(doc_id)
        if document is None:
            if normalized_departamento:
                territories = self.repository.get(f"territorios:{normalized_periodo}")
                if territories is not None:
                    known = {
                        str(item.get("codigo"))
                        for item in territories.get("departamentos", [])
                    }
                    if normalized_departamento not in known:
                        raise DepartamentoNotFoundError(
                            "El departamento solicitado no existe en el dataset."
                        )
            raise ProyeccionNotFoundError(
                "No hay base de proyección para el período "
                f"'{normalized_periodo}'. Ejecute la consolidación del tablero."
            )
        return document

    def _gather_daily_history(
        self,
        document: dict[str, Any],
        normalized_departamento: str | None,
        cutoff: date,
    ) -> tuple[list[date], list[int]]:
        """Reúne la mayor serie diaria disponible hasta ``cutoff`` sin fuga futura."""

        date_map: dict[str, int] = {}
        target_year = document.get("anio")
        max_year = int(target_year) if target_year is not None else cutoff.year

        for year in range(2020, max_year + 1):
            if normalized_departamento:
                series_id = f"series:departamento:{normalized_departamento}:{year}"
            else:
                series_id = f"series:nacional:{year}"
            series_doc = self.repository.get(series_id)
            if series_doc:
                date_map.update(_extract_series_daily_totals(series_doc))

        base = document.get("base") or {}
        base_dates = base.get("fechas") or []
        base_values = base.get("casos_diarios") or []
        for date_str, val in zip(base_dates, base_values):
            try:
                date_map[str(date_str)[:10]] = max(0, int(val))
            except (TypeError, ValueError):
                continue

        return _fill_daily_gaps(date_map, cutoff)

    def predict(
        self,
        periodo: str | None = None,
        departamento: str | None = None,
        horizonte: int = 30,
        n_estimators: int = 150,
        max_depth: int | None = 12,
        ventana_lags: int = 14,
    ) -> dict[str, Any]:
        """Entrena Random Forest, valida temporalmente y genera la predicción."""

        normalized_periodo, normalized_departamento, resolved_depth = self._validate_params(
            periodo=periodo,
            departamento=departamento,
            horizonte=horizonte,
            n_estimators=n_estimators,
            max_depth=max_depth,
            ventana_lags=ventana_lags,
        )

        document = self._load_documents(normalized_periodo, normalized_departamento)
        cutoff = _parse_cutoff(document.get("fecha_corte"))

        cache_key = (
            normalized_periodo,
            normalized_departamento,
            horizonte,
            n_estimators,
            resolved_depth,
            ventana_lags,
            cutoff.isoformat(),
        )
        if self.use_cache:
            with _CACHE_LOCK:
                cached = _MODEL_CACHE.get(cache_key)
                if cached is not None:
                    _MODEL_CACHE.move_to_end(cache_key)
                    return cached

        dates, values = self._gather_daily_history(
            document, normalized_departamento, cutoff
        )
        if not values:
            raise ProyeccionNotFoundError(
                "No hay serie histórica suficiente para entrenar el modelo ML."
            )

        base = dict(document.get("base", {}))
        base_avg_7d = float(base.get("promedio_7d_actual") or 0.0)
        if base_avg_7d <= 0 and values:
            recent = values[-7:]
            base_avg_7d = round(sum(recent) / len(recent), 2)

        forecast_dates = [
            (cutoff + timedelta(days=step)).isoformat()
            for step in range(1, horizonte + 1)
        ]

        # Caso degenerado: serie completamente en cero.
        if sum(values) == 0:
            payload = self._build_zero_payload(
                document=document,
                cutoff=cutoff,
                dates=dates,
                values=values,
                forecast_dates=forecast_dates,
                horizonte=horizonte,
                n_estimators=n_estimators,
                resolved_depth=resolved_depth,
                ventana_lags=ventana_lags,
            )
            return payload

        effective_lag = min(ventana_lags, max(7, len(values) // 3))
        X_all, y_all, _lookback = _build_training_matrix(dates, values, effective_lag)

        # Fallback si la serie histórica es extremadamente corta (< 12 muestras supervisadas).
        if len(X_all) < 12:
            payload = self._build_short_series_payload(
                document=document,
                cutoff=cutoff,
                dates=dates,
                values=values,
                forecast_dates=forecast_dates,
                horizonte=horizonte,
                base_avg_7d=base_avg_7d,
                n_estimators=n_estimators,
                resolved_depth=resolved_depth,
                ventana_lags=effective_lag,
            )
            return payload

        # 1. Validación temporal (holdout estricto sin fuga futura).
        val_size = min(14, max(7, len(X_all) // 5))
        if len(X_all) - val_size < 8:
            val_size = max(3, len(X_all) // 4)

        split_idx = len(values) - val_size
        X_train = X_all[:-val_size]
        y_train = y_all[:-val_size]
        val_dates = dates[split_idx:]
        val_actual = [float(v) for v in values[split_idx:]]
        seed_train = values[:split_idx]

        rf_val = _create_rf(n_estimators=n_estimators, max_depth=resolved_depth)
        rf_val.fit(X_train, y_train)
        rf_val_preds, _, _ = _recursive_predict(
            rf_val, seed_train, val_dates[0], val_size, effective_lag, collect_trees=False
        )
        rf_metrics = _compute_metrics(val_actual, rf_val_preds)

        # Baseline 1: Regresión Ridge sobre las mismas características.
        ridge_val = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
        ridge_val.fit(X_train, y_train)
        ridge_val_preds, _, _ = _recursive_predict(
            ridge_val, seed_train, val_dates[0], val_size, effective_lag, collect_trees=False
        )
        ridge_metrics = _compute_metrics(val_actual, ridge_val_preds)

        # Baseline 2: Persistencia por promedio móvil 7d previo al corte de validación.
        naive_level = float(sum(seed_train[-7:]) / min(7, len(seed_train)))
        naive_preds = [round(naive_level, 2)] * val_size
        naive_metrics = _compute_metrics(val_actual, naive_preds)

        # 2. Entrenamiento final sobre el 100% de la serie pre-corte.
        rf_final = _create_rf(n_estimators=n_estimators, max_depth=resolved_depth)
        rf_final.fit(X_all, y_all)

        raw_preds, tree_p10, tree_p90 = _recursive_predict(
            rf_final,
            values,
            cutoff + timedelta(days=1),
            horizonte,
            effective_lag,
            collect_trees=True,
        )

        val_rmse = float(rf_metrics["rmse"])
        predichos = [round(p, 2) for p in raw_preds]
        tendencia_suavizada = _smooth_forecast_7d(values, predichos)

        lower_band: list[float] = []
        upper_band: list[float] = []
        for idx, pred in enumerate(predichos):
            horizon_scale = math.sqrt(1.0 + (idx + 1) / 30.0)
            residual_margin = Z_80 * val_rmse * horizon_scale * 0.65
            low = max(0.0, min(tree_p10[idx], pred - residual_margin))
            high = max(tree_p90[idx], pred + residual_margin)
            lower_band.append(round(low, 2))
            upper_band.append(round(high, 2))

        importances = _aggregate_feature_importances(rf_final, effective_lag)

        # 3. Backtest post-corte cuando existe observado_posterior (2020-2023).
        observed = document.get("observado_posterior")
        backtest_ml = self._build_post_cutoff_backtest(
            observed=observed,
            horizonte=horizonte,
            predichos=predichos,
        )

        # 4. Análisis ejecutivo para el analista.
        analisis = self._build_trend_analysis(
            base_avg_7d=base_avg_7d,
            predichos=predichos,
            tendencia_suavizada=tendencia_suavizada,
            forecast_dates=forecast_dates,
            rf_metrics=rf_metrics,
            training_days=len(values),
        )

        # Historial reciente para graficar (últimos 28 días hasta el corte).
        preview_days = min(28, len(values))
        hist_dates = [d.isoformat() for d in dates[-preview_days:]]
        hist_values = values[-preview_days:]
        hist_ma7 = _moving_average(values, 7)[-preview_days:]

        comparativa_modelos = [
            {
                "id": "random_forest",
                "nombre": "Random Forest Regressor",
                "es_principal": True,
                **rf_metrics,
            },
            {
                "id": "ridge",
                "nombre": "Regresión Lineal (Ridge)",
                "es_principal": False,
                **ridge_metrics,
            },
            {
                "id": "media_movil",
                "nombre": "Baseline Media Móvil 7d",
                "es_principal": False,
                **naive_metrics,
            },
        ]
        best_model = min(comparativa_modelos, key=lambda item: item["rmse"])["id"]

        payload = {
            "modelo": {
                "algoritmo": "RandomForestRegressor",
                "nombre": "Random Forest (Scikit-Learn)",
                "n_estimators": n_estimators,
                "max_depth": resolved_depth,
                "ventana_lags": effective_lag,
                "dias_entrenamiento": len(values),
                "muestras_entrenamiento": int(len(X_all)),
                "caracteristicas": len(_FEATURE_NAMES),
            },
            "periodo": str(document.get("periodo", "anual")),
            "anio": document.get("anio"),
            "departamento": document.get("departamento"),
            "fecha_corte": cutoff.isoformat(),
            "horizonte": horizonte,
            "historico_reciente": {
                "fechas": hist_dates,
                "casos_diarios": hist_values,
                "promedio_7d": hist_ma7,
                "promedio_7d_actual": round(base_avg_7d, 2),
            },
            "fechas_prediccion": forecast_dates,
            "predichos": predichos,
            "tendencia_suavizada": tendencia_suavizada,
            "banda_confianza": {
                "inferior": lower_band,
                "superior": upper_band,
            },
            "validacion_temporal": {
                "dias_validacion": val_size,
                "fechas": [d.isoformat() for d in val_dates],
                "observado": [round(v, 2) for v in val_actual],
                "predicho_rf": [round(v, 2) for v in rf_val_preds],
                "predicho_baseline": naive_preds,
                "metricas": rf_metrics,
                "mejor_modelo": best_model,
                "comparativa_modelos": comparativa_modelos,
            },
            "importancia_variables": importances,
            "analisis_tendencia": analisis,
            "backtest_posterior": backtest_ml,
        }

        if self.use_cache:
            with _CACHE_LOCK:
                _MODEL_CACHE[cache_key] = payload
                _MODEL_CACHE.move_to_end(cache_key)
                while len(_MODEL_CACHE) > _CACHE_MAX_SIZE:
                    _MODEL_CACHE.popitem(last=False)

        return payload

    def _build_post_cutoff_backtest(
        self,
        *,
        observed: dict[str, Any] | None,
        horizonte: int,
        predichos: list[float],
    ) -> dict[str, Any] | None:
        if not observed or not observed.get("fechas"):
            return None
        observed_values = [
            max(0, int(v)) for v in observed.get("casos_diarios", [])
        ]
        days = min(horizonte, len(observed["fechas"]), len(observed_values))
        if days <= 0:
            return None

        actual = [float(v) for v in observed_values[:days]]
        projected = [float(v) for v in predichos[:days]]
        metrics = _compute_metrics(actual, projected)
        actual_total = int(sum(observed_values[:days]))
        projected_total = round(sum(projected), 2)
        deviation = (
            round((projected_total - actual_total) / actual_total * 100.0, 2)
            if actual_total > 0
            else None
        )
        return {
            "fechas": observed["fechas"][:days],
            "observado": [int(v) for v in observed_values[:days]],
            "predicho": [round(v, 2) for v in projected],
            "mae": metrics["mae"],
            "rmse": metrics["rmse"],
            "smape": metrics["smape"],
            "observado_total": actual_total,
            "predicho_total": projected_total,
            "desviacion_total": deviation,
            "dias_comparados": days,
        }

    def _build_trend_analysis(
        self,
        *,
        base_avg_7d: float,
        predichos: list[float],
        tendencia_suavizada: list[float],
        forecast_dates: list[str],
        rf_metrics: dict[str, Any],
        training_days: int,
    ) -> dict[str, Any]:
        end_avg_7d = tendencia_suavizada[-1] if tendencia_suavizada else 0.0
        mid_idx = min(13, len(tendencia_suavizada) - 1)
        mid_avg_7d = tendencia_suavizada[mid_idx] if tendencia_suavizada else 0.0

        if base_avg_7d > 0:
            variacion = round((end_avg_7d - base_avg_7d) / base_avg_7d * 100.0, 2)
        elif end_avg_7d > 0:
            variacion = 100.0
        else:
            variacion = 0.0

        if variacion > 5.0:
            direccion = "creciente"
        elif variacion < -5.0:
            direccion = "decreciente"
        else:
            direccion = "estable"

        peak_idx = max(range(len(predichos)), key=lambda i: predichos[i])
        peak_val = round(predichos[peak_idx])
        peak_date = forecast_dates[peak_idx]
        total_predicho = round(sum(predichos))
        promedio_diario = round(sum(predichos) / len(predichos), 2)

        smape = rf_metrics.get("smape")
        r2 = rf_metrics.get("r2")
        if training_days >= 120 and (smape is None or smape <= 35.0) and (r2 is None or r2 >= 0.4):
            confianza = "alta"
        elif training_days >= 45 and (smape is None or smape <= 65.0):
            confianza = "media"
        else:
            confianza = "baja"

        resumen = (
            f"El modelo Random Forest proyecta una tendencia {direccion} "
            f"({variacion:+.1f}% respecto al promedio móvil actual de {base_avg_7d:.1f} casos/día), "
            f"con un acumulado estimado de {total_predicho:,} casos en el horizonte."
        )

        return {
            "direccion": direccion,
            "variacion_porcentual": variacion,
            "promedio_7d_final": round(end_avg_7d, 2),
            "promedio_7d_14d": round(mid_avg_7d, 2),
            "promedio_diario_predicho": promedio_diario,
            "total_acumulado_predicho": total_predicho,
            "pico_predicho": peak_val,
            "fecha_pico_predicho": peak_date,
            "nivel_confianza": confianza,
            "resumen_analista": resumen,
        }

    def _build_zero_payload(
        self,
        *,
        document: dict[str, Any],
        cutoff: date,
        dates: list[date],
        values: list[int],
        forecast_dates: list[str],
        horizonte: int,
        n_estimators: int,
        resolved_depth: int | None,
        ventana_lags: int,
    ) -> dict[str, Any]:
        zeros = [0.0] * horizonte
        preview_days = min(28, len(values))
        return {
            "modelo": {
                "algoritmo": "RandomForestRegressor",
                "nombre": "Random Forest (Scikit-Learn)",
                "n_estimators": n_estimators,
                "max_depth": resolved_depth,
                "ventana_lags": ventana_lags,
                "dias_entrenamiento": len(values),
                "muestras_entrenamiento": 0,
                "caracteristicas": len(_FEATURE_NAMES),
            },
            "periodo": str(document.get("periodo", "anual")),
            "anio": document.get("anio"),
            "departamento": document.get("departamento"),
            "fecha_corte": cutoff.isoformat(),
            "horizonte": horizonte,
            "historico_reciente": {
                "fechas": [d.isoformat() for d in dates[-preview_days:]],
                "casos_diarios": values[-preview_days:],
                "promedio_7d": [0.0] * preview_days,
                "promedio_7d_actual": 0.0,
            },
            "fechas_prediccion": forecast_dates,
            "predichos": zeros,
            "tendencia_suavizada": zeros,
            "banda_confianza": {"inferior": zeros, "superior": zeros},
            "validacion_temporal": {
                "dias_validacion": 0,
                "fechas": [],
                "observado": [],
                "predicho_rf": [],
                "predicho_baseline": [],
                "metricas": {"mae": 0.0, "rmse": 0.0, "smape": 0.0, "r2": 1.0},
                "mejor_modelo": "random_forest",
                "comparativa_modelos": [],
            },
            "importancia_variables": [],
            "analisis_tendencia": {
                "direccion": "estable",
                "variacion_porcentual": 0.0,
                "promedio_7d_final": 0.0,
                "promedio_7d_14d": 0.0,
                "promedio_diario_predicho": 0.0,
                "total_acumulado_predicho": 0,
                "pico_predicho": 0,
                "fecha_pico_predicho": forecast_dates[0],
                "nivel_confianza": "baja",
                "resumen_analista": "Sin casos positivos registrados en la serie histórica; el modelo mantiene la proyección en cero.",
            },
            "backtest_posterior": self._build_post_cutoff_backtest(
                observed=document.get("observado_posterior"),
                horizonte=horizonte,
                predichos=zeros,
            ),
        }

    def _build_short_series_payload(
        self,
        *,
        document: dict[str, Any],
        cutoff: date,
        dates: list[date],
        values: list[int],
        forecast_dates: list[str],
        horizonte: int,
        base_avg_7d: float,
        n_estimators: int,
        resolved_depth: int | None,
        ventana_lags: int,
    ) -> dict[str, Any]:
        level = round(base_avg_7d, 2)
        predichos = [level] * horizonte
        smoothed = _smooth_forecast_7d(values, predichos)
        margin = round(max(1.0, math.sqrt(max(level, 1.0)) * Z_80), 2)
        lower = [max(0.0, round(level - margin, 2)) for _ in predichos]
        upper = [round(level + margin, 2) for _ in predichos]
        preview_days = min(28, len(values))

        return {
            "modelo": {
                "algoritmo": "RandomForestRegressor",
                "nombre": "Random Forest (Scikit-Learn)",
                "n_estimators": n_estimators,
                "max_depth": resolved_depth,
                "ventana_lags": ventana_lags,
                "dias_entrenamiento": len(values),
                "muestras_entrenamiento": 0,
                "caracteristicas": len(_FEATURE_NAMES),
            },
            "periodo": str(document.get("periodo", "anual")),
            "anio": document.get("anio"),
            "departamento": document.get("departamento"),
            "fecha_corte": cutoff.isoformat(),
            "horizonte": horizonte,
            "historico_reciente": {
                "fechas": [d.isoformat() for d in dates[-preview_days:]],
                "casos_diarios": values[-preview_days:],
                "promedio_7d": _moving_average(values, 7)[-preview_days:],
                "promedio_7d_actual": round(base_avg_7d, 2),
            },
            "fechas_prediccion": forecast_dates,
            "predichos": predichos,
            "tendencia_suavizada": smoothed,
            "banda_confianza": {"inferior": lower, "superior": upper},
            "validacion_temporal": {
                "dias_validacion": 0,
                "fechas": [],
                "observado": [],
                "predicho_rf": [],
                "predicho_baseline": [],
                "metricas": {"mae": 0.0, "rmse": 0.0, "smape": None, "r2": None},
                "mejor_modelo": "media_movil",
                "comparativa_modelos": [],
            },
            "importancia_variables": [],
            "analisis_tendencia": {
                "direccion": "estable",
                "variacion_porcentual": 0.0,
                "promedio_7d_final": level,
                "promedio_7d_14d": level,
                "promedio_diario_predicho": level,
                "total_acumulado_predicho": round(sum(predichos)),
                "pico_predicho": round(level),
                "fecha_pico_predicho": forecast_dates[0],
                "nivel_confianza": "baja",
                "resumen_analista": (
                    f"Serie histórica muy corta ({len(values)} días); se proyecta persistencia "
                    f"basada en promedio móvil de 7 días ({level:.1f} casos/día)."
                ),
            },
            "backtest_posterior": self._build_post_cutoff_backtest(
                observed=document.get("observado_posterior"),
                horizonte=horizonte,
                predichos=predichos,
            ),
        }


def get_ml_proyeccion_service() -> MLProyeccionService:
    """Proveedor de dependencia para FastAPI."""

    return MLProyeccionService()
