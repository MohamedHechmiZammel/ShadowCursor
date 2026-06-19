import { useState } from "react";
import type { Config } from "../types";

interface SettingsProps {
  config: Config;
  onUpdate: (updated: Config) => void;
}

export function Settings({ config, onUpdate }: SettingsProps) {
  const [open, setOpen] = useState(false);
  const [threshold, setThreshold] = useState(config.threshold);
  const [repo, setRepo] = useState(config.watched_repo);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      const res = await fetch("/config", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ threshold, watched_repo: repo }),
      });
      const updated = await res.json();
      onUpdate(updated);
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
