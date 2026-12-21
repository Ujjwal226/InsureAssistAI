import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, setAccessToken, setOnAuthFailure } from "../api/client";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

interface AuthContextValue {
  user: AuthUser | null;
  accessToken: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

let restorePromise: Promise<TokenResponse> | null = null;

function getOrCreateRestorePromise(): Promise<TokenResponse> {
  if (!restorePromise) {
    restorePromise = api
      .post<TokenResponse>(
        "/auth/refresh",
        {},
        { headers: { "X-Requested-With": "XMLHttpRequest" } }
      )
      .then((res) => res.data)
      .finally(() => {
        restorePromise = null;
      });
  }
  return restorePromise;
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setOnAuthFailure(clearSession);
    return () => setOnAuthFailure(null);
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      try {
        const data = await getOrCreateRestorePromise();
        if (!active) return;
        setAccessToken(data.access_token);
        setToken(data.access_token);
        setUser(data.user);
      } catch {
        if (!active) return;
        clearSession();
      } finally {
        if (active) setIsLoading(false);
      }
    }
    void restoreSession();
    return () => {
      active = false;
    };
  }, [clearSession]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<TokenResponse>("/auth/login", { email, password });
    setAccessToken(res.data.access_token);
    setToken(res.data.access_token);
    setUser(res.data.user);
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      await api.post<AuthUser>("/auth/register", {
        email,
        password,
        full_name: fullName,
      });
    },
    []
  );

  const logout = useCallback(async () => {
    try {
      await api.post(
        "/auth/logout",
        {},
        { headers: { "X-Requested-With": "XMLHttpRequest" } }
      );
    } catch {
      // Clear local session even if backend logout fails
    } finally {
      clearSession();
    }
  }, [clearSession]);

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken: token,
        isLoading,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
