import React, { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { Mail, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { AlertBanner, Button, Card, Input } from "../components/ui";

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.post<{ detail: string }>("/auth/forgot-password", {
        email: email.trim(),
      });
      setSubmittedMessage(
        res.data.detail ||
          "If an account with that email exists, a password reset link has been sent."
      );
    } catch (err: unknown) {
      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Unable to process password reset request. Please try again."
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
            Forgot Password
          </h1>
          <p className="mt-1 text-sm text-secondary">
            Enter your email address to receive a password reset link
          </p>
        </div>

        <Card>
          <form onSubmit={handleSubmit} className="space-y-4">
            {submittedMessage && (
              <AlertBanner
                variant="success"
                title="Request received"
                message={submittedMessage}
              />
            )}

            {error && <AlertBanner variant="error" title="Request failed" message={error} />}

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

            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              disabled={submitting}
              icon={Mail}
              className="w-full"
            >
              {submitting ? "Sending..." : "Send reset link"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-secondary">
            Remembered your password?{" "}
            <Link to="/login" className="font-medium text-electric-blue hover:underline">
              Back to sign in
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
};
