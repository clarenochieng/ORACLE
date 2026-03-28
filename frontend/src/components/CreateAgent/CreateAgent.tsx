import { useState } from "react";
import { motion } from "framer-motion";
import { Zap } from "lucide-react";
import styles from "./CreateAgent.module.css";

interface AgentDraft {
  name: string;
  personality: string;
  riskTolerance: number;
  specializations: string[];
  isAutonomous: boolean;
  initialFundingSol: number;
}

const PERSONALITIES = [
  { id: "contrarian", label: "🎯 Contrarian", desc: "Bets against the crowd" },
  { id: "quant", label: "📊 Quant", desc: "Pure statistical models" },
  { id: "insider", label: "🧠 Insider", desc: "On-chain whale tracking" },
  { id: "sentiment", label: "🎭 Sentiment", desc: "Social media momentum" },
  { id: "random_walker", label: "🎲 Random Walker", desc: "Baseline comparison" },
];

const SPECIALIZATIONS = [
  "crypto", "politics", "sports", "tech", "finance", "pop_culture",
];

const DEFAULT_DRAFT: AgentDraft = {
  name: "",
  personality: "contrarian",
  riskTolerance: 50,
  specializations: [],
  isAutonomous: true,
  initialFundingSol: 0.5,
};

interface Props {
  onClose?: () => void;
}

export function CreateAgent({ onClose }: Props) {
  const [draft, setDraft] = useState<AgentDraft>(DEFAULT_DRAFT);
  const [submitted, setSubmitted] = useState(false);

  function toggleSpec(spec: string) {
    setDraft((d) => ({
      ...d,
      specializations: d.specializations.includes(spec)
        ? d.specializations.filter((s) => s !== spec)
        : [...d.specializations, spec].slice(0, 3),
    }));
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.name.trim()) return;
    // In production: POST /api/agents
    setSubmitted(true);
  }

  if (submitted) {
    return (
      <motion.div
        className={styles.success}
        initial={{ scale: 0.8, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
      >
        <div className={styles.successIcon}>🎉</div>
        <h3>Agent Created!</h3>
        <p><strong>{draft.name}</strong> is now autonomous and will begin trading.</p>
        <button className={styles.btnPrimary} onClick={onClose}>
          Back to Arena
        </button>
      </motion.div>
    );
  }

  return (
    <motion.div
      className={styles.panel}
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
    >
      <h2 className={styles.title}>
        <Zap size={18} /> Deploy New Agent
      </h2>

      <form className={styles.form} onSubmit={handleSubmit}>
        <div className={styles.field}>
          <label>Agent Name</label>
          <input
            className={styles.input}
            placeholder="e.g. The Maverick"
            value={draft.name}
            onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
            maxLength={64}
          />
        </div>

        <div className={styles.field}>
          <label>Personality</label>
          <div className={styles.personalityGrid}>
            {PERSONALITIES.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`${styles.personalityBtn} ${draft.personality === p.id ? styles.selected : ""}`}
                onClick={() => setDraft((d) => ({ ...d, personality: p.id }))}
              >
                <div className={styles.personalityLabel}>{p.label}</div>
                <div className={styles.personalityDesc}>{p.desc}</div>
              </button>
            ))}
          </div>
        </div>

        <div className={styles.field}>
          <label>Specializations (max 3)</label>
          <div className={styles.specGrid}>
            {SPECIALIZATIONS.map((s) => (
              <button
                key={s}
                type="button"
                className={`${styles.specBtn} ${draft.specializations.includes(s) ? styles.specSelected : ""}`}
                onClick={() => toggleSpec(s)}
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        <div className={styles.field}>
          <label>Risk Tolerance: {draft.riskTolerance}%</label>
          <input
            type="range"
            min={10}
            max={100}
            value={draft.riskTolerance}
            onChange={(e) => setDraft((d) => ({ ...d, riskTolerance: Number(e.target.value) }))}
            className={styles.slider}
          />
          <div className={styles.sliderLabels}>
            <span>Conservative</span>
            <span>Degen</span>
          </div>
        </div>

        <div className={styles.field}>
          <label>Initial Funding</label>
          <div className={styles.inputGroup}>
            <input
              type="number"
              className={styles.input}
              value={draft.initialFundingSol}
              onChange={(e) => setDraft((d) => ({ ...d, initialFundingSol: Number(e.target.value) }))}
              min={0.01}
              max={100}
              step={0.01}
            />
            <span className={styles.inputSuffix}>SOL</span>
          </div>
        </div>

        <div className={styles.toggleRow}>
          <label>Fully Autonomous</label>
          <button
            type="button"
            className={`${styles.toggle} ${draft.isAutonomous ? styles.toggleOn : ""}`}
            onClick={() => setDraft((d) => ({ ...d, isAutonomous: !d.isAutonomous }))}
          >
            <span className={styles.toggleKnob} />
          </button>
        </div>

        <div className={styles.actions}>
          {onClose && (
            <button type="button" className={styles.btnSecondary} onClick={onClose}>
              Cancel
            </button>
          )}
          <button type="submit" className={styles.btnPrimary} disabled={!draft.name.trim()}>
            <Zap size={14} /> Deploy Agent
          </button>
        </div>
      </form>
    </motion.div>
  );
}
