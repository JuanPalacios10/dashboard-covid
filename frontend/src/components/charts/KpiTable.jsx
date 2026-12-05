import Card from '../ui/Card.jsx';
import { dec, fmt, pct } from '../../utils/format.js';

function pctDelta(base, value) {
  if (!base) return null;
  return ((value - base) / base) * 100;
}

function ppDelta(base, value) {
  return value * 100 - base * 100;
}

function signed(value, digits) {
  if (value == null) return '—';
  const sign = value > 0 ? '+' : '';
  return `${sign}${dec(value, digits)}`;
}

const tone = (value) => (value == null || value === 0 ? '' : value < 0 ? 'neg' : 'pos');

/**
 * Tabla comparativa de KPIs con variación frente al primer elemento
 * (línea base). Casos y fallecidos se comparan en % de cambio; la letalidad
 * en puntos porcentuales.
 */
export default function KpiTable({ items }) {
  if (!items?.length) {
    return (
      <Card className="span2" title="Detalle comparado">
        <p className="note">Sin datos para comparar.</p>
      </Card>
    );
  }

  const base = items[0];
  const keyOf = (item) => item.clave ?? item.codigo ?? item.nombre;

  return (
    <Card
      className="span2"
      title="Detalle comparado"
      sub={`Variación frente a ${base.nombre} (Δ en % para casos y fallecidos, en puntos porcentuales para letalidad)`}
    >
      <div className="tscroll">
        <table className="tbl num">
          <thead>
            <tr>
              <th>Elemento</th>
              <th>Casos</th>
              <th>Δ casos</th>
              <th>Fallecidos</th>
              <th>Δ fallecidos</th>
              <th>Letalidad</th>
              <th>Δ letalidad</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => {
              const isBase = item === base;
              const dCasos = isBase ? null : pctDelta(base.casos, item.casos);
              const dFallecidos = isBase
                ? null
                : pctDelta(base.fallecidos, item.fallecidos);
              const dLet = isBase
                ? null
                : ppDelta(base.tasa_letalidad, item.tasa_letalidad);
              return (
                <tr key={keyOf(item)}>
                  <td>{item.nombre}</td>
                  <td>{fmt(item.casos)}</td>
                  <td className={tone(dCasos)}>
                    {isBase ? '—' : `${signed(dCasos, 1)} %`}
                  </td>
                  <td>{fmt(item.fallecidos)}</td>
                  <td className={tone(dFallecidos)}>
                    {isBase ? '—' : `${signed(dFallecidos, 1)} %`}
                  </td>
                  <td>{pct(item.tasa_letalidad * 100, 2)}</td>
                  <td className={tone(dLet)}>
                    {isBase ? '—' : `${signed(dLet, 2)} pp`}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
