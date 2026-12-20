import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ToastProvider } from "@/components/ui/toast";
import { AccountGate } from "./AccountGate";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ToastProvider>
      <AccountGate />
    </ToastProvider>
  </StrictMode>
);
