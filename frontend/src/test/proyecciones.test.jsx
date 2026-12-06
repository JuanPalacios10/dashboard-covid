import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import Proyecciones from '../pages/Proyecciones.jsx';
import { proyeccionApi } from '../utils/api.js';

beforeAll(() => {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

vi.mock('../utils/api.js', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    proyeccionApi: {
      obtener: vi.fn(),
      ml: vi.fn(),
    },
  };
});

const mlPayload = {
  modelo: {
    algoritmo: 'RandomForestRegressor',
    nombre: 'Random Forest (Scikit-Learn)',
    n_estimators: 150,
    max_depth: 12,
    ventana_lags: 14,
    dias_entrenamiento: 240,
    muestras_entrenamiento: 226,
    caracteristicas: 14,
  },
  periodo: 'anual',
  anio: 2021,
  departamento: null,
  fecha_corte: '2021-12-31',
  horizonte: 14,
  historico_reciente: {
    fechas: ['2021-12-28', '2021-12-29', '2021-12-30', '2021-12-31'],
    casos_diarios: [100, 110, 120, 130],
    promedio_7d: [95, 102, 110, 118],
    promedio_7d_actual: 118,
  },
  fechas_prediccion: Array.from({ length: 14 }, (_, idx) => `2022-01-${String(idx + 1).padStart(2, '0')}`),
  predichos: Array.from({ length: 14 }, (_, idx) => 132 + idx * 2),
  tendencia_suavizada: Array.from({ length: 14 }, (_, idx) => 122 + idx * 2),
  banda_confianza: {
    inferior: Array.from({ length: 14 }, (_, idx) => 115 + idx * 2),
    superior: Array.from({ length: 14 }, (_, idx) => 150 + idx * 2),
  },
  validacion_temporal: {
    dias_validacion: 7,
    fechas: [
      '2021-12-25',
      '2021-12-26',
      '2021-12-27',
      '2021-12-28',
      '2021-12-29',
      '2021-12-30',
      '2021-12-31',
    ],
    observado: [90, 95, 98, 100, 110, 120, 130],
    predicho_rf: [92, 96, 97, 102, 108, 118, 127],
    predicho_baseline: [94, 94, 94, 94, 94, 94, 94],
    metricas: { mae: 2.3, rmse: 2.7, smape: 2.1, r2: 0.94 },
    mejor_modelo: 'random_forest',
    comparativa_modelos: [
      {
        id: 'random_forest',
        nombre: 'Random Forest Regressor',
        es_principal: true,
        mae: 2.3,
        rmse: 2.7,
        smape: 2.1,
        r2: 0.94,
      },
      {
        id: 'ridge',
        nombre: 'Regresión Lineal (Ridge)',
        es_principal: false,
        mae: 4.5,
        rmse: 5.1,
        smape: 4.0,
        r2: 0.81,
      },
      {
        id: 'media_movil',
        nombre: 'Baseline Media Móvil 7d',
        es_principal: false,
        mae: 12.1,
        rmse: 15.2,
        smape: 11.4,
        r2: -0.35,
      },
    ],
  },
  importancia_variables: [
    { variable: 'ma_7', etiqueta: 'Promedio móvil 7 días', importancia: 48.5 },
    { variable: 'lag_1', etiqueta: 'Casos del día anterior (t-1)', importancia: 27.5 },
    { variable: 'tendencia_7d', etiqueta: 'Impulso de tendencia (7d vs ventana)', importancia: 24.0 },
  ],
  analisis_tendencia: {
    direccion: 'creciente',
    variacion_porcentual: 25.4,
    promedio_7d_final: 148,
    promedio_7d_14d: 148,
    promedio_diario_predicho: 145,
    total_acumulado_predicho: 2030,
    pico_predicho: 158,
    fecha_pico_predicho: '2022-01-14',
    nivel_confianza: 'alta',
    resumen_analista: 'El modelo Random Forest proyecta una tendencia creciente (+25.4%).',
  },
  backtest_posterior: null,
};

