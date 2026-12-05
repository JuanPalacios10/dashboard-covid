import { useMemo, useState } from 'react';

/**
 * Multiselección con búsqueda. Reemplaza al `<select multiple>` nativo.
 * Mantiene siempre al menos un elemento seleccionado.
 */
export default function MultiSelect({
  label,
  options = [],
  value = [],
  onChange,
  placeholder = 'Buscar…',
}) {
  const [query, setQuery] = useState('');

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return options;
    return options.filter((option) =>
      option.nombre.toLowerCase().includes(term),
    );
  }, [options, query]);

  const selected = new Set(value);

  const toggle = (codigo) => {
    if (selected.has(codigo)) {
      if (value.length <= 1) return; // siempre queda al menos uno
      onChange(value.filter((item) => item !== codigo));
    } else {
      onChange([...value, codigo]);
    }
  };

  return (
    <div className="multisel">
      <input
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder={placeholder}
        aria-label={`Buscar ${label}`}
      />
      <div className="multisel-list">
        {filtered.map((option) => {
          const checked = selected.has(option.codigo);
          return (
            <label key={option.codigo} className={checked ? 'sel' : ''}>
              <input
                type="checkbox"
                checked={checked}
                onChange={() => toggle(option.codigo)}
              />
              <span>{option.nombre}</span>
            </label>
          );
        })}
        {filtered.length === 0 && <span className="note">Sin coincidencias</span>}
      </div>
    </div>
  );
}
