import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api/client";
import { ForgotPasswordPage } from "../pages/ForgotPasswordPage";
import { ResetPasswordPage } from "../pages/ResetPasswordPage";

describe("Password Recovery Pages", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("submits forgot-password and displays generic confirmation", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
      data: { detail: "If an account with that email exists, a password reset link has been sent." },
    });

    render(
      <MemoryRouter initialEntries={["/forgot-password"]}>
        <Routes>
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        </Routes>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("you@company.com"), {
      target: { value: "user@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /send reset link/i }));

    await waitFor(() =>
      expect(
        screen.getByText(/if an account with that email exists/i)
      ).toBeInTheDocument()
    );
    expect(postSpy).toHaveBeenCalledWith("/auth/forgot-password", {
      email: "user@example.com",
    });
  });

  it("validates password length and mismatch, and handles reset success", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
      data: { detail: "Password has been reset successfully." },
    });

    render(
      <MemoryRouter initialEntries={["/reset-password?token=valid-reset-token-123456"]}>
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
        </Routes>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("Minimum 8 characters"), {
      target: { value: "short" },
    });
    fireEvent.change(screen.getByPlaceholderText("Re-enter your new password"), {
      target: { value: "short" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));
    await waitFor(() =>
      expect(screen.getByText("Password must be at least 8 characters.")).toBeInTheDocument()
    );

    fireEvent.change(screen.getByPlaceholderText("Minimum 8 characters"), {
      target: { value: "NewStrongPass123!" },
    });
    fireEvent.change(screen.getByPlaceholderText("Re-enter your new password"), {
      target: { value: "DifferentPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));
    await waitFor(() =>
      expect(screen.getByText("Passwords do not match.")).toBeInTheDocument()
    );

    fireEvent.change(screen.getByPlaceholderText("Re-enter your new password"), {
      target: { value: "NewStrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() =>
      expect(screen.getByText("Password has been reset successfully.")).toBeInTheDocument()
    );
    expect(postSpy).toHaveBeenCalledWith("/auth/reset-password", {
      token: "valid-reset-token-123456",
      new_password: "NewStrongPass123!",
    });
  });

  it("displays backend error for invalid or expired reset token", async () => {
    vi.spyOn(api, "post").mockRejectedValueOnce({
      response: { status: 400, data: { detail: "Password reset token has expired." } },
    });

    render(
      <MemoryRouter initialEntries={["/reset-password?token=expired-token-12345678"]}>
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
        </Routes>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("Minimum 8 characters"), {
      target: { value: "NewStrongPass123!" },
    });
    fireEvent.change(screen.getByPlaceholderText("Re-enter your new password"), {
      target: { value: "NewStrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() =>
      expect(screen.getByText("Password reset token has expired.")).toBeInTheDocument()
    );
  });
});
