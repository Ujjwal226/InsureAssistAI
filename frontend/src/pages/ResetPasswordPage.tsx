import React, { FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { KeyRound, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { AlertBanner, Button, Card, Input } from "../components/ui";

export const ResetPasswordPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;

    if (!token.trim()) {
      setError("Missing or invalid password reset token.");
      return;
    }
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const res = await api.post<{ detail: string }>("/auth/reset-password", {
        token: token.trim(),
        new_password: newPassword,
      });
      setSuccessMessage(res.data.detail || "Password has been reset successfully.");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err: unknown) {
      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Invalid or expired password reset token."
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
            Reset Password
          </h1>
          <p className="mt-1 text-sm text-secondary">
            Choose a new password for your InsureAssist AI account
          </p>
        </div>

        <Card>
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {successMessage && (
              <AlertBanner
                variant="success"
                title="Password updated"
                message={successMessage}
              />
            )}

            {error && <AlertBanner variant="error" title="Reset failed" message={error} />}

            <Input
              label="New password"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              required
              autoComplete="new-password"
              disabled={submitting || Boolean(successMessage)}
            />

            <Input
              label="Confirm new password"
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your new password"
              required
              autoComplete="new-password"
              disabled={submitting || Boolean(successMessage)}
            />

            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              disabled={submitting || Boolean(successMessage)}
              icon={KeyRound}
              className="w-full"
            >
              {submitting ? "Resetting..." : "Reset password"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-secondary">
            <Link to="/login" className="font-medium text-electric-blue hover:underline">
              Back to sign in
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
};
