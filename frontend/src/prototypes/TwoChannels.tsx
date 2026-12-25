import { motion, useReducedMotion } from "motion/react";
import { SAMPLE_AUDIT, type FindingStatus } from "../data/sample";
import { usePrototypeState } from "../hooks/usePrototypeState";
import {
  AuditSetup,
  DecisionControls,
  ExecutionView,
  KeyboardHint,
  PrototypeChooser,
  SampleNotice,
  StatusLabel,
  WorkflowNav,
} from "../components/Shared";

function Connector({
  status,
  selected,
}: {
  status: FindingStatus;
  selected: boolean;
}) {
  const reduceMotion = useReducedMotion();
  const color =
    status === "POTENTIAL_MISMATCH"
      ? "var(--channel-mismatch)"
      : status === "NEEDS_REVIEW"
        ? "var(--channel-review)"
        : "var(--channel-match)";

  return (
    <svg
      className={`channel-connector channel-connector--${status.toLowerCase()} ${selected ? "is-selected" : ""}`}
      viewBox="0 0 100 32"
      role="img"
      aria-label={
        status === "POTENTIAL_MISMATCH"
          ? "Connection breaks: answers differ"
          : status === "NEEDS_REVIEW"
            ? "Connection is uncertain"
            : "Answers connect"
      }
    >
      {status === "POTENTIAL_MISMATCH" ? (
        <>
          <motion.path
            d="M0 16 H39"
            stroke={color}
            initial={{ pathLength: 0.72 }}
            animate={{ pathLength: selected ? 1 : 0.72 }}
            transition={{ duration: reduceMotion ? 0 : 0.34 }}
          />
          <motion.path
            d="M61 16 H100"
            stroke={color}
            initial={{ pathLength: 0.72 }}
            animate={{ pathLength: selected ? 1 : 0.72 }}
            transition={{ duration: reduceMotion ? 0 : 0.34, delay: 0.06 }}
          />
          <circle cx="50" cy="16" r="3" fill={color} />
        </>
      ) : (
        <motion.path
          d="M0 16 H100"
          stroke={color}
          strokeDasharray={status === "NEEDS_REVIEW" ? "5 5" : undefined}
          initial={{ pathLength: 0.75 }}
          animate={{ pathLength: selected ? 1 : 0.75 }}
          transition={{ duration: reduceMotion ? 0 : 0.34 }}
        />
      )}
    </svg>
  );
}

export function TwoChannels() {
  const controller = usePrototypeState();
  const selected = controller.selectedField;
  const reduceMotion = useReducedMotion();

  return (
    <main className="prototype-shell two-channels">
      <header className="channel-topbar">
        <a href="/c" className="channel-wordmark" aria-label="FieldEcho Two Channels home">
          FIELD<span>/</span>ECHO
        </a>
        <div className="channel-topbar__path" aria-label="Prototype path">
          <span className="channel-path-node">01 / INTAKE</span>
          <span className="channel-path-line" aria-hidden="true" />
          <span className="channel-path-node is-current">02 / COMPARE</span>
          <span className="channel-path-line" aria-hidden="true" />
          <span className="channel-path-node">03 / TRACE</span>
        </div>
        <PrototypeChooser current="c" variation="channels" />
      </header>

      <div className="channel-wrap">
        <div className="channel-heading">
          <div>
            <p className="channel-overline">ANSWER RELATIONSHIP MAP</p>
            <h1>Two Channels</h1>
            <p>
              Follow each submitted value to what the interview supports.
            </p>
          </div>
          <div className="channel-count" aria-live="polite">
            <span>3</span>
            <span>linked fields</span>
          </div>
        </div>

        <SampleNotice note="Sample answers and quotes. Lines are visual comparisons, not backend waveform data." />

        <WorkflowNav
          current={controller.view}
          onChange={controller.setView}
          prototype="c"
        />

        {controller.view === "setup" ? (
          <AuditSetup controller={controller} variation="channels" />
        ) : controller.view === "execution" ? (
          <ExecutionView variation="channels" />
        ) : (
          <section
            className="channel-workspace"
            role="tabpanel"
            aria-label="Compare answer channels"
          >
            <div className="channel-label-row" aria-hidden="true">
              <span className="channel-label-row__left">
                <span className="channel-swatch channel-swatch--form" />
                FORM / SUBMITTED
              </span>
              <span className="channel-label-row__center">RELATION</span>
              <span className="channel-label-row__right">
                SPOKEN / EVIDENCE
                <span className="channel-swatch channel-swatch--voice" />
              </span>
            </div>

            <div className="channel-list">
              {SAMPLE_AUDIT.fields.map((field, index) => {
                const isSelected = field.id === selected.id;
                return (
                  <motion.article
                    key={field.id}
                    layout
                    className={`channel-record ${isSelected ? "is-selected" : ""} channel-record--${field.status.toLowerCase()}`}
                    transition={{
                      layout: { duration: reduceMotion ? 0 : 0.24 },
                    }}
                  >
                    <div className="channel-question">
                      <span>{String(index + 1).padStart(2, "0")}</span>
                      <button
                        type="button"
                        onClick={() => controller.selectField(field.id)}
                        aria-pressed={isSelected}
                      >
                        {field.question}
                      </button>
                      <StatusLabel status={field.status} compact />
                    </div>
                    <div className="channel-pair">
                      <div className="channel-value channel-value--form">
                        <span>SUBMITTED</span>
                        <strong>{controller.submittedAnswers[field.id]}</strong>
                      </div>
                      <button
                        type="button"
                        className="channel-select"
                        aria-label={`Select comparison for ${field.question}; ${field.status.replaceAll("_", " ")}`}
                        aria-pressed={isSelected}
                        onClick={() => controller.selectField(field.id)}
                      >
                        <Connector status={field.status} selected={isSelected} />
                      </button>
                      <div className="channel-value channel-value--voice">
                        <span>SPOKEN</span>
                        <strong>{field.spokenAnswer}</strong>
                      </div>
                    </div>
                    {isSelected && (
                      <motion.div
                        className="channel-evidence"
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: "auto" }}
                        transition={{ duration: reduceMotion ? 0 : 0.24 }}
                      >
                        <div className="channel-evidence__quote">
                          <span>SUPPORTING QUOTE</span>
                          <blockquote>“{field.evidenceQuote}”</blockquote>
                          <p>{field.explanation}</p>
                        </div>
                        <div className="channel-evidence__decision">
                          <span>
                            {field.verification === "SUPPORTED"
                              ? "Evidence supported"
                              : "Human review needed"}
                          </span>
                          <DecisionControls
                            variation="channels"
                            decision={controller.decisions[field.id]}
                            onDecide={controller.decide}
                          />
                        </div>
                      </motion.div>
                    )}
                  </motion.article>
                );
              })}
            </div>
            <footer className="channel-footer">
              <p>
                A broken link marks disagreement, not a confirmed error. The
                reviewer makes the final call.
              </p>
              <KeyboardHint variation="channels" />
            </footer>
          </section>
        )}
      </div>
    </main>
  );
}
