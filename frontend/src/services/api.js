import axios from "axios";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000",
  timeout: 300000,
});

export const api = {
  get(path) {
    return apiClient.get(path);
  },

  uploadDocuments(files) {
    const formData = new FormData();
    files.forEach((file) => formData.append("files", file));
    return apiClient.post("/documents/upload", formData);
  },

  listDocuments() {
    return apiClient.get("/documents");
  },

  deleteDocument(documentId) {
    return apiClient.delete(`/documents/${encodeURIComponent(documentId)}`);
  },

  askQuestion(query, documentIds) {
    const params = new URLSearchParams({ query });
    documentIds.forEach((documentId) => params.append("document_ids", documentId));
    return apiClient.get(`/llm?${params.toString()}`);
  },

  getErrorMessage(error, fallback) {
    return error.response?.data?.detail || fallback;
  },
};