const sirPayload = {
  periodo: 'anual',
  anio: 2021,
  departamento: null,
  fecha_corte: '2021-12-31',
  horizonte: 30,
  r_estimado: 1.15,
  calidad: {
    nivel: 'alta',
    dias_base: 56,
    dias_con_datos: 56,
    mensaje: 'Base de 56 días.',
  },
  base: {
    fechas: ['2021-12-28', '2021-12-29', '2021-12-30', '2021-12-31'],
    casos_diarios: [100, 110, 120, 130],
    promedio_7d: [95, 102, 110, 118],
    activos_diarios: [900, 910, 920, 930],
    activos_al_corte: 930,
    promedio_7d_actual: 118,
    r_estimado: 1.15,
  },
  observado_posterior: null,
  fechas_proyeccion: Array.from({ length: 30 }, (_, idx) => `2022-01-${String(idx + 1).padStart(2, '0')}`),
  escenarios: [
    {
      id: 'optimista',
      nombre: 'Optimista',
      r_base: 1.0,
      medidas: 80,
      r_efectivo: 0.6,
      nuevos: Array(30).fill(80),
      activos: Array(30).fill(700),
      banda_nuevos: { inferior: Array(30).fill(70), superior: Array(30).fill(90) },
      banda_activos: { inferior: Array(30).fill(650), superior: Array(30).fill(750) },
      resumen: {
        nuevos_30d: 2400,
        nuevos_60d: 4000,
        nuevos_90d: 5200,
        nuevos_180d: 7000,
        nuevos_365d: 8500,
        pico_activos: 700,
        fecha_pico: '2022-01-01',
        pico_nuevos: 80,
        fecha_pico_nuevos: '2022-01-01',
      },
    },
    {
      id: 'moderado',
      nombre: 'Moderado',
      r_base: 1.3,
      medidas: 40,
      r_efectivo: 1.04,
      nuevos: Array(30).fill(125),
      activos: Array(30).fill(980),
      banda_nuevos: { inferior: Array(30).fill(110), superior: Array(30).fill(140) },
      banda_activos: { inferior: Array(30).fill(900), superior: Array(30).fill(1060) },
      resumen: {
        nuevos_30d: 3750,
        nuevos_60d: 7500,
        nuevos_90d: 11250,
        nuevos_180d: 22000,
        nuevos_365d: 40000,
        pico_activos: 980,
        fecha_pico: '2022-01-30',
        pico_nuevos: 125,
        fecha_pico_nuevos: '2022-01-30',
      },
    },
    {
      id: 'personalizado',
      nombre: 'Tu simulación',
      r_base: 1.3,
      medidas: 40,
      r_efectivo: 1.04,
      nuevos: Array(30).fill(125),
      activos: Array(30).fill(980),
      banda_nuevos: { inferior: Array(30).fill(110), superior: Array(30).fill(140) },
      banda_activos: { inferior: Array(30).fill(900), superior: Array(30).fill(1060) },
      resumen: {
        nuevos_30d: 3750,
        nuevos_60d: 7500,
        nuevos_90d: 11250,
        nuevos_180d: 22000,
        nuevos_365d: 40000,
        pico_activos: 980,
        fecha_pico: '2022-01-30',
        pico_nuevos: 125,
        fecha_pico_nuevos: '2022-01-30',
      },
    },
  ],
  backtest: null,
};

describe('proyecciones del analista (ML + SIR)', () => {
  beforeEach(() => {
    proyeccionApi.ml.mockReset();
    proyeccionApi.obtener.mockReset();
  });

  it('muestra la predicción Random Forest, validación temporal e importancia de variables', async () => {
    proyeccionApi.ml.mockResolvedValue(mlPayload);

    render(
      <Proyecciones
        token="token-analista"
        anio="2021"
        terr="all"
        terrName="Nacional"
        sim={{ R: 1.3, m: 40 }}
        setSim={vi.fn()}
      />,
    );

    expect(await screen.findByText('Modelo predictivo Random Forest')).toBeInTheDocument();
    expect(screen.getByText(/El modelo Random Forest proyecta una tendencia creciente/)).toBeInTheDocument();
    expect(screen.getByText('Promedio móvil 7 días')).toBeInTheDocument();
    expect(screen.getByText('Random Forest Regressor')).toBeInTheDocument();
    expect(screen.getByText('Mejor RMSE')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText('Horizonte ML'), '60');
    await waitFor(() => {
      expect(proyeccionApi.ml).toHaveBeenLastCalledWith(
        'token-analista',
        expect.objectContaining({ anio: '2021', horizonte: 60 }),
      );
    });
  });

  it('permite alternar al simulador epidemiológico y a la comparativa ML vs SIR', async () => {
    const user = userEvent.setup();
    proyeccionApi.ml.mockResolvedValue(mlPayload);
    proyeccionApi.obtener.mockResolvedValue(sirPayload);

    render(
      <Proyecciones
        token="token-analista"
        anio="2021"
        terr="all"
        terrName="Nacional"
        sim={{ R: 1.3, m: 40 }}
        setSim={vi.fn()}
      />,
    );

    expect(await screen.findByText('Modelo predictivo Random Forest')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Simulador de escenarios (R)' }));
    expect(await screen.findByText('Simulador de escenarios')).toBeInTheDocument();
    await waitFor(() => {
      expect(proyeccionApi.obtener).toHaveBeenCalled();
    });

    await user.click(screen.getByRole('button', { name: 'Comparativa ML vs SIR' }));
    expect(
      await screen.findByText('Random Forest (ML) vs Escenarios epidemiológicos (SIR)'),
    ).toBeInTheDocument();
    expect(screen.getByText('Resumen cuantitativo: ML vs Escenarios')).toBeInTheDocument();
  });
});
