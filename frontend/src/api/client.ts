import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

export const API_KEY_STORAGE_KEY = "insureassist_api_key";

export function getStoredApiKey(): string {
  return sessionStorage.getItem(API_KEY_STORAGE_KEY) || "";
}

export function setStoredApiKey(key: string): void {
  if (key.trim()) {
    sessionStorage.setItem(API_KEY_STORAGE_KEY, key.trim());
  } else {
    sessionStorage.removeItem(API_KEY_STORAGE_KEY);
  }
}

export const api = axios.create({
  baseURL: API_BASE_URL,
});

api.interceptors.request.use((config) => {
  const key = getStoredApiKey();
  if (key) {
    config.headers.Authorization = `Bearer ${key}`;
  }
  return config;
});
