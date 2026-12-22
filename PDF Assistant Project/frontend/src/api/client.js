const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function parseErrorDetail(response) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail.map((item) => item.msg).join("; ");
    }
  } catch {
    // Fall through to status text when the body is not JSON.
  }
  return `Request failed (${response.status} ${response.statusText})`;
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  if (!response.ok) {
    const message = await parseErrorDetail(response);
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export async function listDocuments() {
  const data = await request("/documents");
  return data.documents;
}

export function getDocument(documentId) {
  return request(`/documents/${encodeURIComponent(documentId)}`);
}

export function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  return request("/documents", {
    method: "POST",
    body: formData,
  });
}

export function deleteDocument(documentId) {
  return request(`/documents/${encodeURIComponent(documentId)}`, {
    method: "DELETE",
  });
}

export function askQuestion({ documentId, question, conversationId = null }) {
  return request("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      document_id: documentId,
      question,
      conversation_id: conversationId,
    }),
  });
}

export function getConversation(conversationId) {
  return request(`/conversations/${encodeURIComponent(conversationId)}`);
}
