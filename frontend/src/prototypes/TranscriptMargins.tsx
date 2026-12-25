import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { SAMPLE_AUDIT } from "../data/sample";
import { usePrototypeState } from "../hooks/usePrototypeState";
import {
  AuditSetup,
  DecisionControls,
  ExecutionView,
  KeyboardHint,
  MobileDecisionDock,
  PrototypeChooser,
  SampleNotice,
  StatusLabel,
  WorkflowNav,
} from "../components/Shared";

function formatTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.floor(seconds % 60);
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

export function TranscriptMargins() {
  const controller = usePrototypeState();
  const selected = controller.selectedField;
  const reduceMotion = useReducedMotion();

  return (
    <main className="prototype-shell margin-notes">
      <header className="margin-topbar">
        <a
          className="margin-wordmark"
          href="/b"
          aria-label="FieldEcho Margin Notes home"
        >
          FieldEcho
          <span>Field review</span>
        </a>
        <PrototypeChooser current="b" variation="margin" />
      </header>

      <div className="margin-wrap">
        <div className="margin-heading">
          <div>
            <h1>Margin Notes</h1>
            <p>Household visit 014</p>
          </div>
          <span className="margin-edition">Interview transcript</span>
        </div>

        <SampleNotice note="Transcript excerpts and cue times are illustrative. No recording is connected." />

        <WorkflowNav
          current={controller.view}
          onChange={controller.setView}
          prototype="b"
        />

        {controller.view === "setup" ? (
          <AuditSetup controller={controller} variation="margin" />
        ) : controller.view === "execution" ? (
          <ExecutionView variation="margin" />
        ) : (
          <section
            className="margin-workspace"
            role="tabpanel"
            aria-label="Transcript and answer review"
          >
            <aside className="margin-index" aria-label="Select a survey field">
              <h2>Answer index</h2>
              <ol>
                {SAMPLE_AUDIT.fields.map((field, index) => {
                  const decision = controller.decisions[field.id];
                  return (
                    <li key={field.id}>
                      <button
                        type="button"
                        className={
                          field.id === selected.id ? "is-selected" : undefined
                        }
                        aria-current={field.id === selected.id ? "true" : undefined}
                        onClick={() => controller.selectField(field.id)}
                      >
                        <span className="margin-index__number">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="margin-index__question">
                          {field.question}
                        </span>
                        <span className="margin-index__time">
                          {formatTime(field.prototypeTimestampSeconds)}
                        </span>
                        {decision && (
                          <span
                            className={`margin-index__decision margin-index__decision--${decision.toLowerCase()}`}
                          >
                            {decision.toLowerCase()}
                          </span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ol>
            </aside>

            <div className="margin-transcript">
              <div className="margin-transcript__heading">
                <h2>Interview excerpts</h2>
                <span>Select a passage to inspect its answer</span>
              </div>
              <div className="margin-passages">
                {SAMPLE_AUDIT.fields.map((field, index) => {
                  const isSelected = field.id === selected.id;
                  return (
                    <motion.article
                      key={field.id}
                      layout
                      className={`margin-passage ${isSelected ? "is-selected" : ""}`}
                      transition={{
                        layout: { duration: reduceMotion ? 0 : 0.3 },
                      }}
                    >
                      <button
                        type="button"
                        aria-pressed={isSelected}
                        aria-label={`Inspect excerpt for ${field.question}`}
                        onClick={() => controller.selectField(field.id)}
                      >
                        <span className="margin-passage__index">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <blockquote>“{field.evidenceQuote}”</blockquote>
                        <span className="margin-passage__time">
                          Sample offset {formatTime(field.prototypeTimestampSeconds)}
                        </span>
                        {isSelected && (
                          <motion.span
                            layoutId="margin-ink"
                            className="margin-passage__ink"
                            transition={{
                              type: "spring",
                              stiffness: 280,
                              damping: 30,
                              duration: reduceMotion ? 0 : undefined,
                            }}
                            aria-hidden="true"
                          />
                        )}
                      </button>
                    </motion.article>
                  );
                })}
              </div>
              <p className="margin-footnote">
                Sample transcript only. The excerpts do not represent a full
                recording.
              </p>
            </div>

            <AnimatePresence mode="wait" initial={false}>
              <motion.aside
                key={selected.id}
                className="margin-annotation"
                aria-label="Selected answer annotation"
                initial={{ opacity: 0, x: reduceMotion ? 0 : 12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: reduceMotion ? 0 : -8 }}
                transition={{ duration: reduceMotion ? 0 : 0.2 }}
              >
                <div className="margin-annotation__status">
                  <span>Selected answer</span>
                  <StatusLabel status={selected.status} />
                </div>
                <h2>{selected.question}</h2>
                <dl className="margin-values">
                  <div>
                    <dt>Submitted</dt>
                    <dd
                      className={
                        selected.status === "POTENTIAL_MISMATCH"
                          ? "margin-values__correction"
                          : undefined
                      }
                    >
                      {controller.submittedAnswers[selected.id]}
                    </dd>
                  </div>
                  <div>
                    <dt>Heard in excerpt</dt>
                    <dd>{selected.spokenAnswer}</dd>
                  </div>
                </dl>
                <p className="margin-explanation">{selected.explanation}</p>
                <div className="margin-confidence">
                  <span>Evidence confidence</span>
                  <strong>{Math.round(selected.confidence * 100)}%</strong>
                </div>
                <DecisionControls
                  variation="margin"
                  decision={controller.decisions[selected.id]}
                  onDecide={controller.decide}
                />
                {controller.decisions[selected.id] && (
                  <p className="decision-record" role="status">
                    Recorded {controller.decisions[selected.id]?.toLowerCase()}.
                  </p>
                )}
              </motion.aside>
            </AnimatePresence>
            <KeyboardHint variation="margin" />
          </section>
        )}
        {controller.view === "review" && (
          <MobileDecisionDock
            variation="margin"
            field={selected}
            submittedAnswer={controller.submittedAnswers[selected.id]}
            decision={controller.decisions[selected.id]}
            onDecide={controller.decide}
          />
        )}
      </div>
    </main>
  );
}
