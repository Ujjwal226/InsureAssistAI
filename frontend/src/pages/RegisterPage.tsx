import React, { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AlertBanner, Button, Card, Input } from "../components/ui";

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;

    if (!fullName.trim() || !email.trim()) {
      setError("Full name and email are required.");
      return;
    }

    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      await register(email.trim(), password, fullName.trim());
      navigate("/login", { replace: true, state: { registered: true } });
    } catch (err: unknown) {
      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Registration failed. Please verify your details and try again."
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
            Create Account
          </h1>
          <p className="mt-1 text-sm text-secondary">
            Register for an InsureAssist AI workspace account
          </p>
        </div>

        <Card>
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {error && <AlertBanner variant="error" title="Registration failed" message={error} />}

            <Input
              label="Full name"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Jane Doe"
              required
              autoComplete="name"
              disabled={submitting}
            />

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
              placeholder="Minimum 8 characters"
              required
              minLength={8}
              autoComplete="new-password"
              disabled={submitting}
            />

            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              disabled={submitting}
              icon={UserPlus}
              className="w-full"
            >
              {submitting ? "Creating account..." : "Create account"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-secondary">
            Already have an account?{" "}
            <Link to="/login" className="font-medium text-electric-blue hover:underline">
              Sign in
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
};
