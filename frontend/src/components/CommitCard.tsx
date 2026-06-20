import { useState } from "react";
import type { CommitEvent } from "../types";

function scoreColor(score: number): string {
  if (score < 4) return "var(--green)";
  if (score < 7) return "var(--yellow)";
  return "var(--red)";
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  const color = scoreColor(value);
  const pct = Math.max(0, Math.min(100, (value / 10) * 100));
  return (
    <div style={{ marginBottom: 4 }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 2 }}>
        <span style={{ color: "var(--muted)", fontSize: 11 }}>{label}</span>
        <span style={{ color, fontWeight: 600 }}>{value.toFixed(1)}</span>
      </div>
      <div style={{ background: "var(--border)", borderRadius: 4, height: 4, overflow: "hidden" }}>
        <div
          style={{
            width: `${pct}%`,
            height: "100%",
            background: color,
            borderRadius: 4,
            transition: "width 0.4s ease",
          }}
        />
      </div>
    </div>
  );
}

export function CommitCard({ event }: { event: CommitEvent }) {
  const [expanded, setExpanded] = useState(false);
  const borderColor = scoreColor(event.final_score);
  const isReverted = event.status === "reverted";
  const isRevertFailed = event.status === "revert-failed";
  const isAbandoned = event.status === "revert-abandoned";
  const isError = event.status === "error";

  return (
    <div
      style={{
        background: "var(--surface)",
        border: `1px solid ${borderColor}`,
        borderRadius: 8,
        padding: "12px 16px",
        marginBottom: 10,
        boxShadow: `0 0 12px ${borderColor}22`,
        transition: "box-shadow 0.2s",
      }}
    >
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
        {/* Status badge */}
        <span
          style={{
            background: isReverted || isRevertFailed || isAbandoned || isError ? "var(--red)" : "var(--green)",
            color: "#fff",
            borderRadius: 4,
            padding: "2px 6px",
            fontSize: 11,
            fontWeight: 700,
            whiteSpace: "nowrap",
            flexShrink: 0,
          }}
        >
          {isReverted
            ? "⚡ REVERTED"
            : isRevertFailed
            ? "⚠ REVERT FAILED"
            : isAbandoned
            ? "✗ ABANDONED"
            : isError
            ? "⚠ ERROR"
            : "✓ PASSED"}
        </span>

        {/* Commit info */}
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <code style={{ color: "var(--blue)", fontSize: 12 }}>{event.short_sha}</code>
            <span style={{ color: "var(--text)", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 400 }}>
              {event.message}
            </span>
          </div>
          <div style={{ color: "var(--muted)", fontSize: 11, marginTop: 2 }}>
            {event.author} · {new Date(event.timestamp).toLocaleTimeString()}
          </div>
        </div>

        {/* Final score badge */}
        <div
          style={{
            background: borderColor + "22",
            border: `1px solid ${borderColor}`,
            borderRadius: 6,
            padding: "4px 10px",
            textAlign: "center",
            flexShrink: 0,
          }}
        >
          <div style={{ color: borderColor, fontSize: 18, fontWeight: 700, lineHeight: 1 }}>
            {event.final_score.toFixed(1)}
          </div>
          <div style={{ color: "var(--muted)", fontSize: 10 }}>risk</div>
        </div>

        {/* Expand toggle */}
        <button
          onClick={() => setExpanded(!expanded)}
          style={{
            background: "none",
            border: "none",
            color: "var(--muted)",
            cursor: "pointer",
            fontSize: 16,
            padding: 4,
            flexShrink: 0,
          }}
          title={expanded ? "Collapse" : "Expand"}
        >
          {expanded ? "▲" : "▼"}
        </button>
      </div>

      {expanded && (
        <div style={{ marginTop: 12, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
            <div>
              <div style={{ color: "var(--muted)", fontSize: 11, marginBottom: 6, textTransform: "uppercase", letterSpacing: 1 }}>
                Scores
              </div>
              <ScoreBar label="Static Analysis" value={event.ast_score} />
              <ScoreBar label="LLM Judge (Haiku)" value={event.llm_score} />
              <ScoreBar label="Final (weighted)" value={event.final_score} />
            </div>

            <div>
              {event.patterns_found.length > 0 && (
                <>
                  <div style={{ color: "var(--muted)", fontSize: 11, marginBottom: 6, textTransform: "uppercase", letterSpacing: 1 }}>
                    Flagged Patterns
                  </div>
                  <ul style={{ paddingLeft: 14 }}>
                    {event.patterns_found.map((p, i) => (
                      <li key={i} style={{ color: "var(--yellow)", fontSize: 12, marginBottom: 2 }}>
                        {p}
                      </li>
                    ))}
                  </ul>
                </>
              )}

              {event.categories.length > 0 && (
                <div style={{ marginTop: 8, display: "flex", flexWrap: "wrap", gap: 4 }}>
                  {event.categories.map((c, i) => (
                    <span
                      key={i}
                      style={{
                        background: "var(--border)",
                        borderRadius: 4,
                        padding: "1px 6px",
                        fontSize: 11,
                        color: "var(--muted)",
                      }}
                    >
                      {c}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div style={{ marginTop: 10 }}>
            <div style={{ color: "var(--muted)", fontSize: 11, marginBottom: 4, textTransform: "uppercase", letterSpacing: 1 }}>
              LLM Reasoning
            </div>
            <p style={{ color: "var(--text)", fontSize: 12, lineHeight: 1.6, background: "var(--bg)", borderRadius: 6, padding: "8px 10px" }}>
              {event.reasoning}
            </p>
          </div>

          {(isRevertFailed || isAbandoned) && event.revert_error && (
            <div style={{ marginTop: 8, color: "var(--red)", fontSize: 12 }}>
              {isAbandoned ? "Abandoned after 3 retries — " : "Revert error: "}
              {event.revert_error}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
