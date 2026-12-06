import axios from 'axios';

/** URL base del backend. Se puede cambiar con VITE_API_URL en frontend/.env. */
export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1'
).replace(/\/+$/, '');

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 20_000,
  headers: { 'Content-Type': 'application/json' },
});

/** Extrae un mensaje legible de los errores de FastAPI o de red. */
export function getApiErrorMessage(error) {
  const detail = error?.response?.data?.detail;

  if (Array.isArray(detail)) {
    return detail
      .map((item) => item?.msg)
      .filter(Boolean)
      .join('. ');
  }

  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }

  if (error?.code === 'ERR_NETWORK') {
    return 'No se pudo conectar con el servidor. Verifica que el backend esté en ejecución.';
  }

  return 'Ocurrió un error inesperado. Intenta nuevamente.';
}

export const authApi = {
  login: async (credentials) => {
    const { data } = await api.post('/auth/login', credentials);
    return data;
  },
  register: async (payload) => {
    const { data } = await api.post('/auth/register', payload);
    return data;
  },
  me: async (token, signal) => {
    const { data } = await api.get('/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    return data;
  },
};

export const kpiApi = {
  gerenciales: async (token, { anio = 'acumulado', signal } = {}) => {
    const { data } = await api.get('/kpis/gerenciales', {
      headers: { Authorization: `Bearer ${token}` },
      params: { anio },
      signal,
    });
    return data;
  },
  alertas: async (token, { anio = 'acumulado', departamento, top = 8, signal } = {}) => {
    const { data } = await api.get('/kpis/alertas', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anio,
        top,
        ...(departamento ? { departamento } : {}),
      },
      signal,
    });
    return data;
  },
};

export const dashboardApi = {
  resumen: async (token, { anio = 'acumulado', departamento, signal } = {}) => {
    const { data } = await api.get('/dashboard', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anio,
        ...(departamento ? { departamento } : {}),
      },
      signal,
    });
    return data;
  },
};

export const proyeccionApi = {
  obtener: async (
    token,
    { anio = 'acumulado', departamento, horizonte = 60, r, medidas = 40, signal } = {},
  ) => {
    const { data } = await api.get('/proyecciones', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anio,
        horizonte,
        medidas,
        ...(departamento ? { departamento } : {}),
        ...(r != null ? { r } : {}),
      },
      signal,
    });
    return data;
  },
  ml: async (
    token,
    {
      anio = 'acumulado',
      departamento,
      horizonte = 30,
      nEstimators = 150,
      maxDepth = 12,
      ventanaLags = 14,
      signal,
    } = {},
  ) => {
    const { data } = await api.get('/proyecciones/ml', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anio,
        horizonte,
        n_estimators: nEstimators,
        max_depth: maxDepth,
        ventana_lags: ventanaLags,
        ...(departamento ? { departamento } : {}),
      },
      signal,
    });
    return data;
  },
};

export const comparacionApi = {
  anios: async (token, { anios, departamento, signal } = {}) => {
    const { data } = await api.get('/comparacion/anios', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anios: anios.join(','),
        ...(departamento ? { departamento } : {}),
      },
      signal,
    });
    return data;
  },
  territorios: async (
    token,
    { anio = 'acumulado', departamentos, incluirNacional = true, signal } = {},
  ) => {
    const { data } = await api.get('/comparacion/territorios', {
      headers: { Authorization: `Bearer ${token}` },
      params: {
        anio,
        departamentos: departamentos.join(','),
        incluir_nacional: incluirNacional,
      },
      signal,
    });
    return data;
  },
};

export const informesApi = {
  exportPdf: async (token, payload = {}, signal) => {
    const response = await api.post('/informes/pdf', payload, {
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/pdf',
      },
      responseType: 'blob',
      signal,
    });
    return response.data;
  },
};

export const usersApi = {
  list: async (token, signal) => {
    const { data } = await api.get('/auth/users', {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    return data;
  },
  create: async (token, payload) => {
    const { data } = await api.post('/auth/users', payload, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return data;
  },
  update: async (token, userId, payload) => {
    const { data } = await api.patch(`/auth/users/${userId}`, payload, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return data;
  },
};

export const ingestaApi = {
  datasetEstado: async (token, signal) => {
    const { data } = await api.get('/ingesta/dataset-estado', {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    return data;
  },
  estado: async (token, signal) => {
    const { data } = await api.get('/ingesta/estado', {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    return data;
  },
  manifiestos: async (token, limite = 8, signal) => {
    const { data } = await api.get('/ingesta/manifiestos', {
      headers: { Authorization: `Bearer ${token}` },
      params: { limite },
      signal,
    });
    return data;
  },
  iniciar: async (token, payload = { overwrite: true }) => {
    const { data } = await api.post('/ingesta', payload, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return data;
  },
};
