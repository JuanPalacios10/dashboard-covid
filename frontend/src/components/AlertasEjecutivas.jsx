import { useEffect, useState } from 'react';
import Card from './ui/Card.jsx';
import { getApiErrorMessage, kpiApi } from '../utils/api.js';
import { fmt, pct } from '../utils/format.js';

const NIVEL_LABEL = {
  alto: 'Riesgo alto',
  moderado: 'Riesgo moderado',
  bajo: 'Riesgo bajo',
};

export default function AlertasEjecutivas({ token, anio, terr, terrName }) {
  const [alertas, setAlertas] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!token) return undefined;

    const controller = new AbortController();

    kpiApi
      .alertas(token, {
        anio,
        departamento: terr && terr !== 'all' ? terr : undefined,
        top: 6,
        signal: controller.signal,
      })
      .then((payload) => {
        if (controller.signal.aborted) return;
        setAlertas(payload);
        setError('');
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(getApiErrorMessage(err));
        setLoading(false);
      });

    return () => controller.abort();
  }, [token, anio, terr]);

  if (loading && !alertas) {
    return (
      <Card
        className="span2"
        title="Semáforo de riesgo epidemiológico"
        sub="Evaluación de umbrales MinSalud / INS"
      >
        <p className="note">Evaluando alertas territoriales…</p>
      </Card>
    );
  }

  if (error) {
    return (
      <Card
        className="span2"
        title="Semáforo de riesgo epidemiológico"
        sub="Evaluación de umbrales MinSalud / INS"
      >
        <p className="note" role="alert">
          {error}
        </p>
      </Card>
    );
  }

  if (!alertas) return null;

  const { nacional, resumen_niveles: resumen, departamentos } = alertas;

  return (
    <Card
      className="span2"
      title={`Semáforo de riesgo epidemiológico · ${terrName || 'Nacional'}`}
      sub={`Período: ${anio === 'acumulado' ? 'Acumulado' : anio} · Umbrales MinSalud / INS (Letalidad: Alto ≥ 3.0%, Moderado ≥ 2.0%)`}
      right={
        <span className={`risk-pill is-${nacional.nivel}`}>
          Nacional: {NIVEL_LABEL[nacional.nivel] ?? nacional.nivel}
        </span>
      }
    >
      <div className="risk-summary">
        <div className="risk-stat">
          <span className="risk-pill is-alto">Alto: {resumen.alto ?? 0} dptos</span>
          <span className="risk-pill is-moderado">Moderado: {resumen.moderado ?? 0} dptos</span>
          <span className="risk-pill is-bajo">Bajo: {resumen.bajo ?? 0} dptos</span>
        </div>
        <div className="risk-meta num">
          Letalidad nacional: <strong>{pct(nacional.tasa_letalidad * 100, 2)}</strong> · Activos:{' '}
          <strong>{pct(nacional.proporcion_activos * 100, 2)}</strong>
        </div>
      </div>

      <div className="risk-grid">
        {departamentos.map((dep) => (
          <div key={dep.codigo} className={`risk-item is-${dep.nivel}`}>
            <div className="risk-item-head">
              <strong>{dep.nombre}</strong>
              <span className={`risk-pill is-${dep.nivel}`}>
                {NIVEL_LABEL[dep.nivel] ?? dep.nivel}
              </span>
            </div>
            <div className="risk-item-metrics num">
              <span>Letalidad: {pct(dep.tasa_letalidad * 100, 2)}</span>
              <span>Casos: {fmt(dep.total_casos)}</span>
              <span>Fallecidos: {fmt(dep.fallecidos)}</span>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
