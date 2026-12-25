import { Navigate, Route, Routes } from "react-router-dom";
import { TapeRoom } from "./prototypes/TapeRoom";
import { TranscriptMargins } from "./prototypes/TranscriptMargins";
import { CaseFile } from "./prototypes/CaseFile";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/a" replace />} />
      <Route path="/a" element={<TapeRoom />} />
      <Route path="/b" element={<TranscriptMargins />} />
      <Route path="/c" element={<CaseFile />} />
      <Route path="*" element={<Navigate to="/a" replace />} />
    </Routes>
  );
}
