import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Card from '../components/ui/Card.jsx';
import Seg from '../components/ui/Seg.jsx';
import MultiSelect from '../components/ui/MultiSelect.jsx';
import CompareBars from '../components/charts/CompareBars.jsx';
import KpiTable from '../components/charts/KpiTable.jsx';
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

function cumulative(values) {
  let total = 0;
  return values.map((value) => (total += value));
}

function movingAverage(values, window = 7) {
  return values.map((_, index) => {
    if (index < window - 1) return null;
    const slice = values.slice(index - window + 1, index + 1);
    return Math.round(slice.reduce((sum, value) => sum + value, 0) / window);
  });
}

function parseList(value, fallback) {
  const list = (value ?? '').split(',').filter(Boolean);
  return list.length ? list : fallback;
}

function parseAnios(value) {
  const list = (value ?? '').split(',').filter((item) => ANIOS.includes(item));
  return list.length ? list : ['2020', '2023'];
}

export default function Comparacion({ token, departamentos = [] }) {
  const [searchParams, setSearchParams] = useSearchParams();

  const [modo, setModo] = useState(() =>
    searchParams.get('modo') === 'territorios' ? 'territorios' : 'anios',
  );
  // Comparación por años.
  const [anios, setAnios] = useState(() => parseAnios(searchParams.get('anios')));
  const [departamento, setDepartamento] = useState(
    () => searchParams.get('cmp_departamento') || '',
  );
  // Comparación por territorios.
  const [periodo, setPeriodo] = useState(() => searchParams.get('periodo') || 'acumulado');
  const [depts, setDepts] = useState(() => parseList(searchParams.get('depts'), ['05', '76']));
  const [incluirNacional, setIncluirNacional] = useState(
    () => searchParams.get('incluir_nacional') !== 'false',
  );

  const [trendMetric, setTrendMetric] = useState('casos');
  const [demoMetric, setDemoMetric] = useState('let');

  const [data, setData] = useState(null);
  const [state, setState] = useState({ loading: true, error: '' });

  const insuficiente = modo === 'anios' ? anios.length < 2 : depts.length < 1;

  useEffect(() => {
    const next = {};
    if (modo === 'territorios') {
      next.modo = 'territorios';
      next.periodo = periodo;
      next.depts = depts.join(',');
      if (!incluirNacional) next.incluir_nacional = 'false';
    } else {
      next.anios = anios.join(',');
      if (departamento) next.cmp_departamento = departamento;
    }
    setSearchParams(next, { replace: true });
  }, [modo, anios, departamento, periodo, depts, incluirNacional, setSearchParams]);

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
    setTrendMetric('casos');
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
  const changeDepts = (next) => {
    setDepts(next);
    start();
  };
  const changeIncluirNacional = (event) => {
    setIncluirNacional(event.target.checked);
    start();
  };

  const chartSeries = data
    ? (data.series ?? []).map((item, index) => {
        let values = item.valores;
        if (trendMetric === 'acumulado') values = cumulative(item.valores);
        else if (trendMetric === 'promedio7d') values = movingAverage(item.valores);
        return {
          name: item.nombre,
          color: PALETTE[index % PALETTE.length],
          values,
          width: 2.2,
        };
      })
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

  const demografia = data?.demografia ?? [];
  const demoSeries = demografia.map((item, index) => ({
    name: item.nombre,
    color: PALETTE[index % PALETTE.length],
    values: (item.edad ?? []).map((grupo) =>
      demoMetric === 'let'
        ? grupo.tasa_letalidad * 100
        : demoMetric === 'fallecidos'
          ? grupo.fallecidos
          : grupo.porcentaje,
    ),
    width: 2.2,
  }));
  const grupos = demografia[0]?.edad?.map((grupo) => grupo.grupo) ?? [];
  const demoLegend = (
    <div className="legend">
      {demoSeries.map((item) => (
        <span key={item.name}>
          <i className="sw" style={{ background: item.color }}></i>
          {item.name}
        </span>
      ))}
    </div>
  );

  const trendOptions = [
    ['casos', 'Casos'],
    ['acumulado', 'Acumulado'],
    ...(data?.granularidad === 'diaria' ? [['promedio7d', 'Promedio 7 días']] : []),
  ];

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
              <span className="flabel">Departamentos</span>
              <MultiSelect
                label="Departamentos"
                options={departamentos}
                value={depts}
                onChange={changeDepts}
              />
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
          <Card
            className="span2"
            title="Tendencia comparada"
            sub={trendSub}
            right={
              <Seg
                label="Métrica"
                value={trendMetric}
                onChange={setTrendMetric}
                options={trendOptions}
              />
            }
          >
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
            {esAnios && demografia.length > 0 ? (
              <Card
                title="Letalidad por grupo etario"
                sub="Comparación demográfica · Nacional"
                right={
                  <Seg
                    label="Métrica"
                    value={demoMetric}
                    onChange={setDemoMetric}
                    options={[
                      ['let', 'Letalidad'],
                      ['casos', '% casos'],
                      ['fallecidos', 'Fallecidos'],
                    ]}
                  />
                }
              >
                {demoLegend}
                <LinesChart
                  short={grupos}
                  long={grupos}
                  series={demoSeries}
                  height={240}
                  aria="Letalidad por grupo etario comparada entre años"
                />
              </Card>
            ) : !esAnios && ranking.length > 0 ? (
              <CompareBars
                title="Departamentos más afectados"
                sub={`Top ${ranking.length} del período`}
                items={ranking}
              />
            ) : null}
          </div>

          <KpiTable items={data.kpis ?? []} />
        </>
      )}
    </div>
  );
}
