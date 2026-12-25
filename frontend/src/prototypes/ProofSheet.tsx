import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { SAMPLE_AUDIT } from "../data/sample";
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

export function ProofSheet() {
  const controller = usePrototypeState();
  const reduceMotion = useReducedMotion();
  const attentionCount = SAMPLE_AUDIT.fields.filter(
    (field) => field.status !== "MATCH",
  ).length;

  return (
    <main className="prototype-shell proof-sheet">
      <header className="proof-masthead">
        <div className="proof-issue">
          <span>FIELD NOTES</span>
          <span>VOL. 01 / SAMPLE FILE</span>
        </div>
        <div className="proof-brand-row">
          <a className="proof-wordmark" href="/b" aria-label="FieldEcho Proof Sheet home">
            FieldEcho<span>.</span>
          </a>
          <PrototypeChooser current="b" variation="proof" />
        </div>
        <div className="proof-rule" />
      </header>

      <div className="proof-wrap">
        <div className="proof-document-head">
          <div>
            <p className="proof-overline">REVIEW COPY / HOUSEHOLD VISIT 014</p>
            <h1>Proof Sheet</h1>
            <p className="proof-deck">
              Read the submitted answers against the words that support them.
            </p>
          </div>
          <div className="proof-count">
            <span>{attentionCount}</span>
            <span>fields need a closer read</span>
          </div>
        </div>

        <SampleNotice note="All answers, quotes, and annotations are synthetic examples." />

        <WorkflowNav
          current={controller.view}
          onChange={controller.setView}
          prototype="b"
        />

        {controller.view === "setup" ? (
          <AuditSetup controller={controller} variation="proof" />
        ) : controller.view === "execution" ? (
          <ExecutionView variation="proof" />
        ) : (
          <section
            className="proof-reading"
            role="tabpanel"
            aria-label="Proofread survey answers"
          >
            <div className="proof-column-head">
              <span>FIELD / QUESTION</span>
              <span>SUBMITTED</span>
              <span>READ AGAINST THE RECORDING</span>
            </div>
            <div className="proof-lines">
              {SAMPLE_AUDIT.fields.map((field, index) => {
                const isSelected = field.id === controller.selectedFieldId;
                const decision = controller.decisions[field.id];
                return (
                  <motion.article
                    key={field.id}
                    layout
                    className={`proof-line ${isSelected ? "is-selected" : ""} proof-line--${field.status.toLowerCase()}`}
                    transition={{
                      layout: { duration: reduceMotion ? 0 : 0.28 },
                    }}
                  >
                    <span className="proof-line__number">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <div className="proof-line__body">
                      <div className="proof-line__question">
                        <button
                          type="button"
                          className="proof-question-button"
                          onClick={() => controller.selectField(field.id)}
                          aria-pressed={isSelected}
                        >
                          {field.question}
                        </button>
                        <span className="proof-type">{field.answerType}</span>
                        <StatusLabel status={field.status} compact />
                      </div>

                      <div className="proof-answer-compare">
                        <div className="proof-submitted">
                          <span className="proof-field-label">submitted</span>
                          <strong>{controller.submittedAnswers[field.id]}</strong>
                          {field.status === "POTENTIAL_MISMATCH" && isSelected && (
                            <motion.span
                              className="proof-strike"
                              initial={{ scaleX: 0 }}
                              animate={{ scaleX: 1 }}
                              transition={{
                                duration: reduceMotion ? 0 : 0.38,
                                delay: reduceMotion ? 0 : 0.1,
                              }}
                              aria-hidden="true"
                            />
                          )}
                        </div>
                        <span className="proof-compares" aria-hidden="true">
                          {field.status === "MATCH" ? "=" : "↔"}
                        </span>
                        <div className="proof-spoken">
                          <span className="proof-field-label">spoken</span>
                          <strong>{field.spokenAnswer}</strong>
                        </div>
                      </div>

                      <AnimatePresence initial={false}>
                        {isSelected && (
                          <motion.div
                            className="proof-annotation"
                            initial={{ opacity: 0, height: 0 }}
                            animate={{ opacity: 1, height: "auto" }}
                            exit={{ opacity: 0, height: 0 }}
                            transition={{ duration: reduceMotion ? 0 : 0.24 }}
                          >
                            <svg
                              className="proof-annotation__mark"
                              viewBox="0 0 96 16"
                              aria-hidden="true"
                            >
                              <motion.path
                                d="M2 11 C18 3, 29 14, 46 8 S76 4,94 9"
                                initial={{ pathLength: 0 }}
                                animate={{ pathLength: 1 }}
                                transition={{ duration: reduceMotion ? 0 : 0.38 }}
                              />
                            </svg>
                            <div className="proof-annotation__quote">
                              <span>LISTENING NOTE</span>
                              <blockquote>“{field.evidenceQuote}”</blockquote>
                              <p>{field.explanation}</p>
                            </div>
                            <div className="proof-annotation__confidence">
                              {Math.round(field.confidence * 100)}%
                              <span>confidence</span>
                            </div>
                            <DecisionControls
                              variation="proof"
                              decision={decision}
                              onDecide={controller.decide}
                            />
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                  </motion.article>
                );
              })}
            </div>
            <div className="proof-footer">
              <p>
                The recording itself is not attached in this study. Quote
                placement is illustrative.
              </p>
              <KeyboardHint variation="proof" />
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
