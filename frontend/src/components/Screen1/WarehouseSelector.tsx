import React from 'react';

type Warehouse = { id: string; label: string; active: boolean; hint: string };

export const WAREHOUSES: Warehouse[] = [
  { id: 'ghost', label: 'Ghost DB', active: true, hint: 'instant Postgres' },
  { id: 'snowflake', label: 'Snowflake', active: false, hint: 'needs creds' },
  { id: 'postgres', label: 'Postgres', active: false, hint: 'local fallback' },
];

type Props = {
  value: string;
  onChange: (id: string) => void;
};

export function WarehouseSelector({ value, onChange }: Props) {
  return (
    <div className="warehouse-row">
      {WAREHOUSES.map((w) => {
        const classes = ['warehouse-option'];
        if (value === w.id) classes.push('active');
        if (!w.active) classes.push('disabled');
        return (
          <div
            key={w.id}
            className={classes.join(' ')}
            onClick={() => w.active && onChange(w.id)}
          >
            <div className="label">{w.label}</div>
            <div className="hint">{w.hint}</div>
          </div>
        );
      })}
    </div>
  );
}
