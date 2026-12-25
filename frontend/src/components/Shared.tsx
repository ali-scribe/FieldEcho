import { Link } from "react-router-dom";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  PROTOTYPES,
  SAMPLE_AUDIT,
  type FindingStatus,
  type PipelineStage,
  type PrototypeId,
  type PrototypeView,
  type ReviewerDecision,
  type SampleField,
} from "../data/sample";
import type { PrototypeController } from "../hooks/usePrototypeState";

const viewLabels: Record<PrototypeId, Record<PrototypeView, string>> = {
  a: { setup: "Load audio", review: "Tape", execution: "Run log" },
  b: { setup: "Source", review: "Margins", execution: "Pipeline" },
  c: { setup: "New case", review: "Docket", execution: "Run trace" },
};

export function PrototypeChooser({
  current,
  variation,
}: {
  current: PrototypeId;
  variation: string;
}) {
  return (
    <nav
      className={`prototype-chooser prototype-chooser--${variation}`}
      aria-label="Choose a design prototype"
    >
      {PROTOTYPES.map((prototype) => (
        <Link
          key={prototype.id}
          to={`/${prototype.id}`}
          aria-current={prototype.id === current ? "page" : undefined}
          className="prototype-choice"
        >
          <span className="prototype-choice__key">{prototype.label}</span>
          <span>{prototype.name}</span>
        </Link>
      ))}
    </nav>
  );
}

export function WorkflowNav({
  current,
  onChange,
  prototype,
}: {
  current: PrototypeView;
  onChange: (view: PrototypeView) => void;
  prototype: PrototypeId;
}) {
  return (
    <nav
      className={`workflow-nav workflow-nav--${prototype}`}
      aria-label="Audit views"
    >
      {(["setup", "review", "execution"] as const).map((view) => (
        <button
          key={view}
          type="button"
          aria-current={current === view ? "page" : undefined}
          className={current === view ? "is-current" : ""}
          onClick={() => onChange(view)}
        >
          <span className="workflow-nav__label">
            {viewLabels[prototype][view]}
          </span>
        </button>
      ))}
    </nav>
  );
}

export function SampleNotice({
  note = "Synthetic answers and quotes; no recording or backend request is connected.",
}: {
  note?: string;
}) {
  return (
    <div className="sample-notice">
      <span className="sample-notice__label">Sample data</span>
      <span>{note}</span>
    </div>
  );
}

const statusNames: Record<FindingStatus, string> = {
  MATCH: "Match",
  POTENTIAL_MISMATCH: "Potential mismatch",
  NEEDS_REVIEW: "Needs review",
};

const statusMarks: Record<FindingStatus, string> = {
  MATCH: "=",
  POTENTIAL_MISMATCH: "!",
  NEEDS_REVIEW: "?",
};

export function StatusLabel({
  status,
  compact = false,
}: {
  status: FindingStatus;
  compact?: boolean;
}) {
  return (
    <span className={`status-label status-label--${status.toLowerCase()}`}>
      <span aria-hidden="true">{statusMarks[status]}</span>
      {compact ? statusNames[status] : statusNames[status]}
    </span>
  );
}

export function DecisionControls({
  decision,
  onDecide,
  variation,
}: {
  decision?: ReviewerDecision;
  onDecide: (decision: ReviewerDecision) => void;
  variation: string;
}) {
  const choices: ReviewerDecision[] = ["ACCEPT", "REJECT", "FLAG"];
  return (
    <div
      className={`decision-controls decision-controls--${variation}`}
      role="group"
      aria-label="Record reviewer decision"
    >
      {choices.map((choice) => (
        <button
          key={choice}
          type="button"
          aria-pressed={decision === choice}
          onClick={() => onDecide(choice)}
        >
          {choice[0] + choice.slice(1).toLowerCase()}
        </button>
      ))}
    </div>
  );
}

export function MobileDecisionDock({
  field,
  submittedAnswer,
  decision,
  onDecide,
  variation,
}: {
  field: SampleField;
  submittedAnswer: string;
  decision?: ReviewerDecision;
  onDecide: (decision: ReviewerDecision) => void;
  variation: string;
}) {
  return (
    <aside
      className={`mobile-decision-dock mobile-decision-dock--${variation}`}
      aria-label={`Quick review for ${field.question}`}
    >
      <div className="mobile-decision-dock__heading">
        <strong>{field.question}</strong>
        <StatusLabel status={field.status} compact />
      </div>
      <div className="mobile-decision-dock__values">
        <span>
          <small>Form</small>
          {submittedAnswer}
        </span>
        <span aria-hidden="true">→</span>
        <span>
          <small>Voice</small>
          {field.spokenAnswer}
        </span>
      </div>
      <DecisionControls
        variation={variation}
        decision={decision}
        onDecide={onDecide}
      />
    </aside>
  );
}

export function KeyboardHint({ variation }: { variation: string }) {
  return (
    <p className={`keyboard-hint keyboard-hint--${variation}`}>
      <kbd>↑</kbd> <kbd>↓</kbd> move field
      <span className="keyboard-hint__sep">/</span>
      <kbd>A</kbd> accept
      <kbd>R</kbd> reject
      <kbd>F</kbd> flag
    </p>
  );
}

