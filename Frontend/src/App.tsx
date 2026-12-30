import { Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { HealthProvider } from "@/state/HealthContext";
import { PlannerPage } from "@/pages/PlannerPage";
import { TripPage } from "@/pages/TripPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { NotFoundPage } from "@/pages/NotFoundPage";

export default function App() {
  return (
    <HealthProvider>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<PlannerPage />} />
          <Route path="/trips" element={<HistoryPage />} />
          <Route path="/trips/:tripId" element={<TripPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </HealthProvider>
  );
}
