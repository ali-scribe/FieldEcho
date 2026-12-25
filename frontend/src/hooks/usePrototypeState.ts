import { useCallback, useEffect, useMemo, useState } from "react";
import {
  SAMPLE_AUDIT,
  type PrototypeView,
  type ReviewerDecision,
} from "../data/sample";

const initialAnswers = Object.fromEntries(
  SAMPLE_AUDIT.fields.map((field) => [field.id, field.submittedAnswer]),
);

export function usePrototypeState() {
  const [view, setView] = useState<PrototypeView>("review");
  const [selectedFieldId, setSelectedFieldId] = useState(
    SAMPLE_AUDIT.fields[0].id,
  );
  const [decisions, setDecisions] = useState<
    Partial<Record<string, ReviewerDecision>>
  >({});
  const [submittedAnswers, setSubmittedAnswers] = useState(initialAnswers);
  const [recordingName, setRecordingName] = useState("");
  const [isRunning, setIsRunning] = useState(false);

  const selectedIndex = useMemo(
    () => SAMPLE_AUDIT.fields.findIndex((field) => field.id === selectedFieldId),
    [selectedFieldId],
  );
  const selectedField = SAMPLE_AUDIT.fields[selectedIndex] ?? SAMPLE_AUDIT.fields[0];

  const selectRelative = useCallback((direction: -1 | 1) => {
    setSelectedFieldId((current) => {
      const currentIndex = SAMPLE_AUDIT.fields.findIndex(
        (field) => field.id === current,
      );
      const nextIndex =
        (currentIndex + direction + SAMPLE_AUDIT.fields.length) %
        SAMPLE_AUDIT.fields.length;
      return SAMPLE_AUDIT.fields[nextIndex].id;
    });
  }, []);

  const decide = useCallback((decision: ReviewerDecision) => {
    setDecisions((current) => ({ ...current, [selectedFieldId]: decision }));
    selectRelative(1);
  }, [selectedFieldId, selectRelative]);

  const updateAnswer = useCallback((fieldId: string, value: string) => {
    setSubmittedAnswers((current) => ({ ...current, [fieldId]: value }));
  }, []);

  const runAudit = useCallback(() => {
    setIsRunning(true);
  }, []);

  useEffect(() => {
    if (!isRunning) return;
    const timer = window.setTimeout(() => {
      setIsRunning(false);
      setView("review");
    }, 1400);
    return () => window.clearTimeout(timer);
  }, [isRunning]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target;
      if (
        target instanceof HTMLElement &&
        target.closest("input, textarea, select, [contenteditable='true']")
      ) {
        return;
      }

      if (event.altKey || event.ctrlKey || event.metaKey || view !== "review") {
        return;
      }

      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        selectRelative(event.key === "ArrowDown" ? 1 : -1);
        return;
      }

      const decisionKeys: Record<string, ReviewerDecision> = {
        a: "ACCEPT",
        r: "REJECT",
        f: "FLAG",
      };
      const decision = decisionKeys[event.key.toLowerCase()];
      if (decision) {
        event.preventDefault();
        decide(decision);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [decide, selectRelative, view]);

  return {
    view,
    setView,
    selectedFieldId,
    selectedField,
    selectedIndex,
    selectField: setSelectedFieldId,
    selectRelative,
    decisions,
    decide,
    submittedAnswers,
    updateAnswer,
    recordingName,
    setRecordingName,
    isRunning,
    runAudit,
  };
}

export type PrototypeController = ReturnType<typeof usePrototypeState>;
