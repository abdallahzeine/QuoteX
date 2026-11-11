import type { Field } from "./EntityForm";
export type Data = Record<string, unknown>;
export type Editor<T = Data> = {
  id?: number;
  data: Partial<T> & Data;
};
export const text = (key: string, label: string, type: Field["type"] = "text"): Field => ({
  key,
  label,
  type
});
export const select = (key: string, label: string, options: string[]): Field => ({
  key,
  label,
  options
});
