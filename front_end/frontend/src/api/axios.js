import axios from "axios";

const api = axios.create({
  baseURL: "http://localhost:8001",
  timeout: 120000,
  headers: {
    "Content-Type": "application/json",
  },
});

export default api;