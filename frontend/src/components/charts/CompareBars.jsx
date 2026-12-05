import { useState } from 'react';
import Card from '../ui/Card.jsx';
import Seg from '../ui/Seg.jsx';
import { fmt, pct } from '../../utils/format.js';

const PALETTE = [
  'var(--cat-a)',
  'var(--cat-b)',
  '#7c5cff',
  '#f59e0b',
  '#ef4444',
  '#10b981',
];

/**
 * Barras horizontales comparativas con métrica conmutable (casos / fallecidos
 * / letalidad). Cada fila es un elemento comparado (año o territorio).
 */
export default function CompareBars({ title, sub, items }) {
  const [metric, setMetric] = useState('casos');

  if (!items?.length) {
    return (
      <Card title={title}>
        <p className="note">Sin datos para comparar.</p>
      </Card>
    );
  }

  const valueOf = (item) =>
    metric === 'casos'
      ? item.casos
      : metric === 'fallecidos'
        ? item.fallecidos
        : item.tasa_letalidad * 100;
  const max = Math.max(...items.map(valueOf), 1);
  const formatValue = (value) => (metric === 'let' ? pct(value, 2) : fmt(value));
  const keyOf = (item) => item.clave ?? item.codigo ?? item.nombre;

  return (
    <Card
      title={title}
      sub={sub}
      right={
        <Seg
          label="Métrica"
          value={metric}
          onChange={setMetric}
          options={[
            ['casos', 'Casos'],
            ['fallecidos', 'Fallecidos'],
            ['let', 'Letalidad'],
          ]}
        />
      }
    >
      <div>
        {items.map((item, index) => {
          const value = valueOf(item);
          return (
            <div
              key={keyOf(item)}
              className="brow"
              title={`${item.nombre}: ${fmt(item.casos)} casos · ${fmt(
                item.fallecidos,
              )} fallecidos · letalidad ${pct(item.tasa_letalidad * 100, 2)}`}
            >
              <span className="n">{item.nombre}</span>
              <div>
                <div
                  className="bar"
                  style={{
                    width: Math.max(2, (value / max) * 100) + '%',
                    background: PALETTE[index % PALETTE.length],
                  }}
                ></div>
              </div>
              <span className="v num">{formatValue(value)}</span>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
