import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ShieldCheck, Activity, Terminal, LogOut } from "lucide-react";
import { tokenScope, clearToken } from "../api/client";

interface HeaderProps {
  onToggleDebug: () => void;
  isDebugOpen: boolean;
}

export const Header: React.FC<HeaderProps> = ({ onToggleDebug, isDebugOpen }) => {
  const location = useLocation();
  const [token, setTokenScope] = useState(tokenScope());
  useEffect(() => {
    const update = () => setTokenScope(tokenScope());
    update();
    window.addEventListener("sekeyure-auth", update);
    return () => window.removeEventListener("sekeyure-auth", update);
  }, [location.pathname]);

  const handleLogout = () => {
    clearToken();
    window.location.href = "/login";
  };

  return (
    <header className="border-b border-instrument bg-parchment-50/90 backdrop-blur-sm sticky top-0 z-40">
      <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <Link to="/" className="flex items-center space-x-2 group">
            <div className="w-8 h-8 rounded bg-ink flex items-center justify-center text-parchment-100 group-hover:bg-hazard transition-colors">
              <ShieldCheck className="w-5 h-5 text-parchment-50" />
            </div>
            <div>
              <span className="font-serif font-bold text-lg tracking-tight text-ink">
                Sekeyure
              </span>
              <span className="ml-2 text-xs font-mono uppercase tracking-widest text-muted hidden sm:inline-block">
                MEASURING INSTRUMENT
              </span>
            </div>
          </Link>
        </div>

        <nav className="flex items-center space-x-1 sm:space-x-3 text-sm">
          <Link
            to="/"
            className={`px-3 py-1.5 rounded transition-colors ${
              location.pathname === "/"
                ? "bg-ink text-parchment-50 font-medium"
                : "text-ink/80 hover:bg-parchment-200"
            }`}
          >
            Overview
          </Link>

          <Link
            to="/register"
            className={`px-3 py-1.5 rounded transition-colors ${
              location.pathname === "/register" || location.pathname === "/enroll"
                ? "bg-ink text-parchment-50 font-medium"
                : "text-ink/80 hover:bg-parchment-200"
            }`}
          >
            Enrollment
          </Link>

          <Link
            to="/login"
            className={`px-3 py-1.5 rounded transition-colors ${
              location.pathname === "/login"
                ? "bg-ink text-parchment-50 font-medium"
                : "text-ink/80 hover:bg-parchment-200"
            }`}
          >
            Sign In
          </Link>

          {token && (
            <Link
              to="/dashboard"
              className={`px-3 py-1.5 rounded flex items-center space-x-1 transition-colors ${
                location.pathname === "/dashboard"
                  ? "bg-ink text-parchment-50 font-medium"
                  : "text-ink/80 hover:bg-parchment-200"
              }`}
            >
              <Activity className="w-4 h-4 text-emerald-600 inline" />
              <span>Dashboard{token === "telemetry" ? " (limited)" : ""}</span>
            </Link>
          )}

          <div className="h-4 w-px bg-instrument mx-1" />

          <button
            onClick={onToggleDebug}
            className={`px-2.5 py-1.5 rounded text-xs font-mono flex items-center space-x-1 border transition-colors ${
              isDebugOpen
                ? "bg-hazard text-white border-hazard"
                : "bg-parchment-200/80 border-instrument text-ink/70 hover:bg-parchment-300"
            }`}
            title="Toggle Debug Drawer (?debug=1)"
          >
            <Terminal className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">DEBUG</span>
          </button>

          {token && (
            <button
              onClick={handleLogout}
              className="p-1.5 rounded text-ink/60 hover:text-hazard transition-colors"
              title="Sign out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          )}
        </nav>
      </div>
    </header>
  );
};
