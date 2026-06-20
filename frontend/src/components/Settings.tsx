import { useEffect, useState } from "react";
import type { Config } from "../types";

interface SettingsProps {
  config: Config;
  onUpdate: (updated: Config) => void;
  apiKey?: string;
}

export function Settings({ config, onUpdate, apiKey = "" }: SettingsProps) {
  const [open, setOpen] = useState(false);
  const [threshold, setThreshold] = useState(config.threshold);
  const [repo, setRepo] = useState(config.watched_repo);
  const [staticWeight, setStaticWeight] = useState(config.static_weight ?? 0.4);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Sync form fields when the parent config updates (e.g. after /config fetch resolves)
  useEffect(() => {
    setThreshold(config.threshold);
    setRepo(config.watched_repo);
    setStaticWeight(config.static_weight ?? 0.4);
  }, [config]);

  const llmWeight = parseFloat((1 - staticWeight).toFixed(2));

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (apiKey) headers["X-Api-Key"] = apiKey;
      const res = await fetch("/config", {
        method: "PATCH",
        headers,
        body: JSON.stringify({
          threshold,
          watched_repo: repo,
          static_weight: staticWeight,
          llm_weight: llmWeight,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        setError(err.detail ?? "Save failed");
        return;
      }
      const updated = await res.json();
      onUpdate(updated);
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{ marginBottom: 16 }}>
      <button
        onClick={() => setOpen(!open)}
        style={{
          background: "var(--surface)",
          border: "1px solid var(--border)",
          borderRadius: 6,
          color: "var(--muted)",
          cursor: "pointer",
          padding: "6px 12px",
          fontSize: 12,
        }}
      >
        ⚙ Settings {open ? "▲" : "▼"}
      </button>

      {open && (
        <div
          style={{
            marginTop: 8,
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: 8,
            padding: 16,
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 16,
          }}
        >
          <div>
            <label style={{ color: "var(--muted)", fontSize: 11, display: "block", marginBottom: 4 }}>
              Risk Threshold: <strong style={{ color: "var(--text)" }}>{threshold.toFixed(1)}</strong>
            </label>
            <input
              type="range"
              min={1}
              max={10}
              step={0.5}
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              style={{ width: "100%", accentColor: "var(--accent)" }}
            />
            <div style={{ display: "flex", justifyContent: "space-between", color: "var(--muted)", fontSize: 10 }}>
              <span>1 (strict)</span>
              <span>10 (permissive)</span>
            </div>
          </div>

          <div>
            <label style={{ color: "var(--muted)", fontSize: 11, display: "block", marginBottom: 4 }}>
              Watched Repo Path
            </label>
            <input
              type="text"
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              style={{
                width: "100%",
                background: "var(--bg)",
                border: "1px solid var(--border)",
                borderRadius: 4,
                color: "var(--text)",
                padding: "4px 8px",
                fontSize: 12,
                fontFamily: "inherit",
              }}
            />
          </div>

          <div style={{ gridColumn: "1/-1" }}>
            <label style={{ color: "var(--muted)", fontSize: 11, display: "block", marginBottom: 4 }}>
              Scoring Weights — Static:{" "}
              <strong style={{ color: "var(--text)" }}>{(staticWeight * 100).toFixed(0)}%</strong>
              {" "}/ LLM:{" "}
              <strong style={{ color: "var(--text)" }}>{(llmWeight * 100).toFixed(0)}%</strong>
            </label>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={staticWeight}
              onChange={(e) => setStaticWeight(parseFloat(e.target.value))}
              style={{ width: "100%", accentColor: "var(--accent)" }}
            />
            <div style={{ display: "flex", justifyContent: "space-between", color: "var(--muted)", fontSize: 10 }}>
              <span>100% LLM</span>
              <span>100% Static</span>
            </div>
          </div>

          {error && (
            <div style={{ gridColumn: "1/-1", color: "var(--red)", fontSize: 12 }}>
              {error}
            </div>
          )}

          <div style={{ gridColumn: "1/-1" }}>
            <button
              onClick={save}
              disabled={saving}
              style={{
                background: "var(--accent)",
                border: "none",
                borderRadius: 6,
                color: "#fff",
                cursor: saving ? "not-allowed" : "pointer",
                padding: "6px 16px",
                fontSize: 12,
                fontWeight: 600,
                opacity: saving ? 0.7 : 1,
              }}
            >
              {saving ? "Saving…" : "Apply"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
