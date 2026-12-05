import { useCallback, useEffect, useMemo, useState } from 'react';
import Card from '../components/ui/Card.jsx';
import { getApiErrorMessage, usersApi } from '../utils/api.js';
import { ROLES, roleLabel } from '../utils/roles.js';

const INITIAL_FORM = {
  full_name: '',
  email: '',
  password: '',
  role: 'analista',
};

function formatDateTime(value) {
  if (!value) return 'Nunca';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('es-CO', {
    dateStyle: 'short',
    timeStyle: 'short',
  });
}

export default function AdminUsuarios({ currentUser, token, toast }) {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [form, setForm] = useState(INITIAL_FORM);
  const [formError, setFormError] = useState('');
  const [creating, setCreating] = useState(false);
  const [updatingId, setUpdatingId] = useState('');
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');

  const reloadUsers = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setLoadError('');
    try {
      const list = await usersApi.list(token);
      setUsers(list);
    } catch (error) {
      setLoadError(getApiErrorMessage(error));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!token) return undefined;

    const controller = new AbortController();

    usersApi
      .list(token, controller.signal)
      .then((list) => {
        if (controller.signal.aborted) return;
        setUsers(list);
        setLoadError('');
        setLoading(false);
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        setLoadError(getApiErrorMessage(error));
        setLoading(false);
      });

    return () => controller.abort();
  }, [token]);

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return users.filter((item) => {
      if (roleFilter !== 'all' && item.role !== roleFilter) return false;
      if (!q) return true;
      return (
        item.full_name?.toLowerCase().includes(q) ||
        item.email?.toLowerCase().includes(q)
      );
    });
  }, [users, search, roleFilter]);

  const handleField = (field) => (event) => {
    setForm((prev) => ({ ...prev, [field]: event.target.value }));
    setFormError('');
  };

  const handleCreate = async (event) => {
    event.preventDefault();
    setFormError('');

    if (form.full_name.trim().length < 2) {
      setFormError('El nombre completo debe tener al menos 2 caracteres.');
      return;
    }
    if (!form.email.includes('@')) {
      setFormError('Ingresa un correo electrónico válido.');
      return;
    }
    if (form.password.length < 8) {
      setFormError('La contraseña debe tener al menos 8 caracteres.');
      return;
    }

    setCreating(true);
    try {
      const created = await usersApi.create(token, {
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        role: form.role,
      });
      setUsers((prev) => [created, ...prev]);
      setForm(INITIAL_FORM);
      toast?.(`Usuario ${created.email} creado con rol ${roleLabel(created.role)}.`);
    } catch (error) {
      setFormError(getApiErrorMessage(error));
    } finally {
      setCreating(false);
    }
  };

  const handleUpdate = async (userId, payload, successMessage) => {
    setUpdatingId(userId);
    try {
      const updated = await usersApi.update(token, userId, payload);
      setUsers((prev) => prev.map((item) => (item.user_id === userId ? updated : item)));
      toast?.(successMessage);
    } catch (error) {
      toast?.(getApiErrorMessage(error));
    } finally {
      setUpdatingId('');
    }
  };

  return (
    <div className="admin-grid">
      <Card title="Crear usuario" sub="Alta de cuentas por administrador">
        <form className="admin-form" onSubmit={handleCreate}>
          <div className="admin-field">
            <label htmlFor="admin-name">Nombre completo</label>
            <input
              id="admin-name"
              type="text"
              value={form.full_name}
              onChange={handleField('full_name')}
              placeholder="Ej. Laura Martínez"
              required
            />
          </div>
          <div className="admin-field">
            <label htmlFor="admin-email">Correo electrónico</label>
            <input
              id="admin-email"
              type="email"
              value={form.email}
              onChange={handleField('email')}
              placeholder="usuario@covid.com"
              required
            />
          </div>
          <div className="admin-field">
            <label htmlFor="admin-pass">Contraseña inicial</label>
            <input
              id="admin-pass"
              type="password"
              value={form.password}
              onChange={handleField('password')}
              placeholder="Mínimo 8 caracteres, letra y número"
              required
            />
          </div>
          <div className="admin-field">
            <label htmlFor="admin-role">Rol asignado</label>
            <select id="admin-role" value={form.role} onChange={handleField('role')}>
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          {formError && (
            <p className="admin-error" role="alert">
              {formError}
            </p>
          )}
          <button className="btn" type="submit" disabled={creating}>
            {creating ? 'Creando usuario…' : 'Crear usuario'}
          </button>
        </form>
      </Card>

      <Card
        title="Usuarios registrados"
        sub={`${filteredUsers.length} de ${users.length} cuentas`}
        right={
          <button
            type="button"
            className="admin-btn-secondary"
            onClick={reloadUsers}
            disabled={loading}
          >
            {loading ? 'Actualizando…' : 'Actualizar'}
          </button>
        }
      >
        <div className="admin-toolbar">
          <input
            type="search"
            className="admin-search"
            aria-label="Buscar usuarios"
            placeholder="Buscar por nombre o correo…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="admin-filter-chips" role="group" aria-label="Filtrar por rol">
            <button
              type="button"
              className="chip"
              aria-pressed={roleFilter === 'all'}
              onClick={() => setRoleFilter('all')}
            >
              Todos
            </button>
            {ROLES.map((r) => (
              <button
                key={r.value}
                type="button"
                className="chip"
                aria-pressed={roleFilter === r.value}
                onClick={() => setRoleFilter(r.value)}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>

        {loadError && (
          <p className="admin-error" role="alert">
            {loadError}
          </p>
        )}

        {!loadError && loading && <p className="hint">Cargando listado de usuarios…</p>}

        {!loadError && !loading && filteredUsers.length === 0 && (
          <p className="hint">No hay usuarios que coincidan con el filtro actual.</p>
        )}

        {!loadError && !loading && filteredUsers.length > 0 && (
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Usuario</th>
                  <th>Rol</th>
                  <th>Estado</th>
                  <th>Último acceso</th>
                  <th>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((item) => {
                  const isSelf = item.user_id === currentUser?.user_id;
                  const busy = updatingId === item.user_id;
                  return (
                    <tr key={item.user_id}>
                      <td>
                        <div className="admin-user-name">
                          {item.full_name} {isSelf ? '(Tú)' : ''}
                        </div>
                        <div className="admin-user-email">{item.email}</div>
                      </td>
                      <td>
                        <select
                          className="admin-role-select"
                          aria-label={`Rol de ${item.email}`}
                          value={item.role}
                          disabled={isSelf || busy}
                          title={
                            isSelf
                              ? 'No puedes modificar tu propio rol'
                              : 'Cambiar rol del usuario'
                          }
                          onChange={(e) =>
                            handleUpdate(
                              item.user_id,
                              { role: e.target.value },
                              `Rol de ${item.email} actualizado a ${roleLabel(e.target.value)}.`,
                            )
                          }
                        >
                          {ROLES.map((r) => (
                            <option key={r.value} value={r.value}>
                              {r.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <span
                          className={`admin-badge ${
                            item.is_active ? 'is-active' : 'is-inactive'
                          }`}
                        >
                          {item.is_active ? 'Activo' : 'Inactivo'}
                        </span>
                      </td>
                      <td className="num">{formatDateTime(item.last_login_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="admin-btn-secondary"
                          disabled={isSelf || busy}
                          title={
                            isSelf
                              ? 'No puedes desactivar tu propia cuenta'
                              : item.is_active
                                ? 'Desactivar cuenta'
                                : 'Activar cuenta'
                          }
                          onClick={() =>
                            handleUpdate(
                              item.user_id,
                              { is_active: !item.is_active },
                              item.is_active
                                ? `Usuario ${item.email} desactivado.`
                                : `Usuario ${item.email} activado.`,
                            )
                          }
                        >
                          {item.is_active ? 'Desactivar' : 'Activar'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
