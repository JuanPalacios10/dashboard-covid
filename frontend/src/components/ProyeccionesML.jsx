import LinesChart from './charts/LinesChart.jsx';
import Card from './ui/Card.jsx';
import { dLong, dShort, dec, fmt, pct } from '../utils/format.js';

const HORIZONTES_ML = [14, 30, 60, 90, 180, 365];
const DEPTH_OPTIONS = [
  [6, '6 niveles'],
  [10, '10 niveles'],
  [12, '12 niveles (estándar)'],
  [16, '16 niveles'],
  [24, '24 niveles'],
  [0, 'Sin límite'],
];

const parseDate = (value) => new Date(`${value}T00:00:00`);

const TREND_LABELS = {
  creciente: 'Tendencia creciente',
  decreciente: 'Tendencia decreciente',
  estable: 'Tendencia estable',
};

function exportMlCsv(mlData, terrName, anio) {
  if (!mlData?.fechas_prediccion?.length) return;
  const posteriorMap = new Map();
  if (mlData.backtest_posterior?.fechas) {
    mlData.backtest_posterior.fechas.forEach((f, idx) => {
      posteriorMap.set(f, mlData.backtest_posterior.observado[idx] ?? '');
    });
  }

  const rows = [
    [
      'fecha',
      'prediccion_diaria_rf',
      'tendencia_suavizada_7d',
      'banda_inferior',
      'banda_superior',
      'observado_posterior',
    ].join(','),
  ];

  mlData.fechas_prediccion.forEach((fecha, idx) => {
    rows.push(
      [
        fecha,
        mlData.predichos[idx] ?? 0,
        mlData.tendencia_suavizada[idx] ?? 0,
        mlData.banda_confianza.inferior[idx] ?? 0,
        mlData.banda_confianza.superior[idx] ?? 0,
        posteriorMap.has(fecha) ? posteriorMap.get(fecha) : '',
      ].join(','),
    );
  });

  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  const slug = String(terrName || 'nacional')
    .toLowerCase()
    .replace(/\s+/g, '-');
  link.href = url;
  link.download = `prediccion-random-forest-${slug}-${anio}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export default function ProyeccionesML({
  mlData,
  loading,
  error,
  anio,
  terrName,
  mlParams,
  setMlParams,
  onResetParams,
}) {
  if (!mlData && loading) {
    return (
      <Card className="span2" title="Entrenando modelo Random Forest">
        <p className="note">
          Construyendo características temporales y validando el modelo de Machine Learning…
        </p>
      </Card>
    );
  }

  if (!mlData && error) {
    return (
      <Card className="span2" title="Predicción ML no disponible">
        <p className="note" role="alert">
          {error}
        </p>
      </Card>
    );
  }

  if (!mlData) {
    return (
      <Card className="span2" title="Predicción ML no disponible">
        <p className="note">No hay serie histórica suficiente para entrenar el modelo.</p>
      </Card>
    );
  }

  const updateParam = (patch) =>
    setMlParams((current) => ({ ...current, ...patch }));

  const hist = mlData.historico_reciente;
  const histDates = hist.fechas;
  const forecastDates = mlData.fechas_prediccion;
  const allDates = [...histDates, ...forecastDates];
  const short = allDates.map((value) => dShort(parseDate(value)));
  const long = allDates.map((value) => dLong(parseDate(value)));
  const histLen = histDates.length;
  const predLen = forecastDates.length;

  const lastHistDaily = hist.casos_diarios[histLen - 1] ?? 0;
  const lastHistAvg = hist.promedio_7d[histLen - 1] ?? 0;

  const posteriorMap = new Map();
  if (mlData.backtest_posterior?.fechas) {
    mlData.backtest_posterior.fechas.forEach((f, idx) => {
      posteriorMap.set(f, mlData.backtest_posterior.observado[idx] ?? null);
    });
  }
  const posteriorValues = forecastDates.map((f) =>
    posteriorMap.has(f) ? posteriorMap.get(f) : null,
  );

  const mainSeries = [
    {
      name: 'Observado diario',
      color: 'var(--muted)',
      values: [...hist.casos_diarios, ...Array(predLen).fill(null)],
      width: 1.3,
      faint: true,
      fmt: (v) => fmt(v),
    },
    {
      name: 'Observado (prom. 7d)',
      color: 'var(--ink2)',
      values: [...hist.promedio_7d, ...Array(predLen).fill(null)],
      width: 2.3,
      fmt: (v) => fmt(v),
    },
    {
      name: 'Random Forest (diario)',
      color: 'var(--teal)',
      values: [...Array(Math.max(0, histLen - 1)).fill(null), lastHistDaily, ...mlData.predichos],
      width: 1.8,
      dash: '4 3',
      fmt: (v) => fmt(v),
    },
    {
      name: 'Tendencia ML (7d)',
      color: 'var(--sim)',
      values: [
        ...Array(Math.max(0, histLen - 1)).fill(null),
        lastHistAvg,
        ...mlData.tendencia_suavizada,
      ],
      width: 2.8,
      end: 'Tendencia ML',
      fmt: (v) => fmt(v),
    },
    mlData.backtest_posterior
      ? {
          name: 'Observado posterior',
          color: 'var(--s-pes)',
          values: [...Array(histLen).fill(null), ...posteriorValues],
          width: 1.8,
          dash: '3 3',
          fmt: (v) => fmt(v),
        }
      : null,
  ].filter(Boolean);

  const confidenceBand = {
    name: 'rf-confianza',
    color: 'var(--teal)',
    opacity: 0.14,
    lower: [...Array(histLen).fill(null), ...mlData.banda_confianza.inferior],
    upper: [...Array(histLen).fill(null), ...mlData.banda_confianza.superior],
  };

  const val = mlData.validacion_temporal;
  const hasValidation = val.dias_validacion > 0 && val.fechas.length >= 2;
  const valShort = (val.fechas ?? []).map((v) => dShort(parseDate(v)));
  const valLong = (val.fechas ?? []).map((v) => dLong(parseDate(v)));
  const valSeries = hasValidation
    ? [
        {
          name: 'Real',
          color: 'var(--ink2)',
          values: val.observado,
          width: 2.4,
          fmt: (v) => fmt(v),
        },
        {
          name: 'Random Forest',
          color: 'var(--teal)',
          values: val.predicho_rf,
          width: 2.4,
          fmt: (v) => fmt(v),
        },
        {
          name: 'Media móvil 7d',
          color: 'var(--muted)',
          values: val.predicho_baseline,
          width: 1.6,
          dash: '4 4',
          fmt: (v) => fmt(v),
        },
      ]
    : [];

  const backtest = mlData.backtest_posterior;
  const hasBacktestChart = backtest && backtest.fechas.length >= 2;
  const btShort = (backtest?.fechas ?? []).map((v) => dShort(parseDate(v)));
  const btLong = (backtest?.fechas ?? []).map((v) => dLong(parseDate(v)));
  const btSeries = hasBacktestChart
    ? [
        {
          name: 'Observado',
          color: 'var(--ink2)',
          values: backtest.observado,
          width: 2.3,
          fmt: (v) => fmt(v),
        },
        {
          name: 'Random Forest',
          color: 'var(--teal)',
          values: backtest.predicho,
          width: 2.2,
          dash: '5 4',
          fmt: (v) => fmt(v),
        },
      ]
    : [];

  const analisis = mlData.analisis_tendencia;
  const modelo = mlData.modelo;
  const fechaCorte = dLong(parseDate(mlData.fecha_corte));
  const peakDate = dLong(parseDate(analisis.fecha_pico_predicho));
  const maxImp = Math.max(
    ...(mlData.importancia_variables ?? []).map((item) => item.importancia),
    1,
  );

  return (
    <>
      <Card
        className="span2"
        title="Modelo predictivo Random Forest"
        sub={`Entrenado con ${fmt(modelo.dias_entrenamiento)} días hasta ${fechaCorte} · ${terrName}`}
        right={
          <div className="proj-header-actions">
            <div className="horizon">
              <label className="flabel" htmlFor="ml-horizonte">
                Horizonte ML
              </label>
              <select
                id="ml-horizonte"
                value={mlParams.horizonte}
                onChange={(e) => updateParam({ horizonte: Number(e.target.value) })}
              >
                {HORIZONTES_ML.map((h) => (
                  <option key={h} value={h}>
                    {h === 365 ? 'Año (365 días)' : `${h} días`}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              className="ml-btn-secondary"
              onClick={() => exportMlCsv(mlData, terrName, anio)}
            >
              Exportar CSV
            </button>
          </div>
        }
      >
        <div className="ml-ctrl">
          <div className="ml-params">
            <div className="sl">
              <div className="row">
                <label htmlFor="ml-trees">Árboles del bosque (n_estimators)</label>
                <output htmlFor="ml-trees" className="num">
                  {mlParams.nEstimators}
                </output>
              </div>
              <input
                id="ml-trees"
                type="range"
                min="20"
                max="350"
                step="10"
                value={mlParams.nEstimators}
                onChange={(e) => updateParam({ nEstimators: Number(e.target.value) })}
              />
              <span className="hint">
                Más árboles reducen la varianza de la predicción y estabilizan las bandas.
              </span>
            </div>

            <div className="sl">
              <div className="row">
                <label htmlFor="ml-lags">Ventana de rezagos (días)</label>
                <output htmlFor="ml-lags" className="num">
                  {mlParams.ventanaLags} d
                </output>
              </div>
              <input
                id="ml-lags"
                type="range"
                min="7"
                max="30"
                step="1"
                value={mlParams.ventanaLags}
                onChange={(e) => updateParam({ ventanaLags: Number(e.target.value) })}
              />
              <span className="hint">
                Historia inmediata usada para extraer promedios móviles, impulsos y rezagos.
              </span>
            </div>

            <div className="ml-field-row">
              <label className="flabel" htmlFor="ml-depth">
                Profundidad máxima
              </label>
              <select
                id="ml-depth"
                value={mlParams.maxDepth}
                onChange={(e) => updateParam({ maxDepth: Number(e.target.value) })}
              >
                {DEPTH_OPTIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div className="ml-actions">
              <button
                type="button"
                className="ml-btn-secondary"
                onClick={onResetParams}
              >
                Restablecer hiperparámetros
              </button>
            </div>
          </div>

          <div className="ml-summary">
            <div className="ml-badges">
              <span className={`ml-trend-pill ${analisis.direccion}`}>
                {TREND_LABELS[analisis.direccion] ?? analisis.direccion} (
                {analisis.variacion_porcentual >= 0 ? '+' : ''}
                {dec(analisis.variacion_porcentual, 1)} %)
              </span>
              <span className={`qbadge ${analisis.nivel_confianza}`}>
                Confianza {analisis.nivel_confianza}
              </span>
            </div>

            <p className="ml-summary-text">{analisis.resumen_analista}</p>

            <div className="projbase">
              <div>
                <span>Acumulado {mlParams.horizonte}d</span>
                <b className="num">{fmt(analisis.total_acumulado_predicho)}</b>
              </div>
              <div>
                <span>Promedio diario</span>
                <b className="num">{dec(analisis.promedio_diario_predicho, 1)}</b>
              </div>
              <div>
                <span>Pico estimado</span>
                <b className="num">{fmt(analisis.pico_predicho)}</b>
              </div>
              <div>
                <span>Fecha pico</span>
                <b>{dShort(parseDate(analisis.fecha_pico_predicho))}</b>
              </div>
              <div>
                <span>R² validación</span>
                <b className="num">
                  {val.metricas.r2 == null ? '—' : dec(val.metricas.r2, 2)}
                </b>
              </div>
            </div>

            <p className="hint" style={{ margin: 0 }}>
              Pico diario esperado el {peakDate}. Variables usadas: {modelo.caracteristicas} características
              causales (rezagos, medias móviles, volatilidad, impulso y estacionalidad).
            </p>
          </div>
        </div>
      </Card>

      <Card
        className="span2"
        title="Predicción de tendencia diaria (Random Forest)"
        sub={`Últimos ${histLen} días observados y proyección ML a ${predLen} días con banda P10–P90 del bosque`}
      >
        <div className="legend">
          <span>
            <i className="sw" style={{ background: 'var(--ink2)' }}></i>Observado (prom. 7d)
          </span>
          <span>
            <i className="sw" style={{ background: 'var(--teal)' }}></i>Random Forest (diario)
          </span>
          <span>
            <i className="sw" style={{ background: 'var(--sim)' }}></i>Tendencia ML (7d)
          </span>
          {mlData.backtest_posterior && (
            <span>
              <i className="sw" style={{ background: 'var(--s-pes)' }}></i>Observado posterior
            </span>
          )}
        </div>
        <LinesChart
          short={short}
          long={long}
          marker={histLen - 1}
          markerLabel="Corte"
          endLabels={true}
          height={290}
          bands={[confidenceBand]}
          series={mainSeries}
          aria={`Predicción de tendencia Random Forest para ${terrName}`}
        />
      </Card>

      <div className="grid2">
        <Card
          title="Validación temporal (Out-of-sample)"
          sub={
            hasValidation
              ? `Evaluación recursiva sobre los últimos ${val.dias_validacion} días previos al corte`
              : 'Serie insuficiente para partición temporal'
          }
        >
          {hasValidation ? (
            <>
              <div className="legend">
                <span>
                  <i className="sw" style={{ background: 'var(--ink2)' }}></i>Real
                </span>
                <span>
                  <i className="sw" style={{ background: 'var(--teal)' }}></i>Random Forest
                </span>
                <span>
                  <i className="sw" style={{ background: 'var(--muted)' }}></i>Media móvil 7d
                </span>
              </div>
              <LinesChart
                short={valShort}
                long={valLong}
                height={210}
                series={valSeries}
                aria="Validación temporal del modelo Random Forest"
              />
              <div className="projmeta num">
                <span>MAE {dec(val.metricas.mae, 1)}</span>
                <span>RMSE {dec(val.metricas.rmse, 1)}</span>
                <span>
                  sMAPE {val.metricas.smape == null ? '—' : pct(val.metricas.smape)}
                </span>
                <span>R² {val.metricas.r2 == null ? '—' : dec(val.metricas.r2, 3)}</span>
              </div>
            </>
          ) : (
            <p className="note">
              Se necesitan al menos 12 muestras supervisadas para ejecutar la validación temporal.
            </p>
          )}
        </Card>

        <Card
          title="Importancia de variables (Random Forest)"
          sub="Contribución relativa de cada señal en los árboles de decisión"
        >
          {mlData.importancia_variables?.length ? (
            <div className="ml-imp-list">
              {mlData.importancia_variables.slice(0, 8).map((item) => (
                <div key={item.variable} className="ml-imp-row">
                  <span className="ml-imp-label" title={item.etiqueta}>
                    {item.etiqueta}
                  </span>
                  <div className="ml-imp-track" aria-hidden="true">
                    <div
                      className="ml-imp-fill"
                      style={{
                        width: `${Math.max(3, (item.importancia / maxImp) * 100)}%`,
                      }}
                    />
                  </div>
                  <span className="ml-imp-val num">{pct(item.importancia, 1)}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="note">
              No se calcularon importancias para esta serie (datos insuficientes o constantes).
            </p>
          )}
        </Card>
      </div>

      <div className="grid2">
        <Card
          title="Comparativa de modelos (Validación)"
          sub="Random Forest frente a regresión lineal Ridge y baseline"
        >
          {val.comparativa_modelos?.length ? (
            <div className="tscroll">
              <table className="tbl num">
                <thead>
                  <tr>
                    <th>Modelo</th>
                    <th>MAE</th>
                    <th>RMSE</th>
                    <th>sMAPE</th>
                    <th>R²</th>
                  </tr>
                </thead>
                <tbody>
                  {val.comparativa_modelos.map((item) => (
                    <tr key={item.id}>
                      <td>
                        {item.nombre}
                        {item.id === val.mejor_modelo && (
                          <span className="ml-winner-tag">Mejor RMSE</span>
                        )}
                      </td>
                      <td>{dec(item.mae, 1)}</td>
                      <td>{dec(item.rmse, 1)}</td>
                      <td>{item.smape == null ? '—' : pct(item.smape)}</td>
                      <td>{item.r2 == null ? '—' : dec(item.r2, 3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="note">Sin comparativa disponible para esta ventana.</p>
          )}
        </Card>

        <Card
          title="Backtest post-corte (ML vs Real)"
          sub={
            backtest
              ? `${backtest.dias_comparados} días posteriores al corte`
              : 'Evaluación sobre futuro observado'
          }
        >
          {hasBacktestChart ? (
            <>
              <div className="legend">
                <span>
                  <i className="sw" style={{ background: 'var(--ink2)' }}></i>Observado
                </span>
                <span>
                  <i className="sw" style={{ background: 'var(--teal)' }}></i>Random Forest
                </span>
              </div>
              <LinesChart
                short={btShort}
                long={btLong}
                height={180}
                series={btSeries}
                aria="Backtest post-corte de Random Forest"
              />
              <div className="projmeta num">
                <span>MAE {dec(backtest.mae, 1)}</span>
                <span>RMSE {dec(backtest.rmse, 1)}</span>
                <span>sMAPE {backtest.smape == null ? '—' : pct(backtest.smape)}</span>
                <span>
                  Desviación{' '}
                  {backtest.desviacion_total == null
                    ? '—'
                    : pct(backtest.desviacion_total)}
                </span>
              </div>
            </>
          ) : backtest ? (
            <div className="projmeta num">
              <span>Días comparados: {backtest.dias_comparados}</span>
              <span>Observado: {fmt(backtest.observado_total)}</span>
              <span>Predicho: {fmt(backtest.predicho_total)}</span>
              <span>MAE: {dec(backtest.mae, 1)}</span>
            </div>
          ) : (
            <p className="note">
              No hay observaciones posteriores al corte en 2024 ni en la vista acumulada.
              Use la validación temporal pre-corte para evaluar la precisión del Random Forest.
            </p>
          )}
        </Card>
      </div>

      <Card
        className="span2"
        title="Tabla de predicción diaria (Random Forest)"
        sub={`Detalle numérico para el horizonte de ${predLen} días`}
      >
        <details>
          <summary>Ver primeros {Math.min(30, predLen)} días predichos en tabla</summary>
          <div className="tscroll">
            <table className="tbl num">
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Predicción RF</th>
                  <th>Tendencia 7d</th>
                  <th>Banda inferior</th>
                  <th>Banda superior</th>
                </tr>
              </thead>
              <tbody>
                {forecastDates.slice(0, 30).map((fecha, idx) => (
                  <tr key={fecha}>
                    <td>{dLong(parseDate(fecha))}</td>
                    <td>{fmt(mlData.predichos[idx])}</td>
                    <td>{dec(mlData.tendencia_suavizada[idx], 1)}</td>
                    <td>{fmt(mlData.banda_confianza.inferior[idx])}</td>
                    <td>{fmt(mlData.banda_confianza.superior[idx])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </Card>
    </>
  );
}
