import { useEffect, useMemo, useRef, useState } from "react";
import { CommitCard } from "./components/CommitCard";
import { Settings } from "./components/Settings";
import type { CommitEvent, Config } from "./types";

function upsertCommit(prev: CommitEvent[], incoming: CommitEvent): CommitEvent[] {
  const idx = prev.findIndex((c) => c.sha === incoming.sha);
  if (idx >= 0) {
    const next = [...prev];
    next[idx] = incoming;
    return next;
  }
  return [incoming, ...prev].slice(0, 200);
}

export default function App() {
  const [commits, setCommits] = useState<CommitEvent[]>([]);
  const [config, setConfig] = useState<Config>({ threshold: 7.0, watched_repo: ".", static_weight: 0.4, llm_weight: 0.6 });
  const [connected, setConnected] = useState(false);
  const esRef = useRef<EventSource | null>(null);

  const stats = useMemo(() => ({
    total: commits.length,
    reverted: commits.filter((c) => c.status === "reverted").length,
  }), [commits]);

  // Load existing commits and config on mount
  useEffect(() => {
    fetch("/commits")
      .then((r) => r.json())
      .then((data: CommitEvent[]) => setCommits(data))
      .catch(() => {});

    fetch("/config")
      .then((r) => r.json())
      .then(setConfig)
      .catch(() => {});
  }, []);

  // SSE subscription
  useEffect(() => {
    const es = new EventSource("/events");
    esRef.current = es;

    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);

    es.onmessage = (e) => {
      try {
        const event: CommitEvent = JSON.parse(e.data);
        setCommits((prev) => upsertCommit(prev, event));
      } catch {
        // ignore parse errors
      }
    };

    return () => {
      es.close();
      setConnected(false);
    };
  }, []);

  const riskRate = stats.total > 0 ? ((stats.reverted / stats.total) * 100).toFixed(0) : "0";

  return (
    <div style={{ maxWidth: 900, margin: "0 auto", padding: "24px 16px" }}>
      {/* Header */}
      <div style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 4 }}>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text)" }}>
            👁 ShadowCursor
          </h1>
          <span
            style={{
              fontSize: 11,
              padding: "2px 8px",
              borderRadius: 20,
              background: connected ? "var(--green)" + "22" : "var(--red)" + "22",
              border: `1px solid ${connected ? "var(--green)" : "var(--red)"}`,
              color: connected ? "var(--green)" : "var(--red)",
            }}
          >
            {connected ? "● LIVE" : "○ OFFLINE"}
          </span>
        </div>
        <p style={{ color: "var(--muted)", fontSize: 12 }}>
          AI oversight layer — monitoring commits · auto-reverting risky changes
        </p>
      </div>

      {/* Stats */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(3, 1fr)",
          gap: 10,
          marginBottom: 20,
        }}
      >
        {[
          { label: "Commits Analyzed", value: stats.total },
          { label: "Auto-Reverted", value: stats.reverted, color: stats.reverted > 0 ? "var(--red)" : undefined },
          { label: "Revert Rate", value: `${riskRate}%`, color: parseInt(riskRate) > 20 ? "var(--yellow)" : undefined },
        ].map(({ label, value, color }) => (
          <div
            key={label}
            style={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: 8,
              padding: "12px 16px",
              textAlign: "center",
            }}
          >
            <div style={{ fontSize: 24, fontWeight: 700, color: color || "var(--text)" }}>{value}</div>
            <div style={{ fontSize: 11, color: "var(--muted)", marginTop: 2 }}>{label}</div>
          </div>
        ))}
      </div>

      {/* Settings */}
      <Settings config={config} onUpdate={setConfig} />

      {/* Commit stream */}
      <div>
        <div style={{ color: "var(--muted)", fontSize: 11, marginBottom: 10, textTransform: "uppercase", letterSpacing: 1 }}>
          Commit Stream {commits.length > 0 && `· ${commits.length} events`}
        </div>

        {commits.length === 0 ? (
          <div
            style={{
              background: "var(--surface)",
              border: "1px dashed var(--border)",
              borderRadius: 8,
              padding: "40px 20px",
              textAlign: "center",
              color: "var(--muted)",
            }}
          >
            <div style={{ fontSize: 32, marginBottom: 8 }}>👁</div>
            <div style={{ fontSize: 14 }}>Watching for commits…</div>
            <div style={{ fontSize: 12, marginTop: 4 }}>
              Make a commit in <code style={{ color: "var(--blue)" }}>{config.watched_repo}</code> to see it analyzed here.
            </div>
          </div>
        ) : (
          commits.map((c) => <CommitCard key={c.sha} event={c} />)
        )}
      </div>
    </div>
  );
}
