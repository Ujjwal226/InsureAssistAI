import React, { FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { LogIn, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AlertBanner, Button, Card, Input } from "../components/ui";

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: { pathname?: string }; registered?: boolean } | null);
  const redirectTo = from?.from?.pathname || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(redirectTo, { replace: true });
    } catch (err: unknown) {
      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Sign in failed. Please check your credentials."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-workspace px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-charcoal text-white">
            <ShieldCheck className="h-6 w-6 text-electric-blue" />
          </div>
          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-charcoal">
            InsureAssist AI
          </h1>
          <p className="mt-1 text-sm text-secondary">
            Sign in to access your claims and policy intelligence workspace
          </p>
        </div>

        <Card>
          <form onSubmit={handleSubmit} className="space-y-4">
            {from?.registered && (
              <AlertBanner
                variant="success"
                title="Account created"
                message="Your account has been registered. Please sign in to continue."
              />
            )}

            {error && <AlertBanner variant="error" title="Sign in failed" message={error} />}

            <Input
              label="Email address"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              required
              autoComplete="email"
              disabled={submitting}
            />

            <Input
              label="Password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              autoComplete="current-password"
              disabled={submitting}
            />

            <div className="flex justify-end">
              <Link
                to="/forgot-password"
                className="text-xs font-medium text-electric-blue hover:underline"
              >
                Forgot password?
              </Link>
            </div>

            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              disabled={submitting}
              icon={LogIn}
              className="w-full"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-secondary">
            Need an account?{" "}
            <Link to="/register" className="font-medium text-electric-blue hover:underline">
              Create an account
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
};
