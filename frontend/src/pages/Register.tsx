import React, { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { UserPlus, ArrowRight, AlertCircle } from "lucide-react";
import { api } from "../api/client";

export const Register: React.FC = () => {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match");
      return;
    }

    setIsLoading(true);
    try {
      await api.register(username.trim(), password);
      // Only the username carries over: the password is never stored in the browser
      sessionStorage.setItem("enroll_username", username.trim());
      sessionStorage.removeItem("enroll_collected");
      navigate("/enroll");
    } catch (err: any) {
      setError(err.message || "Registration failed");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto py-12 px-4">
      <div className="bg-parchment-50 border border-instrument rounded-lg p-6 sm:p-8 shadow-instrument">
        <div className="flex items-center space-x-3 mb-6">
          <div className="w-10 h-10 rounded bg-ink flex items-center justify-center text-parchment-50">
            <UserPlus className="w-5 h-5" />
          </div>
          <div>
            <h2 className="font-serif font-bold text-2xl text-ink">
              Create Profile
            </h2>
            <span className="text-xs font-mono text-muted uppercase tracking-wider">
              STEP 1 OF 2 // ENROLLMENT SETUP
            </span>
          </div>
        </div>

        {/* Note on 20 samples */}
        <div className="bg-parchment-200/70 border border-instrument rounded p-3 mb-6 text-xs font-mono text-ink/80 leading-relaxed">
          <strong className="block text-ink font-bold mb-1">Calibration Requirement:</strong>
          In the next step, you will type your password <strong>20 times</strong> at your normal cadence so the Gaussian model can learn your personal flight and hold rhythm.
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-mono p-3 rounded mb-6 flex items-start space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-mono text-muted mb-1 uppercase tracking-wider">
              Username
            </label>
            <input
              type="text"
              required
              minLength={3}
              maxLength={50}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-instrument rounded font-mono text-sm focus:outline-none focus:ring-2 focus:ring-ink"
              placeholder="e.g. jdoe"
              autoFocus
            />
          </div>

          <div>
            <label className="block text-xs font-mono text-muted mb-1 uppercase tracking-wider">
              Password (min 8 characters)
            </label>
            <input
              type="password"
              required
              minLength={8}
              maxLength={64}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-instrument rounded font-mono text-sm focus:outline-none focus:ring-2 focus:ring-ink"
              placeholder="••••••••"
            />
          </div>

          <div>
            <label className="block text-xs font-mono text-muted mb-1 uppercase tracking-wider">
              Confirm Password
            </label>
            <input
              type="password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-instrument rounded font-mono text-sm focus:outline-none focus:ring-2 focus:ring-ink"
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full mt-4 py-2.5 px-4 bg-ink hover:bg-ink-deep text-parchment-50 font-mono text-xs font-bold rounded flex items-center justify-center space-x-2 transition-colors disabled:opacity-50"
          >
            <span>{isLoading ? "Creating Profile..." : "Proceed to Rhythm Enrollment"}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>

        <p className="mt-6 text-center text-xs font-mono text-muted">
          Already enrolled?{" "}
          <Link to="/login" className="text-ink font-bold hover:underline">
            Sign in here
          </Link>
        </p>
      </div>
    </div>
  );
};
