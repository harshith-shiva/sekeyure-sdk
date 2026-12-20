import React, { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Header } from "./components/Header";
import { DebugDrawer } from "./components/DebugDrawer";
import { Home } from "./pages/Home";
import { Register } from "./pages/Register";
import { Enrollment } from "./pages/Enrollment";
import { Login } from "./pages/Login";
import { Dashboard } from "./pages/Dashboard";

export const App: React.FC = () => {
  const [isDebugOpen, setIsDebugOpen] = useState(false);
  const [lastApiResponse, setLastApiResponse] = useState<any>(null);

  // Check ?debug=1 in query string
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("debug") === "1") {
      setIsDebugOpen(true);
    }
  }, []);

  return (
    <BrowserRouter>
      <div className="min-h-screen flex flex-col">
        <Header
          onToggleDebug={() => setIsDebugOpen((prev) => !prev)}
          isDebugOpen={isDebugOpen}
        />

        <main className="flex-1 pb-16">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/register" element={<Register />} />
            <Route path="/enroll" element={<Enrollment />} />
            <Route
              path="/login"
              element={
                <Login
                  onApiResponse={(res) => setLastApiResponse(res)}
                />
              }
            />
            <Route path="/dashboard" element={<Dashboard />} />
          </Routes>
        </main>

        <footer className="border-t border-instrument py-6 text-center text-xs font-mono text-muted bg-parchment-50/50">
          <div className="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
            <span>SEKEYURE SDK // ZERO-KNOWLEDGE BEHAVIOURAL TELEMETRY</span>
            <span>POWERED BY LEDOIT-WOLF SHRINKAGE &amp; CONTROL CHARTS</span>
          </div>
        </footer>

        <DebugDrawer
          isOpen={isDebugOpen}
          onClose={() => setIsDebugOpen(false)}
          lastApiResponse={lastApiResponse}
          outlierPositions={lastApiResponse?.signals?.outlier_positions || []}
        />
      </div>
    </BrowserRouter>
  );
};

export default App;
