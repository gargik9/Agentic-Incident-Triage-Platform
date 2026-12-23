import { Routes, Route } from "react-router-dom";
import IncidentListPage from "./pages/IncidentListPage";
import IncidentDetailPage from "./pages/IncidentDetailPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<IncidentListPage />} />
      <Route path="/incidents/:id" element={<IncidentDetailPage />} />
    </Routes>
  );
}
