import { useCallback, useEffect, useState } from "react";
import {
  askQuestion,
  deleteDocument,
  getConversation,
  listDocuments,
  uploadDocument,
} from "./api/client.js";
import ChatPanel from "./components/ChatPanel.jsx";
import DocumentSidebar from "./components/DocumentSidebar.jsx";

const CONVERSATION_STORAGE_KEY = "doc_intel_conversations_v1";

function loadSavedConversations() {
  try {
    return JSON.parse(localStorage.getItem(CONVERSATION_STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function persistSavedConversations(map) {
  try {
    localStorage.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // Ignore storage quota errors in local browsers.
  }
}

export default function App() {
  const [documents, setDocuments] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState(null);
  const [conversationsByDoc, setConversationsByDoc] = useState(loadSavedConversations);
  const [messages, setMessages] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState("");
  const [initialError, setInitialError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const refreshDocuments = useCallback(async () => {
    try {
      const docs = await listDocuments();
      setDocuments(docs);
      setInitialError("");
      setSelectedDocId((prev) => {
        if (prev && docs.some((d) => d.id === prev)) {
          return prev;
        }
        return docs.length > 0 ? docs[0].id : null;
      });
    } catch (error) {
      setInitialError(`Unable to reach backend API: ${error.message}`);
    }
  }, []);

  useEffect(() => {
    refreshDocuments();
  }, [refreshDocuments]);

  // Close mobile drawer when pressing Escape.
  useEffect(() => {
    if (!sidebarOpen) return undefined;
    function onKeyDown(event) {
      if (event.key === "Escape") {
        setSidebarOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [sidebarOpen]);

  // Poll backend only while at least one document is still processing.
  useEffect(() => {
    const hasProcessing = documents.some((doc) => doc.status === "processing");
    if (!hasProcessing) return undefined;

    const timer = setInterval(() => {
      refreshDocuments();
    }, 2000);
    return () => clearInterval(timer);
  }, [documents, refreshDocuments]);

  // Load saved conversation history whenever the selected document changes.
  useEffect(() => {
    let cancelled = false;
    setChatError("");

    async function loadHistory() {
      if (!selectedDocId) {
        setMessages([]);
        return;
      }
      const savedConversationId = conversationsByDoc[selectedDocId];
      if (!savedConversationId) {
        setMessages([]);
        return;
      }

      setLoadingHistory(true);
      try {
        const convo = await getConversation(savedConversationId);
        if (!cancelled) {
          setMessages(convo.messages || []);
        }
      } catch (error) {
        if (!cancelled) {
          if (error.status === 404) {
            setConversationsByDoc((prev) => {
              const updated = { ...prev };
              delete updated[selectedDocId];
              persistSavedConversations(updated);
              return updated;
            });
            setMessages([]);
          } else {
            setChatError(error.message);
          }
        }
      } finally {
        if (!cancelled) {
          setLoadingHistory(false);
        }
      }
    }

    loadHistory();
    return () => {
      cancelled = true;
    };
  }, [selectedDocId]); // eslint-disable-line react-hooks/exhaustive-deps

  function handleSelectDocument(docId) {
    setSelectedDocId(docId);
    setSidebarOpen(false);
  }

  async function handleUpload(file) {
    setUploading(true);
    setUploadError("");
    try {
      const created = await uploadDocument(file);
      setDocuments((prev) => [created, ...prev]);
      setSelectedDocId(created.id);
      setMessages([]);
      setSidebarOpen(false);
    } catch (error) {
      setUploadError(error.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(doc) {
    const confirmed = window.confirm(
      `Delete "${doc.original_filename}" and all associated vectors and chat history?`
    );
    if (!confirmed) return;

    setUploadError("");
    try {
      await deleteDocument(doc.id);
      setDocuments((prev) => {
        const remaining = prev.filter((item) => item.id !== doc.id);
        if (selectedDocId === doc.id) {
          setSelectedDocId(remaining.length > 0 ? remaining[0].id : null);
        }
        return remaining;
      });
      setConversationsByDoc((prev) => {
        const updated = { ...prev };
        delete updated[doc.id];
        persistSavedConversations(updated);
        return updated;
      });
    } catch (error) {
      setUploadError(`Delete failed: ${error.message}`);
    }
  }

  async function handleSendQuestion(question) {
    if (!selectedDocId) return;
    setChatError("");
    setSending(true);

    const tempUserMsg = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: question,
      created_at: new Date().toISOString(),
      sources: [],
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    try {
      const currentConversationId = conversationsByDoc[selectedDocId] || null;
      const response = await askQuestion({
        documentId: selectedDocId,
        question,
        conversationId: currentConversationId,
      });

      if (response.conversation_id !== currentConversationId) {
        setConversationsByDoc((prev) => {
          const updated = { ...prev, [selectedDocId]: response.conversation_id };
          persistSavedConversations(updated);
          return updated;
        });
      }

      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUserMsg.id),
        {
          id: response.user_message_id,
          role: "user",
          content: question,
          created_at: tempUserMsg.created_at,
          sources: [],
        },
        {
          id: response.assistant_message_id,
          role: "assistant",
          content: response.answer,
          created_at: new Date().toISOString(),
          sources: response.sources || [],
        },
      ]);
    } catch (error) {
      setMessages((prev) => prev.filter((m) => m.id !== tempUserMsg.id));
      setChatError(error.message);
    } finally {
      setSending(false);
    }
  }

  function handleNewChat() {
    if (!selectedDocId) return;
    setConversationsByDoc((prev) => {
      const updated = { ...prev };
      delete updated[selectedDocId];
      persistSavedConversations(updated);
      return updated;
    });
    setMessages([]);
    setChatError("");
  }

  const selectedDocument = documents.find((d) => d.id === selectedDocId) || null;

  return (
    <div className="app-shell">
      <DocumentSidebar
        documents={documents}
        selectedDocumentId={selectedDocId}
        uploading={uploading}
        uploadError={uploadError || initialError}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onSelect={handleSelectDocument}
        onUpload={handleUpload}
        onDelete={handleDelete}
      />

      <ChatPanel
        document={selectedDocument}
        messages={messages}
        sending={sending}
        loadingHistory={loadingHistory}
        chatError={chatError}
        uploading={uploading}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
        onUpload={handleUpload}
        onSendQuestion={handleSendQuestion}
        onNewChat={handleNewChat}
      />
    </div>
  );
}
