import { useState } from 'react';
import Card from '../components/ui/Card.jsx';
import { useAuth } from '../context/auth.js';
import { informesApi } from '../utils/api.js';
import { fmt, pct } from '../utils/format.js';

export default function Informes({ anio, departamento, terrName, sim, kpis }) {
  const { user, token } = useAuth();
  const isEjecutivo = user?.role === 'ejecutivo';
  const [dest, setDest] = useState('Consejo de gobierno');
  const [incl, setIncl] = useState(true);
  const [downloading, setDownloading] = useState(false);

  const handleExportPdf = async () => {
    if (!token) {
      alert('Debes iniciar sesión como ejecutivo para exportar el informe.');
      return;
    }

    try {
      setDownloading(true);
      const blob = await informesApi.exportPdf(token, {
        destino: dest,
        territorio: terrName,
        anio: anio ?? 'acumulado',
        departamento: departamento ?? null,
        incluir_proyeccion: incl,
        r: sim.R,
        medidas: sim.m,
      });

      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'informe-epidemiologico.pdf';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      
    } catch (error) {
      console.error(error);
      alert('No se pudo generar el PDF. Verifica que el backend esté disponible y que tengas permisos.');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="rep">
      <Card title="Informe oficial" sub="Resumen gerencial en PDF">
        <div className="field">
          <label htmlFor="dest" className="flabel">
            Dirigido a
          </label>
          <select id="dest" value={dest} onChange={(e) => setDest(e.target.value)}>
            <option>Consejo de gobierno</option>
            <option>Comité de emergencia</option>
            <option>Secretaría de Salud</option>
          </select>
        </div>
        <div className="field">
          <span className="flabel">Territorio</span>
          <span>{terrName}</span>
        </div>
        <label className="chk" htmlFor="incl">
          <input id="incl" type="checkbox" checked={incl} onChange={(e) => setIncl(e.target.checked)} />
          Incluir proyección
        </label>
        <button className="btn" onClick={handleExportPdf} disabled={downloading || !isEjecutivo}>
          {downloading ? 'Generando PDF…' : 'Exportar PDF'}
        </button>
        <p className="hint" style={{ marginTop: 10 }}>
          {isEjecutivo
            ? 'El PDF oficial se genera con el estado actual del dashboard y la firma institucional del backend.'
            : 'La exportación oficial en PDF está habilitada exclusivamente para el rol Ejecutivo.'}
        </p>
      </Card>

      <div className="paper" aria-label="Vista previa del informe ejecutivo">
        <div className="mh">
          <div className="logo">INS / MIN SALUD</div>
          <div>
            <h2>Informe Situacional COVID-19</h2>
            <p className="hint" style={{ margin: 0 }}>
              Dirigido a: <strong>{dest}</strong> · Territorio: <strong>{terrName}</strong> · Período:{' '}
              <strong>{anio === 'acumulado' ? 'Acumulado' : anio}</strong>
            </p>
          </div>
        </div>

        <h3>Indicadores clave incluidos</h3>
        <table>
          <thead>
            <tr>
              <th>Indicador</th>
              <th>Valor al corte</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Casos confirmados</td>
              <td className="num">{kpis ? fmt(kpis.casos_confirmados) : '—'}</td>
            </tr>
            <tr>
              <td>Fallecidos</td>
              <td className="num">{kpis ? fmt(kpis.fallecidos) : '—'}</td>
            </tr>
            <tr>
              <td>Tasa de letalidad</td>
              <td className="num">{kpis ? pct(kpis.tasa_letalidad * 100, 2) : '—'}</td>
            </tr>
            <tr>
              <td>Recuperados</td>
              <td className="num">{kpis ? fmt(kpis.recuperados) : '—'}</td>
            </tr>
            <tr>
              <td>Casos activos</td>
              <td className="num">{kpis ? fmt(kpis.activos) : '—'}</td>
            </tr>
          </tbody>
        </table>

        {incl && (
          <>
            <h3>Escenario de proyección adjunto</h3>
            <p className="hint">
              Horizonte a 90 días con factor de reproducción efectivo <strong>R = {sim.R}</strong> y
              cobertura de medidas de <strong>{sim.m}%</strong>.
            </p>
          </>
        )}
      </div>
    </div>
  );
}