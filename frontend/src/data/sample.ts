export type FindingStatus =
  | "MATCH"
  | "POTENTIAL_MISMATCH"
  | "NEEDS_REVIEW";

export type VerificationStatus = "SUPPORTED" | "UNCERTAIN";

export type ReviewerDecision = "ACCEPT" | "REJECT" | "FLAG";

export type PrototypeView = "setup" | "review" | "execution";

export interface SampleField {
  id: string;
  question: string;
  answerType: string;
  submittedAnswer: string;
  spokenAnswer: string;
  status: FindingStatus;
  verification: VerificationStatus;
  evidenceQuote: string;
  explanation: string;
  confidence: number;
  prototypeTimestampSeconds: number;
}

export interface PipelineStage {
  id: string;
  label: string;
  note: string;
  elapsed: string;
}

export interface AuditSample {
  name: string;
  sampleLabel: "Sample data";
  recordingName: string;
  durationSeconds: number;
  fields: SampleField[];
  mockWaveformPeaks: number[];
  pipeline: PipelineStage[];
  capabilities: {
    backendConnected: false;
    realAudioIncluded: false;
    waveformIsSynthetic: true;
    timestampsAreIllustrative: true;
  };
}

export const SAMPLE_AUDIT: AuditSample = {
  name: "Household visit 014",
  sampleLabel: "Sample data",
  recordingName: "household-visit-014.wav",
  durationSeconds: 154,
  fields: [
    {
      id: "age",
      question: "How old are you?",
      answerType: "Integer",
      submittedAnswer: "53",
      spokenAnswer: "35",
      status: "POTENTIAL_MISMATCH",
      verification: "SUPPORTED",
      evidenceQuote: "I am thirty-five years old.",
      explanation: "The respondent states thirty-five; the submitted value is 53.",
      confidence: 0.96,
      prototypeTimestampSeconds: 27,
    },
    {
      id: "household_size",
      question: "How many people live in your household?",
      answerType: "Integer",
      submittedAnswer: "6",
      spokenAnswer: "6",
      status: "MATCH",
      verification: "SUPPORTED",
      evidenceQuote: "There are six of us living here.",
      explanation: "The spoken count and submitted answer agree.",
      confidence: 0.91,
      prototypeTimestampSeconds: 74,
    },
    {
      id: "district",
      question: "Which district do you live in?",
      answerType: "Text",
      submittedAnswer: "Sector 4",
      spokenAnswer: "Unclear",
      status: "NEEDS_REVIEW",
      verification: "UNCERTAIN",
      evidenceQuote: "We stay around there, near Sector Four, I think.",
      explanation: "The answer is tentative and does not clearly identify a district.",
      confidence: 0.48,
      prototypeTimestampSeconds: 119,
    },
  ],
  mockWaveformPeaks: [
    0.18, 0.3, 0.23, 0.39, 0.55, 0.32, 0.24, 0.48, 0.66, 0.51, 0.35, 0.22,
    0.42, 0.7, 0.82, 0.56, 0.34, 0.28, 0.47, 0.62, 0.43, 0.31, 0.53, 0.76,
    0.59, 0.4, 0.27, 0.36, 0.58, 0.79, 0.61, 0.44, 0.3, 0.21, 0.35, 0.52,
    0.73, 0.57, 0.39, 0.26, 0.45, 0.68, 0.84, 0.63, 0.46, 0.32, 0.24, 0.4,
    0.64, 0.78, 0.56, 0.37, 0.28, 0.49, 0.71, 0.58, 0.41, 0.3, 0.2, 0.33,
    0.51, 0.69, 0.54, 0.38, 0.25, 0.42, 0.63, 0.8, 0.6, 0.43, 0.31, 0.22,
    0.37, 0.57, 0.74, 0.56, 0.4, 0.29, 0.45, 0.67, 0.83, 0.62, 0.44, 0.3,
    0.2, 0.36, 0.55, 0.72, 0.54, 0.38, 0.27, 0.43, 0.65, 0.79, 0.59, 0.42,
    0.29, 0.19, 0.34, 0.53, 0.69, 0.51, 0.36, 0.25, 0.4, 0.61, 0.77, 0.57,
    0.4, 0.28, 0.2, 0.35, 0.55, 0.72, 0.54, 0.38, 0.27, 0.43, 0.64, 0.8,
  ],
  pipeline: [
    {
      id: "audio",
      label: "Recording received",
      note: "Illustrative input only; no audio file is bundled.",
      elapsed: "00:00",
    },
    {
      id: "extract",
      label: "Candidate answers extracted",
      note: "A model would produce answers and supporting quotes.",
      elapsed: "00:08",
    },
    {
      id: "verify",
      label: "Evidence checked",
      note: "Quotes are checked for presence, speaker, and support.",
      elapsed: "00:14",
    },
    {
      id: "compare",
      label: "Answers compared",
      note: "Deterministic comparison; ready for human review.",
      elapsed: "00:15",
    },
  ],
  capabilities: {
    backendConnected: false,
    realAudioIncluded: false,
    waveformIsSynthetic: true,
    timestampsAreIllustrative: true,
  },
};

export const PROTOTYPES = [
  { id: "a", name: "Tape Room", label: "A" },
  { id: "b", name: "Margin Notes", label: "B" },
  { id: "c", name: "Case File", label: "C" },
] as const;

export type PrototypeId = (typeof PROTOTYPES)[number]["id"];
