import { createContext, useContext, type ReactNode } from "react";
import { useHealth, type HealthState } from "@/hooks/useHealth";

const HealthContext = createContext<HealthState | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const health = useHealth();
  return <HealthContext.Provider value={health}>{children}</HealthContext.Provider>;
}

export function useHealthContext(): HealthState {
  const context = useContext(HealthContext);
  if (!context) throw new Error("useHealthContext must be used inside HealthProvider");
  return context;
}
