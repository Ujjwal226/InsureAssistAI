import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api, getAccessToken, setAccessToken } from "../api/client";
import { AuthProvider, useAuth } from "../context/AuthContext";
import { ProtectedRoute } from "../components/ProtectedRoute";
import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";

const mockUserA = {
  id: "user-a-id",
  email: "usera@example.com",
  full_name: "User A",
  role: "user",
  is_active: true,
  is_verified: true,
  created_at: "2026-01-01T00:00:00Z",
};

const mockUserB = {
  id: "user-b-id",
  email: "userb@example.com",
  full_name: "User B",
  role: "user",
  is_active: true,
  is_verified: false,
  created_at: "2026-01-01T00:00:00Z",
};

const AuthProbe = () => {
  const { user, accessToken, logout, login } = useAuth();
  return (
    <div>
      <span data-testid="user-email">{user?.email ?? "none"}</span>
      <span data-testid="user-verified">{String(user?.is_verified ?? false)}</span>
      <span data-testid="token-present">{String(Boolean(accessToken))}</span>
      <button onClick={() => void logout()}>Logout</button>
      <button onClick={() => void login("userb@example.com", "StrongPass123!")}>
        SwitchToB
      </button>
    </div>
  );
};

describe("Phase 3.6 Frontend Authentication", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setAccessToken(null);
  });

  it("1. LoginPage succeeds and navigates to protected route, and shows error on invalid credentials", async () => {
    const postSpy = vi.spyOn(api, "post").mockImplementation(async (url) => {
      if (url === "/auth/refresh") throw new Error("No cookie");
      if (url === "/auth/login") {
        return {
          data: {
            access_token: "jwt-a",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserA,
          },
        };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AuthProbe />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByPlaceholderText("you@company.com")).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText("you@company.com"), {
      target: { value: "usera@example.com" },
    });
    fireEvent.change(screen.getByPlaceholderText("Enter your password"), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => expect(screen.getByTestId("user-email")).toHaveTextContent("usera@example.com"));
    expect(getAccessToken()).toBe("jwt-a");
    expect(postSpy).toHaveBeenCalledWith("/auth/login", {
      email: "usera@example.com",
      password: "StrongPass123!",
    });
  });

  it("1b. LoginPage displays backend error on invalid credentials", async () => {
    vi.spyOn(api, "post").mockImplementation(async (url) => {
      if (url === "/auth/refresh") throw new Error("No cookie");
      if (url === "/auth/login") {
        throw { response: { status: 401, data: { detail: "Invalid email or password." } } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByPlaceholderText("you@company.com")).toBeInTheDocument());
    fireEvent.change(screen.getByPlaceholderText("you@company.com"), {
      target: { value: "bad@example.com" },
    });
    fireEvent.change(screen.getByPlaceholderText("Enter your password"), {
      target: { value: "wrong" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() =>
      expect(screen.getByText("Invalid email or password.")).toBeInTheDocument()
    );
  });

  it("2. RegisterPage validates short password and handles registration", async () => {
    const postSpy = vi.spyOn(api, "post").mockImplementation(async (url) => {
      if (url === "/auth/refresh") throw new Error("No cookie");
      if (url === "/auth/register") return { data: mockUserA };
      throw new Error(`Unexpected POST ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <AuthProvider>
          <Routes>
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/login" element={<div>Login Screen</div>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByPlaceholderText("Jane Doe")).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText("Jane Doe"), {
      target: { value: "Jane Doe" },
    });
    fireEvent.change(screen.getByPlaceholderText("you@company.com"), {
      target: { value: "jane@example.com" },
    });
    fireEvent.change(screen.getByPlaceholderText("Minimum 8 characters"), {
      target: { value: "short" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() =>
      expect(screen.getByText("Password must be at least 8 characters.")).toBeInTheDocument()
    );
    expect(postSpy).not.toHaveBeenCalledWith("/auth/register", expect.anything());

    fireEvent.change(screen.getByPlaceholderText("Minimum 8 characters"), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => expect(screen.getByText("Login Screen")).toBeInTheDocument());
  });

  it("3 & 4. Restores session from refresh cookie and redirects unauthenticated users", async () => {
    vi.spyOn(api, "post").mockResolvedValueOnce({
      data: {
        access_token: "restored-jwt",
        token_type: "bearer",
        expires_in: 900,
        user: mockUserA,
      },
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<div>Login Redirect</div>} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AuthProbe />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByTestId("user-email")).toHaveTextContent("usera@example.com"));
    expect(getAccessToken()).toBe("restored-jwt");
  });

  it("4b. ProtectedRoute redirects to /login when refresh restoration fails", async () => {
    vi.spyOn(api, "post").mockRejectedValueOnce(new Error("No refresh cookie"));

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<div>Login Redirect</div>} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AuthProbe />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Login Redirect")).toBeInTheDocument());
  });

  it("5, 6, 7 & 8. Concurrent 401s share one refresh call, and failed refresh clears session without looping", async () => {
    const refreshSpy = vi
      .spyOn(api, "post")
      .mockResolvedValue({ data: { access_token: "new-jwt" } });

    const adapter = vi.fn().mockImplementation(async (config) => {
      if (config.headers?.Authorization === "Bearer new-jwt") {
        return { status: 200, data: { ok: true }, headers: {}, config };
      }
      throw { response: { status: 401, data: { detail: "Expired" } }, config };
    });
    api.defaults.adapter = adapter;

    setAccessToken("expired-jwt");
    const [r1, r2] = await Promise.all([api.get("/customers"), api.get("/policies")]);
    expect(r1.status).toBe(200);
    expect(r2.status).toBe(200);
    expect(refreshSpy).toHaveBeenCalledTimes(1);
    expect(getAccessToken()).toBe("new-jwt");

    // Failed refresh clears token and does not loop
    setAccessToken("expired-jwt");
    refreshSpy.mockRejectedValueOnce(new Error("Reuse detected"));
    await expect(api.get("/claims")).rejects.toBeDefined();
    expect(getAccessToken()).toBeNull();
  });

  it("9, 10 & 11. Logout clears state even on backend failure, and account switching replaces user state including unverified user", async () => {
    vi.spyOn(api, "post").mockImplementation(async (url) => {
      if (url === "/auth/refresh") {
        return {
          data: {
            access_token: "jwt-a",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserA,
          },
        };
      }
      if (url === "/auth/login") {
        return {
          data: {
            access_token: "jwt-b",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserB,
          },
        };
      }
      if (url === "/auth/logout") {
        throw new Error("Network error");
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <AuthProbe />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByTestId("user-email")).toHaveTextContent("usera@example.com"));

    // Switch to User B (unverified)
    fireEvent.click(screen.getByText("SwitchToB"));
    await waitFor(() => expect(screen.getByTestId("user-email")).toHaveTextContent("userb@example.com"));
    expect(screen.getByTestId("user-verified")).toHaveTextContent("false");
    expect(getAccessToken()).toBe("jwt-b");

    // Logout even when backend fails
    fireEvent.click(screen.getByText("Logout"));
    await waitFor(() => expect(screen.getByTestId("user-email")).toHaveTextContent("none"));
    expect(getAccessToken()).toBeNull();
  });
});
