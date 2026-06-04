// Axios instance with credentials + token fallback + auto-refresh on 401.
import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
  withCredentials: true,
});

// Attach Bearer token from localStorage (cookie auth is also used as fallback).
api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    cfg.headers = cfg.headers || {};
    cfg.headers.Authorization = `Bearer ${token}`;
  }
  return cfg;
});

// Auto-refresh on 401. Exactly one in-flight refresh; subsequent 401s queue up.
let refreshPromise = null;

api.interceptors.response.use(
  (r) => r,
  async (err) => {
    const original = err.config || {};
    const status = err.response?.status;
    const url = original.url || "";

    // Skip refresh-loop protection and auth endpoints themselves
    const isAuthCall = url.includes("/auth/login") || url.includes("/auth/refresh") || url.includes("/auth/me");
    if (status !== 401 || original._retry || isAuthCall) {
      return Promise.reject(err);
    }
    original._retry = true;
    try {
      if (!refreshPromise) {
        refreshPromise = axios
          .post(`${API}/auth/refresh`, {}, { withCredentials: true })
          .finally(() => { refreshPromise = null; });
      }
      const { data } = await refreshPromise;
      if (data?.access_token) localStorage.setItem("access_token", data.access_token);
      // Retry the original request
      original.headers = original.headers || {};
      if (data?.access_token) original.headers.Authorization = `Bearer ${data.access_token}`;
      return api(original);
    } catch {
      localStorage.removeItem("access_token");
      return Promise.reject(err);
    }
  }
);

// Normalize FastAPI 422 errors into a user-friendly string.
export function formatApiError(err) {
  const detail = err?.response?.data?.detail;
  if (detail == null) return err?.message || "Something went wrong";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))
    return detail.map((e) => (e && typeof e.msg === "string" ? e.msg : JSON.stringify(e))).join(" ");
  return String(detail);
}
