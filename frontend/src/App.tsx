import { lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Dashboard } from "./pages/Dashboard";

// Lazy-load so Three.js never touches the main bundle
const ZenArena = lazy(() =>
  import("./pages/ZenArena").then((m) => ({ default: m.ZenArena }))
);

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route
          path="/zen"
          element={
            <Suspense fallback={<div style={{ background: "#02010a", height: "100vh" }} />}>
              <ZenArena />
            </Suspense>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
