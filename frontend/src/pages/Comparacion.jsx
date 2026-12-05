import { useEffect, useState } from 'react';
import Card from '../components/ui/Card.jsx';
import Seg from '../components/ui/Seg.jsx';
import CompareBars from '../components/charts/CompareBars.jsx';
import LinesChart from '../components/charts/LinesChart.jsx';
import { comparacionApi, getApiErrorMessage } from '../utils/api.js';

const ANIOS = ['2020', '2021', '2022', '2023', '2024'];
const PERIODOS = [
  ['acumulado', 'Acumulado'],
  ...ANIOS.map((year) => [year, year]),
];
const PALETTE = [
  'var(--cat-a)',
  'var(--cat-b)',
  '#7c5cff',
  '#f59e0b',
  '#ef4444',
  '#10b981',
];
const TOP_RANKING = 12;

export default function Comparacion({ token, departamentos = [] }) {
  const [modo, setModo] = useState('anios');
  // Comparación por años.
  const [anios, setAnios] = useState(['2020', '2023']);
  const [departamento, setDepartamento] = useState('');
  // Comparación por territorios.
  const [periodo, setPeriodo] = useState('acumulado');
  const [depts, setDepts] = useState(['05', '76']);
  const [incluirNacional, setIncluirNacional] = useState(true);

  const [data, setData] = useState(null);
  const [state, setState] = useState({ loading: true, error: '' });

  const insuficiente = modo === 'anios' ? anios.length < 2 : depts.length < 1;

  useEffect(() => {
    if (!token || insuficiente) return undefined;

    const controller = new AbortController();
    const request =
      modo === 'anios'
        ? comparacionApi.anios(token, {
            anios,
            departamento: departamento || undefined,
            signal: controller.signal,
          })
        : comparacionApi.territorios(token, {
            anio: periodo,
            departamentos: depts,
            incluirNacional,
            signal: controller.signal,
          });

    request
      .then((payload) => {
        if (controller.signal.aborted) return;
        setData(payload);
        setState({ loading: false, error: '' });
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        setData(null);
        setState({ loading: false, error: getApiErrorMessage(error) });
      });

    return () => controller.abort();
  }, [token, modo, anios, departamento, periodo, depts, incluirNacional, insuficiente]);

  const start = () => {
    setData(null);
    setState({ loading: true, error: '' });
  };
  const changeModo = (value) => {
    setModo(value);
    start();
  };
  const toggleAnio = (year) => {
    if (anios.includes(year)) {
      if (anios.length <= 1) return; // siempre queda al menos un año fijado
      setAnios(anios.filter((value) => value !== year));
    } else {
      setAnios([...anios, year]);
    }
    start();
  };
  const changeDepartamento = (event) => {
    setDepartamento(event.target.value);
    start();
  };
  const changePeriodo = (event) => {
    setPeriodo(event.target.value);
    start();
  };
  const changeDepts = (event) => {
    const next = Array.from(event.target.selectedOptions).map(
      (option) => option.value,
    );
    if (next.length === 0) return; // siempre queda al menos un departamento
    setDepts(next);
    start();
  };
  const changeIncluirNacional = (event) => {
    setIncluirNacional(event.target.checked);
    start();
  };

  const chartSeries = data
    ? (data.series ?? []).map((item, index) => ({
        name: item.nombre,
        color: PALETTE[index % PALETTE.length],
        values: item.valores,
        width: 2.2,
      }))
    : [];
  const legend = (
    <div className="legend">
      {chartSeries.map((item) => (
        <span key={item.name}>
          <i className="sw" style={{ background: item.color }}></i>
          {item.name}
        </span>
      ))}
    </div>
  );

  const esAnios = data?.tipo === 'anios';
  const trendSub = esAnios
    ? `Casos nuevos por mes · ${data.departamento ? data.departamento.nombre : 'Nacional'}`
    : `Casos reportados · ${data?.periodo === 'acumulado' ? 'Acumulado' : data?.periodo ?? ''}`;
  const ranking = (data?.territorios ?? []).slice(0, TOP_RANKING);

  return (
    <div className="main" aria-busy={state.loading}>
      {state.loading && <p className="note span2">Actualizando comparación…</p>}

      <Card
        className="span2"
        title="Comparación"
        sub="Analiza años o territorios lado a lado"
        right={
          <Seg
            label="Modo"
            value={modo}
            onChange={changeModo}
            options={[
              ['anios', 'Años'],
              ['territorios', 'Territorios'],
            ]}
          />
        }
      >
        {modo === 'anios' ? (
          <div className="cmpfilters">
            <div className="fgroup">
              <span className="flabel" id="cmp-anios">
                Años
              </span>
              <div className="chips" role="group" aria-labelledby="cmp-anios">
                {ANIOS.map((year) => (
                  <button
                    key={year}
                    className="chip"
                    aria-pressed={anios.includes(year)}
                    onClick={() => toggleAnio(year)}
                  >
                    {year}
                  </button>
                ))}
              </div>
            </div>
            <div className="fgroup">
              <label className="flabel" htmlFor="cmp-dept">
                Departamento (opcional)
              </label>
              <select
                id="cmp-dept"
                value={departamento}
                onChange={changeDepartamento}
              >
                <option value="">Nacional</option>
                {departamentos.map((d) => (
                  <option key={d.codigo} value={d.codigo}>
                    {d.nombre}
                  </option>
                ))}
              </select>
            </div>
          </div>
        ) : (
          <div className="cmpfilters">
            <div className="fgroup">
              <label className="flabel" htmlFor="cmp-periodo">
                Período
              </label>
              <select
                id="cmp-periodo"
                value={periodo}
                onChange={changePeriodo}
              >
                {PERIODOS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="fgroup">
              <span className="flabel" id="cmp-depts">
                Departamentos
              </span>
              <select
                multiple
                size={6}
                aria-labelledby="cmp-depts"
                value={depts}
                onChange={changeDepts}
              >
                {departamentos.map((d) => (
                  <option key={d.codigo} value={d.codigo}>
                    {d.nombre}
                  </option>
                ))}
              </select>
            </div>
            <label className="chk" htmlFor="cmp-nac">
              <input
                id="cmp-nac"
                type="checkbox"
                checked={incluirNacional}
                onChange={changeIncluirNacional}
              />
              Incluir Nacional
            </label>
          </div>
        )}
      </Card>

      {insuficiente ? (
        <Card className="span2" title="Comparación">
          <p className="note">
            {modo === 'anios'
              ? 'Selecciona al menos dos años para comparar.'
              : 'Selecciona al menos un departamento para comparar.'}
          </p>
        </Card>
      ) : state.loading && !data ? (
        <Card className="span2" title="Cargando comparación">
          <p className="note">Consultando agregados precalculados en MongoDB…</p>
        </Card>
      ) : state.error && !data ? (
        <Card className="span2" title="Comparación no disponible">
          <p className="note" role="alert">
            {state.error}
          </p>
        </Card>
      ) : !data ? (
        <Card className="span2" title="Comparación">
          <p className="note">No hay datos para construir la comparación.</p>
        </Card>
      ) : (
        <>
          <Card className="span2" title="Tendencia comparada" sub={trendSub}>
            {legend}
            <LinesChart
              short={data.fechas ?? []}
              long={data.fechas_largas ?? []}
              series={chartSeries}
              height={260}
              aria="Comparación de tendencia de casos"
            />
          </Card>

          <div className="grid2">
            <CompareBars
              title={esAnios ? 'Casos por año' : 'Casos por territorio'}
              sub="Casos confirmados, fallecidos y letalidad"
              items={data.kpis ?? []}
            />
            {!esAnios && ranking.length > 0 ? (
              <CompareBars
                title="Departamentos más afectados"
                sub={`Top ${ranking.length} del período`}
                items={ranking}
              />
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
