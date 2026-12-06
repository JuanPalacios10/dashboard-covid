import { useCallback, useEffect, useState } from 'react';
import Card from '../components/ui/Card.jsx';
import { getApiErrorMessage, ingestaApi } from '../utils/api.js';
import { fmt } from '../utils/format.js';

function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('es-CO', {
    dateStyle: 'short',
    timeStyle: 'short',
  });
}

export default function AdminDatos({ token, toast }) {
  const [dataset, setDataset] = useState(null);
  const [estado, setEstado] = useState(null);
  const [manifiestos, setManifiestos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [starting, setStarting] = useState(false);

  const loadAll = useCallback(
    async (signal) => {
      if (!token) return;
      try {
        const [ds, st, mf] = await Promise.all([
          ingestaApi.datasetEstado(token, signal),
          ingestaApi.estado(token, signal),
          ingestaApi.manifiestos(token, 8, signal),
        ]);
        if (signal?.aborted) return;
        setDataset(ds);
        setEstado(st);
        setManifiestos(mf?.manifiestos ?? []);
        setError('');
      } catch (err) {
        if (signal?.aborted) return;
        setError(getApiErrorMessage(err));
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    if (!token) return undefined;

    const controller = new AbortController();

    Promise.all([
      ingestaApi.datasetEstado(token, controller.signal),
      ingestaApi.estado(token, controller.signal),
      ingestaApi.manifiestos(token, 8, controller.signal),
    ])
      .then(([ds, st, mf]) => {
        if (controller.signal.aborted) return;
        setDataset(ds);
        setEstado(st);
        setManifiestos(mf?.manifiestos ?? []);
        setError('');
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(getApiErrorMessage(err));
        setLoading(false);
      });

    return () => controller.abort();
  }, [token]);

  const jobRunning = estado?.job?.estado === 'en_ejecucion';

  useEffect(() => {
    if (!jobRunning || !token) return undefined;
    const timer = setInterval(() => {
      loadAll();
    }, 2500);
    return () => clearInterval(timer);
  }, [jobRunning, token, loadAll]);

  const handleStartIngestion = async () => {
    setStarting(true);
    try {
      const resp = await ingestaApi.iniciar(token, { overwrite: true });
      toast?.(resp.mensaje || 'Ingesta iniciada en segundo plano.');
      await loadAll();
    } catch (err) {
      toast?.(getApiErrorMessage(err));
    } finally {
      setStarting(false);
    }
  };

  const job = estado?.job;
  const ultima = estado?.ultima_ingesta;
  const totales = ultima?.totales;

  return (
    <div className="admin-grid">
      <Card
        title="Estado del dataset"
        sub="Fuentes locales y agregados en MongoDB"
        right={
          <button
            type="button"
            className="admin-btn-secondary"
            onClick={() => loadAll()}
            disabled={loading}
          >
            {loading ? 'Actualizando…' : 'Actualizar'}
          </button>
        }
      >
        {error && (
          <p className="admin-error" role="alert">
            {error}
          </p>
        )}

        {dataset && (
          <div className="admin-form">
            <div className="admin-field">
              <label>Archivo CSV fuente</label>
              <span className={`admin-badge ${dataset.dataset_csv_existe ? 'is-active' : 'is-inactive'}`}>
                {dataset.dataset_csv_existe ? 'Disponible' : 'No encontrado'}
              </span>
            </div>
            <div className="admin-field">
              <label>Capa Parquet procesada</label>
              <span
                className={`admin-badge ${
                  dataset.parquet_procesado_existe ? 'is-active' : 'is-inactive'
                }`}
              >
                {dataset.parquet_procesado_existe ? 'Disponible' : 'Pendiente'}
              </span>
            </div>
            <div className="admin-field">
              <label>Última fecha de corte</label>
              <span className="num">{dataset.fecha_corte || '—'}</span>
            </div>
            <div className="admin-field">
              <label>Última actualización en MongoDB</label>
              <span className="num">{formatDateTime(dataset.actualizado_en)}</span>
            </div>
            <div className="admin-field">
              <label>Períodos cargados</label>
              <span>
                {dataset.periodos_disponibles?.length
                  ? dataset.periodos_disponibles.join(', ')
                  : 'Ninguno'}
              </span>
            </div>
            <button
              type="button"
              className="btn"
              onClick={handleStartIngestion}
              disabled={starting || jobRunning || !dataset.dataset_csv_existe}
              title={
                !dataset.dataset_csv_existe
                  ? 'No se encontró el archivo CSV fuente configurado'
                  : 'Ejecutar ingesta completa y actualizar agregados'
              }
            >
              {jobRunning
                ? 'Ingesta en ejecución…'
                : starting
                  ? 'Iniciando…'
                  : 'Ejecutar ingesta y recargar'}
            </button>
            {job && job.estado !== 'inactivo' && (
              <p className="hint" style={{ margin: 0 }}>
                Estado del proceso: <strong>{job.estado}</strong>
                {job.progreso?.filas_leidas != null
                  ? ` · Filas leídas: ${fmt(job.progreso.filas_leidas)}`
                  : ''}
              </p>
            )}
          </div>
        )}
      </Card>

      <Card
        title="Historial y calidad de ingesta"
        sub={ultima ? `Último lote: ${ultima.run_id}` : 'Sin ejecuciones registradas'}
      >
        {totales && (
          <div className="risk-summary" style={{ marginBottom: 16 }}>
            <div className="risk-stat num">
              <span className="risk-pill is-bajo">Válidas: {fmt(totales.filas_validas ?? 0)}</span>
              <span className="risk-pill is-moderado">
                Duplicadas: {fmt(totales.filas_duplicadas ?? 0)}
              </span>
              <span className="risk-pill is-alto">
                Descartadas: {fmt(totales.filas_descartadas ?? 0)}
              </span>
            </div>
            <div className="risk-meta num">
              Duración: <strong>{ultima.duracion_segundos ?? '—'}s</strong>
            </div>
          </div>
        )}

        {manifiestos.length === 0 ? (
          <p className="hint">No hay manifiestos de ingesta registrados en el directorio procesado.</p>
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Ejecución</th>
                  <th>Estado</th>
                  <th>Finalizado</th>
                  <th>Duración</th>
                  <th>Filas válidas</th>
                </tr>
              </thead>
              <tbody>
                {manifiestos.map((m) => (
                  <tr key={m.run_id}>
                    <td className="num">{m.run_id}</td>
                    <td>
                      <span
                        className={`admin-badge ${
                          m.estado === 'completado' ? 'is-active' : 'is-inactive'
                        }`}
                      >
                        {m.estado}
                      </span>
                    </td>
                    <td className="num">{formatDateTime(m.finalizado_en)}</td>
                    <td className="num">
                      {m.duracion_segundos != null ? `${m.duracion_segundos}s` : '—'}
                    </td>
                    <td className="num">
                      {m.totales?.filas_validas != null ? fmt(m.totales.filas_validas) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
