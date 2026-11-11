import { useState } from "react";
import type { ToolCall } from "../api";
import { safeUrl } from "../safeUrl";
export default function ToolCallCard({ call }: { call: ToolCall }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="agent-tool">
      <button
        className="agent-tool-toggle"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span>{call.name}</span>
        <span className="agent-muted">{call.status.replaceAll("_", " ")}</span>
      </button>
      <p className="agent-muted">
        Source: {call.source} · Risk: {call.risk}{" "}
        {(call.source === "web" || call.source?.startsWith("mcp:")) && <strong>EXTERNAL</strong>}
      </p>
      {call.result_summary || call.summary ? (
        <p>{call.result_summary || call.summary}</p>
      ) : null}
      {open && (
        <div className="agent-tool-body">
          <h4>Arguments</h4>
          <pre>{JSON.stringify(call.arguments ?? {}, null, 2)}</pre>
          <h4>Result</h4>
          <pre>
            {call.result === undefined || call.result === null
              ? "Waiting for the recorded result."
              : JSON.stringify(call.result, null, 2)}
          </pre>
          {call.error && <p role="alert">{call.error}</p>}
          {call.refs?.map((r, i) =>
            safeUrl(r.url) ? (
              <a
                key={i}
                href={safeUrl(r.url)}
                {...(/^https?:/i.test(r.url)
                  ? { target: "_blank", rel: "noopener noreferrer" }
                  : {})}
              >
                {r.label}
              </a>
            ) : (
              <span key={i}>{r.label}</span>
            ),
          )}
        </div>
      )}
    </section>
  );
}
