import type { Dispatch, SetStateAction } from "react";
import { inputClass, selectClass } from "../../../../components/ui/classes";
type Setter = Dispatch<SetStateAction<string>>;
export default function MemoryFilters({
  search,
  setSearch,
  scope,
  setScope,
  kind,
  setKind,
  source,
  setSource,
  setPage
}: {
  search: string;
  setSearch: Setter;
  scope: string;
  setScope: Setter;
  kind: string;
  setKind: Setter;
  source: string;
  setSource: Setter;
  setPage: Dispatch<SetStateAction<number>>;
}) {
  return <div className="agent-filters">
                    <label>
                      Search memory
                      <input className={inputClass} value={search} onChange={e => {
        setSearch(e.target.value);
        setPage(1);
      }} />
                    </label>
                    {[{
      name: "Scope",
      value: scope,
      set: setScope,
      values: ["user", "workspace"]
    }, {
      name: "Kind",
      value: kind,
      set: setKind,
      values: ["preference", "fact", "instruction"]
    }, {
      name: "Source",
      value: source,
      set: setSource,
      values: ["user", "agent"]
    }].map(f => <label key={f.name}>
                        {f.name}
                        <select className={selectClass} value={f.value} onChange={e => {
        f.set(e.target.value);
        setPage(1);
      }}>
                          <option value="">All</option>
                          {f.values.map(v => <option key={v}>{v}</option>)}
                        </select>
                      </label>)}
                  </div>;
}
