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

const decisionLabels = {
  ACCEPT: "Accepted",
  REJECT: "Rejected",
  FLAG: "Flagged",
} as const;

export function CaseFile() {
  const controller = usePrototypeState();
  const selected = controller.selectedField;
  const selectedIndex = controller.selectedIndex;
  const reduceMotion = useReducedMotion();
  const resolvedCount = Object.keys(controller.decisions).length;

  return (
    <main className="prototype-shell case-file">
      <header className="case-topbar">
        <a
          className="case-wordmark"
          href="/c"
          aria-label="FieldEcho Case File home"
        >
          FieldEcho <span>Case 014</span>
        </a>
        <PrototypeChooser current="c" variation="case" />
      </header>

      <div className="case-wrap">
        <div className="case-heading">
          <div>
            <h1>Review docket</h1>
            <p>{SAMPLE_AUDIT.name}</p>
          </div>
          <div className="case-progress" aria-label={`${resolvedCount} of ${SAMPLE_AUDIT.fields.length} decisions recorded`}>
            <span>{resolvedCount} / {SAMPLE_AUDIT.fields.length} reviewed</span>
            <div className="case-progress__track">
              <motion.div
                className="case-progress__fill"
                animate={{
                  width: `${(resolvedCount / SAMPLE_AUDIT.fields.length) * 100}%`,
                }}
                transition={{ duration: reduceMotion ? 0 : 0.25 }}
              />
            </div>
          </div>
        </div>

        <SampleNotice note="Sample answers and quotes only. Cue times are illustrative; no recording is connected." />

        <WorkflowNav
          current={controller.view}
          onChange={controller.setView}
          prototype="c"
        />

        {controller.view === "setup" ? (
          <AuditSetup controller={controller} variation="case" />
        ) : controller.view === "execution" ? (
          <ExecutionView variation="case" />
        ) : (
          <section
            className="case-workspace"
            role="tabpanel"
            aria-label="Review case file"
          >
            <nav className="case-queue" aria-label="Review fields">
              <div className="case-queue__heading">
                <h2>Fields</h2>
                <span>Choose an answer</span>
              </div>
              <ol>
                {SAMPLE_AUDIT.fields.map((field, index) => {
                  const decision = controller.decisions[field.id];
                  const isSelected = field.id === selected.id;
                  return (
                    <li key={field.id}>
                      <button
                        type="button"
                        className={isSelected ? "is-selected" : undefined}
                        aria-current={isSelected ? "true" : undefined}
                        onClick={() => controller.selectField(field.id)}
                      >
                        <span className="case-queue__index">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="case-queue__question">
                          {field.question}
                        </span>
                        <StatusLabel status={field.status} compact />
                        {decision && (
                          <motion.span
                            className={`case-stamp case-stamp--${decision.toLowerCase()}`}
                            initial={{ scale: reduceMotion ? 1 : 0.72, rotate: reduceMotion ? 0 : -7 }}
                            animate={{ scale: 1, rotate: 0 }}
                            transition={{ duration: reduceMotion ? 0 : 0.18 }}
                          >
                            {decisionLabels[decision]}
                          </motion.span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ol>
            </nav>

            <div className="case-detail">
              <AnimatePresence mode="wait" initial={false}>
                <motion.article
                  key={selected.id}
                  className="case-sheet"
                  aria-label={selected.question}
                  initial={{ opacity: 0, y: reduceMotion ? 0 : 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: reduceMotion ? 0 : -8 }}
                  transition={{ duration: reduceMotion ? 0 : 0.2 }}
                >
                  <div className="case-sheet__top">
                    <span>Field {String(selectedIndex + 1).padStart(2, "0")}</span>
                    <StatusLabel status={selected.status} />
                  </div>

                  <div className="case-comparison">
                    <div className="case-comparison__entry">
                      <span>Submitted answer</span>
                      <strong>{controller.submittedAnswers[selected.id]}</strong>
                    </div>
                    <span className="case-comparison__mark" aria-hidden="true">
                      {selected.status === "MATCH" ? "=" : "≠"}
                    </span>
                    <div className="case-comparison__entry case-comparison__entry--source">
                      <span>Interview supports</span>
                      <strong>{selected.spokenAnswer}</strong>
                    </div>
                  </div>

                  <div className="case-evidence">
                    <div className="case-evidence__line">
                      <span>Supporting excerpt</span>
                      <time>Sample offset {formatTime(selected.prototypeTimestampSeconds)}</time>
                    </div>
                    <blockquote>“{selected.evidenceQuote}”</blockquote>
                    <p>{selected.explanation}</p>
                  </div>

                  <div className="case-verification">
                    <span>Evidence check</span>
                    <strong>
                      {selected.verification === "SUPPORTED"
                        ? "Supported"
                        : "Needs a human read"}
                    </strong>
                    <span>{Math.round(selected.confidence * 100)}% confidence</span>
                  </div>

                  <div className="case-actions">
                    <span>Your decision</span>
                    <DecisionControls
                      variation="case"
                      decision={controller.decisions[selected.id]}
                      onDecide={controller.decide}
                    />
                  </div>
                  {controller.decisions[selected.id] && (
                    <p className="decision-record" role="status">
                      {decisionLabels[controller.decisions[selected.id]!]} this answer.
                    </p>
                  )}
                </motion.article>
              </AnimatePresence>
              <KeyboardHint variation="case" />
            </div>
          </section>
        )}
        {controller.view === "review" && (
          <MobileDecisionDock
            variation="case"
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
