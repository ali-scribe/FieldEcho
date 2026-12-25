import { useEffect, useState, type KeyboardEvent } from "react";
import { motion, useReducedMotion } from "motion/react";
import {
  SAMPLE_AUDIT,
  type FindingStatus,
  type ReviewerDecision,
} from "../data/sample";
import { usePrototypeState } from "../hooks/usePrototypeState";
import {
  AuditSetup,
  ExecutionView,
  MobileDecisionDock,
  PrototypeChooser,
  ReviewPanel,
  SampleNotice,
  StatusLabel,
  WorkflowNav,
} from "../components/Shared";

const statusColor: Record<FindingStatus, string> = {
  MATCH: "var(--tape-match)",
  POTENTIAL_MISMATCH: "var(--tape-mismatch)",
  NEEDS_REVIEW: "var(--tape-review)",
};

function formatTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.floor(seconds % 60);
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

const decisionLabels: Record<ReviewerDecision, string> = {
  ACCEPT: "Accepted",
  REJECT: "Rejected",
  FLAG: "Flagged",
};

export function TapeRoom() {
  const controller = usePrototypeState();
  const [playhead, setPlayhead] = useState(0);
  const [playing, setPlaying] = useState(false);
  const reduceMotion = useReducedMotion();
  const selected = controller.selectedField;

  useEffect(() => {
    setPlayhead(selected.prototypeTimestampSeconds);
  }, [selected.id, selected.prototypeTimestampSeconds]);

  useEffect(() => {
    if (!playing || reduceMotion) return;
    const timer = window.setInterval(() => {
      setPlayhead((current) => {
        const next = current + 0.35;
        return Math.min(SAMPLE_AUDIT.durationSeconds, next);
      });
    }, 100);
    return () => window.clearInterval(timer);
  }, [playing, reduceMotion]);

  useEffect(() => {
    if (playhead >= SAMPLE_AUDIT.durationSeconds) setPlaying(false);
  }, [playhead]);

  function seekFromWaveform(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    event.stopPropagation();
    const delta = event.key === "ArrowRight" ? 5 : -5;
    setPlayhead((current) =>
      Math.max(0, Math.min(SAMPLE_AUDIT.durationSeconds, current + delta)),
    );
  }

  function playOrJump() {
    if (reduceMotion) {
      setPlayhead(selected.prototypeTimestampSeconds);
      return;
    }
    setPlaying((current) => !current);
  }

  return (
    <main className="prototype-shell tape-room tape-studio">
      <header className="tape-topbar">
        <a className="tape-wordmark" href="/a" aria-label="FieldEcho Tape Room home">
          <span>FieldEcho</span>
          <span className="tape-wordmark__edition">Listening room</span>
        </a>
        <PrototypeChooser current="a" variation="tape" />
      </header>

      <div className="tape-wrap">
        <div className="tape-title-row">
          <div>
            <h1>Tape Room</h1>
            <p className="tape-subtitle">Household visit 014</p>
          </div>
        </div>

        <SampleNotice note="Waveform and cue times are synthetic. Timestamped audio is not connected." />

        <WorkflowNav
          current={controller.view}
          onChange={controller.setView}
          prototype="a"
        />

        {controller.view === "setup" ? (
          <AuditSetup controller={controller} variation="tape" />
        ) : controller.view === "execution" ? (
          <ExecutionView variation="tape" />
        ) : (
          <div className="tape-review" role="tabpanel" aria-label="Cue sheet">
            <section className="tape-deck">
              <div className="deck-heading">
                <div>
                  <p className="deck-label">Interview recording</p>
                  <h2>{SAMPLE_AUDIT.recordingName}</h2>
                </div>
                <span className="deck-duration">
                  {formatTime(SAMPLE_AUDIT.durationSeconds)} total
                </span>
              </div>

              <div className="waveform-panel">
                <div className="waveform-axis" aria-hidden="true">
                  <span>00:00</span>
                  <span>00:51</span>
                  <span>01:42</span>
                  <span>02:34</span>
                </div>
                <div className="waveform-stage">
                  <svg
                    className="waveform"
                    viewBox="0 0 1000 180"
                    role="slider"
                    tabIndex={0}
                    aria-label="Synthetic waveform playhead. Use left and right arrow keys to seek."
                    aria-valuemin={0}
                    aria-valuemax={SAMPLE_AUDIT.durationSeconds}
                    aria-valuenow={Math.round(playhead)}
                    onKeyDown={seekFromWaveform}
                  >
                    <line
                      className="waveform-center"
                      x1="0"
                      x2="1000"
                      y1="90"
                      y2="90"
                    />
                    {SAMPLE_AUDIT.mockWaveformPeaks.map((peak, index) => {
                      const height = peak * 116;
                      return (
                        <rect
                          key={index}
                          x={index * (1000 / SAMPLE_AUDIT.mockWaveformPeaks.length) + 1}
                          y={(180 - height) / 2}
                          width={Math.max(
                            3,
                            1000 / SAMPLE_AUDIT.mockWaveformPeaks.length - 2,
                          )}
                          height={height}
                          rx="2"
                          className="waveform-bar"
                        />
                      );
                    })}
                  </svg>
                  <motion.div
                    className="waveform-playhead"
                    animate={{
                      left: `${(playhead / SAMPLE_AUDIT.durationSeconds) * 100}%`,
                    }}
                    transition={{
                      type: "spring",
                      stiffness: 280,
                      damping: 30,
                      duration: reduceMotion ? 0 : undefined,
                    }}
                    aria-hidden="true"
                  />
                  {SAMPLE_AUDIT.fields.map((field) => {
                    const left =
                      (field.prototypeTimestampSeconds /
                        SAMPLE_AUDIT.durationSeconds) *
                      100;
                    return (
                      <button
                        key={field.id}
                        type="button"
                        className={`cue-pin cue-pin--${field.status.toLowerCase()} ${field.id === selected.id ? "is-selected" : ""}`}
                        style={{ left: `${left}%`, color: statusColor[field.status] }}
                        onClick={() => controller.selectField(field.id)}
                        aria-label={`Jump to sample cue ${formatTime(field.prototypeTimestampSeconds)}: ${field.question}. ${field.status.replaceAll("_", " ")}.`}
                      >
                        <span className="cue-pin__stem" aria-hidden="true" />
                        <span className="cue-pin__label">
                          {formatTime(field.prototypeTimestampSeconds)}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <div className="waveform-transport">
                  <button
                    type="button"
                    className="transport-button"
                    onClick={playOrJump}
                    aria-label={reduceMotion ? "Jump to selected cue" : playing ? "Pause sample playhead" : "Play sample playhead"}
                  >
                    <span aria-hidden="true">{reduceMotion ? "↦" : playing ? "Ⅱ" : "▶"}</span>
                    {reduceMotion ? "Jump to cue" : playing ? "Pause preview" : "Play preview"}
                  </button>
                  <span className="transport-time">
                    {formatTime(playhead)} <span>/</span>{" "}
                    {formatTime(SAMPLE_AUDIT.durationSeconds)}
                  </span>
                  <p>No recording is attached; transport moves a sample playhead only.</p>
                </div>
              </div>

              <div className="tape-cues">
                <div className="tape-cues__heading">
                  <span>CUE / FIELD</span>
                  <span>FORM ANSWER</span>
                  <span>VOICE ANSWER</span>
                  <span>RESULT</span>
                </div>
                {SAMPLE_AUDIT.fields.map((field, index) => {
                  const decision = controller.decisions[field.id];
                  return (
                    <button
                      type="button"
                      key={field.id}
                      className={`tape-cue-row ${field.id === selected.id ? "is-selected" : ""}`}
                      onClick={() => controller.selectField(field.id)}
                      aria-current={field.id === selected.id ? "true" : undefined}
                    >
                      <span className="tape-cue-row__question">
                        <span>{String(index + 1).padStart(2, "0")}</span>
                        <strong>{field.question}</strong>
                      </span>
                      <span className="tape-cue-row__answer">
                        {controller.submittedAnswers[field.id]}
                      </span>
                      <span className="tape-cue-row__answer">
                        {field.spokenAnswer}
                      </span>
                      <span className="tape-cue-row__result">
                        <StatusLabel status={field.status} compact />
                        {decision && (
                          <span className={`tape-decision-stamp tape-decision-stamp--${decision.toLowerCase()}`}>
                            {decisionLabels[decision]}
                          </span>
                        )}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            <ReviewPanel controller={controller} variation="tape" />
          </div>
        )}
        {controller.view === "review" && (
          <MobileDecisionDock
            variation="tape"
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