export function AuditSetup({
  controller,
  variation,
}: {
  controller: PrototypeController;
  variation: string;
}) {
  const reduceMotion = useReducedMotion();
  return (
    <section
      className={`audit-setup audit-setup--${variation}`}
      role="tabpanel"
      aria-label="Audit setup"
    >
      <div className="setup-intro">
        <p className="setup-kicker">New review</p>
        <h2>Start with the interview.</h2>
        <p>
          Add a recording and the submitted answers. The sample below stays in
          this browser; no file is uploaded.
        </p>
      </div>

      <div className="setup-source">
        <label className="source-label" htmlFor={`${variation}-recording`}>
          Interview recording
        </label>
        <input
          id={`${variation}-recording`}
          type="file"
          accept="audio/*"
          onChange={(event) =>
            controller.setRecordingName(event.currentTarget.files?.[0]?.name ?? "")
          }
        />
        <p className="setup-hint">
          {controller.recordingName
            ? `${controller.recordingName} selected locally; this prototype does not upload it.`
            : `No recording selected. Sample reference: ${SAMPLE_AUDIT.recordingName}.`}
        </p>
      </div>

      <div className="setup-fields">
        <div className="setup-fields__heading">
          <h3>Submitted survey answers</h3>
          <span>3 fields</span>
        </div>
        {SAMPLE_AUDIT.fields.map((field, index) => (
          <label className="setup-answer" key={field.id}>
            <span className="setup-answer__question">
              <span>{String(index + 1).padStart(2, "0")}</span>
              {field.question}
            </span>
            <input
              value={controller.submittedAnswers[field.id] ?? ""}
              onChange={(event) =>
                controller.updateAnswer(field.id, event.currentTarget.value)
              }
              aria-label={`Submitted answer: ${field.question}`}
            />
          </label>
        ))}
      </div>

      <div className="setup-actions">
        <button
          className="run-audit"
          type="button"
          onClick={controller.runAudit}
          disabled={controller.isRunning}
        >
          {controller.isRunning ? "Running sample audit…" : "Run sample audit"}
        </button>
        <span>Illustrative flow only. No AI or backend calls are made.</span>
      </div>

      <AnimatePresence>
        {controller.isRunning && (
          <motion.div
            className="run-feedback"
            role="status"
            aria-live="polite"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: reduceMotion ? 0 : 0.2 }}
          >
            <span className="run-feedback__pulse" aria-hidden="true" />
            Comparing the sample evidence…
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

export function ExecutionView({
  variation,
}: {
  variation: string;
}) {
  const reduceMotion = useReducedMotion();
  return (
    <section
      className={`execution-view execution-view--${variation}`}
      role="tabpanel"
      aria-label="Sample pipeline execution"
    >
      <header className="execution-heading">
        <p className="execution-kicker">Execution trace</p>
        <h2>What would happen in a run</h2>
        <p>
          Illustrative stages and timings only. No live pipeline has run for this
          prototype.
        </p>
      </header>
      <ol className="execution-list">
        {SAMPLE_AUDIT.pipeline.map((stage, index) => (
          <ExecutionStage
            key={stage.id}
            stage={stage}
            index={index}
            variation={variation}
            reduceMotion={Boolean(reduceMotion)}
          />
        ))}
      </ol>
      <p className="execution-footnote">
        Submitted answers enter only at deterministic comparison; they are not
        sent to extraction or evidence verification.
      </p>
    </section>
  );
}

function ExecutionStage({
  stage,
  index,
  variation,
  reduceMotion,
}: {
  stage: PipelineStage;
  index: number;
  variation: string;
  reduceMotion: boolean;
}) {
  return (
    <motion.li
      className={`execution-stage execution-stage--${variation}`}
      initial={{ opacity: 0, y: reduceMotion ? 0 : 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: reduceMotion ? 0 : index * 0.06, duration: 0.2 }}
    >
      <span className="execution-stage__marker" aria-hidden="true">
        {String(index + 1).padStart(2, "0")}
      </span>
      <div className="execution-stage__copy">
        <h3>{stage.label}</h3>
        <p>{stage.note}</p>
      </div>
      <time className="execution-stage__time">{stage.elapsed}</time>
      <span className="execution-stage__state">Sample</span>
    </motion.li>
  );
}

export function ReviewPanel({
  controller,
  variation,
}: {
  controller: PrototypeController;
  variation: string;
}) {
  const field = controller.selectedField;
  const decision = controller.decisions[field.id];
  return (
    <aside className={`review-panel review-panel--${variation}`}>
      <div className="review-panel__top">
        <div>
          <p className="review-panel__eyebrow">Evidence / {field.id}</p>
          <StatusLabel status={field.status} />
        </div>
        <p className="review-panel__confidence">
          {Math.round(field.confidence * 100)}% confidence
        </p>
      </div>
      <blockquote>{field.evidenceQuote}</blockquote>
      <p className="review-panel__explanation">{field.explanation}</p>
      <div className="review-panel__verification">
        <span>Evidence check</span>
        <strong>{field.verification === "SUPPORTED" ? "Supported" : "Uncertain"}</strong>
      </div>
      <DecisionControls
        variation={variation}
        decision={decision}
        onDecide={controller.decide}
      />
      {decision && (
        <p className="decision-record" role="status">
          Recorded {decision.toLowerCase()} for this sample field.
        </p>
      )}
      <KeyboardHint variation={variation} />
    </aside>
  );
}
