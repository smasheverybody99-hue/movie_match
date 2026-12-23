import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";

import { useAssistantEnabled } from "../lib/useAssistantEnabled";

/**
 * /assistant only while the server offers it; otherwise back to Home, the way the Android
 * app leaves its Assistant tab (TZ 1.38). Nothing is shown while /me is still loading, so
 * the screen never flashes before going away.
 */
export function AssistantRoute({ children }: { children: ReactNode }) {
  const enabled = useAssistantEnabled();
  if (enabled === undefined) return null;
  if (!enabled) return <Navigate to="/" replace />;
  return <>{children}</>;
}
