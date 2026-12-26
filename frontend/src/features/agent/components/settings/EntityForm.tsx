import { useState } from "react";
import { FormField } from "../../../../components/ui/FormField";
import ModelPicker from "../ModelPicker";
import {
  inputClass,
  selectClass,
  textareaClass,
} from "../../../../components/ui/classes";
export type Field = {
  key: string;
  label: string;
  type?: "text" | "secret" | "textarea" | "json" | "lines" | "number" | "check";
  options?: string[];
  // Shown instead of an option's value, e.g. for the empty value.
  optionLabels?: Record<string, string>;
  searchable?: boolean;
  hint?: string;
  disabled?: boolean;
};
export default function EntityForm({
  initial,
  fields,
  busy,
  onSave,
  onCancel,
  extra,
}: {
  initial: Record<string, unknown>;
  fields: Field[];
  busy: boolean;
  onSave: (data: Record<string, unknown>) => void;
  onCancel: () => void;
  extra?: React.ReactNode;
}) {
  const [draft, setDraft] = useState<Record<string, unknown>>(() =>
    Object.fromEntries(
      fields.map((f) => {
        const v = initial[f.key];
        return [
          f.key,
          f.type === "secret"
            ? ""
            : f.type === "json"
              ? JSON.stringify(v ?? {}, null, 2)
              : f.type === "lines"
                ? Array.isArray(v)
                  ? v.join("\n")
                  : ""
                : (v ?? (f.type === "check" ? false : "")),
        ];
      }),
    ),
  );
  const [error, setError] = useState("");
  return (
    <form
      className="agent-editor"
      onSubmit={(e) => {
        e.preventDefault();
        try {
          const data: Record<string, unknown> = {};
          for (const f of fields) {
            const v = draft[f.key];
            if (f.type === "secret" && !v) continue;
            data[f.key] =
              f.type === "json" ||
              (f.type === "secret" && ["env", "headers"].includes(f.key))
                ? JSON.parse(String(v))
                : f.type === "lines"
                  ? String(v)
                      .split("\n")
                      .map((x) => x.trim())
                      .filter(Boolean)
                  : f.type === "number"
                    ? Number(v)
                    : v;
          }
          setError("");
          onSave(data);
        } catch {
          setError("Enter valid JSON in structured configuration fields.");
        }
      }}
    >
      <fieldset disabled={busy} className="agent-form-fields">
        {extra}
        {fields.map((f) => f.type === "check" ? (
          <div key={f.key} className="space-y-2">
            <label className="agent-check" htmlFor={`agent-field-${f.key}`}>
              <input
                id={`agent-field-${f.key}`}
                type="checkbox"
                checked={Boolean(draft[f.key])}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, [f.key]: e.target.checked }))
                }
              />
              {f.label}
            </label>
            {f.hint && <p className="text-xs text-quotex-text-muted">{f.hint}</p>}
          </div>
        ) : (
          <FormField
            key={f.key}
            label={f.label}
            htmlFor={`agent-field-${f.key}`}
            hint={f.hint}
          >
            <>
              {f.options && f.searchable ? (
                <ModelPicker id={`agent-field-${f.key}`} label={f.label} showLabel={false}
                  disabled={busy || f.disabled} value={String(draft[f.key])}
                  options={f.options.map(value => ({ value, label: f.optionLabels?.[value] ?? value, search: value }))}
                  onChange={value => setDraft(d => ({ ...d, [f.key]: value }))} />
              ) : f.options ? (
                <select
                  id={`agent-field-${f.key}`}
                  className={selectClass}
                  disabled={f.disabled}
                  value={String(draft[f.key])}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, [f.key]: e.target.value }))
                  }
                >
                  {f.options.map((o) => (
                    <option key={o} value={o}>
                      {f.optionLabels?.[o] ?? o}
                    </option>
                  ))}
                </select>
              ) : ["textarea", "json", "lines"].includes(f.type ?? "") ? (
                <textarea
                  id={`agent-field-${f.key}`}
                  className={textareaClass}
                  rows={f.type === "textarea" ? 6 : 3}
                  value={String(draft[f.key])}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, [f.key]: e.target.value }))
                  }
                />
              ) : (
                <input
                  id={`agent-field-${f.key}`}
                  className={inputClass}
                  type={
                    f.type === "secret"
                      ? "password"
                      : f.type === "number"
                        ? "number"
                        : "text"
                  }
                  autoComplete={
                    f.type === "secret" ? "new-password" : undefined
                  }
                  value={String(draft[f.key])}
                  onChange={(e) =>
                    setDraft((d) => ({ ...d, [f.key]: e.target.value }))
                  }
                />
              )}
            </>
          </FormField>
        ))}
        {error && <p role="alert">{error}</p>}
        <div className="agent-actions">
          <button className="btn btn-primary" disabled={busy}>
            Save
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={onCancel}
          >
            Cancel
          </button>
        </div>
      </fieldset>
    </form>
  );
}
