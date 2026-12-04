import axios from "axios";

// Set VITE_API_URL to point the UI at a proxy somewhere other than localhost:8001.
export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8001";

const api = axios.create({
  baseURL: API_URL,
  timeout: 120000,
  headers: {
    "Content-Type": "application/json",
  },
});

export default api;
