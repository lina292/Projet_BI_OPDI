import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  Database,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";
import { api, formatNumber } from "../api/client";

function formatAssistantText(text) {
  if (!text) return null;
  const lines = text.split("\n");
  return lines.map((line, i) => {
    const trimmed = line.trim();
    if (trimmed.startsWith("### ")) {
      return (
        <h4 key={i} style={{ margin: "10px 0 6px", fontSize: 14.5, color: "var(--color-burgundy)" }}>
          {trimmed.replace("### ", "")}
        </h4>
      );
    }
    // Render **bold** inline segments safely
    const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    const rendered = parts.map((p, idx) => {
      if (p.startsWith("**") && p.endsWith("**")) {
        return <strong key={idx}>{p.slice(2, -2)}</strong>;
      }
      if (p.startsWith("`") && p.endsWith("`")) {
        return (
          <code
            key={idx}
            style={{
              background: "var(--color-bg)",
              padding: "1px 5px",
              borderRadius: 4,
              fontSize: 12,
            }}
          >
            {p.slice(1, -1)}
          </code>
        );
      }
      return p;
    });
    if (!trimmed) return <div key={i} style={{ height: 6 }} />;
    return (
      <div key={i} style={{ marginBottom: 3 }}>
        {rendered}
      </div>
    );
  });
}

export default function AssistantPage() {
  const [status, setStatus] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);

  const loadConversations = async () => {
    const list = await api.assistantConversations();
    setConversations(list);
    return list;
  };

  useEffect(() => {
    Promise.all([api.assistantStatus(), api.assistantConversations()])
      .then(([st, convs]) => {
        setStatus(st);
        setConversations(convs);
        if (convs.length > 0) {
          setActiveConvId(convs[0].id);
          api.assistantConversation(convs[0].id).then((c) => setMessages(c.messages || []));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const selectConversation = async (id) => {
    setError("");
    setActiveConvId(id);
    try {
      const conv = await api.assistantConversation(id);
      setMessages(conv.messages || []);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleNewConversation = async () => {
    setError("");
    try {
      const created = await api.assistantCreateConversation();
      setActiveConvId(created.id);
      setMessages([]);
      await loadConversations();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteConversation = async (e, id) => {
    e.stopPropagation();
    try {
      await api.assistantDeleteConversation(id);
      const next = await loadConversations();
      if (activeConvId === id) {
        if (next.length > 0) {
          selectConversation(next[0].id);
        } else {
          setActiveConvId(null);
          setMessages([]);
        }
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const sendQuestion = async (textToAsk) => {
    const clean = (textToAsk ?? question).trim();
    if (!clean || sending) return;

    setError("");
    setQuestion("");
    const optimisticUser = { role: "user", content: clean, timestamp: new Date().toISOString() };
    setMessages((prev) => [...prev, optimisticUser]);
    setSending(true);

    try {
      const res = await api.assistantChat(clean, activeConvId);
      setActiveConvId(res.conversation_id);
      setMessages((prev) => [...prev.slice(0, -1), res.user_message, res.assistant_message]);
      await loadConversations();
    } catch (err) {
      setError(err.message);
      setMessages((prev) => prev.slice(0, -1));
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="chat-shell">
      {/* Left conversation history panel */}
      <aside className="chat-history-panel">
        <div style={{ padding: 14, borderBottom: "1px solid var(--color-gray-light)" }}>
          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "100%" }}
            onClick={handleNewConversation}
          >
            <MessageSquarePlus size={16} />
            <span>Nouvelle conversation</span>
          </button>
        </div>

        <div style={{ padding: "10px 14px", fontSize: 11.5, fontWeight: 700, color: "var(--color-text-muted)" }}>
          HISTORIQUE ({conversations.length})
        </div>

        <div style={{ flex: 1, overflowY: "auto", padding: "0 10px 12px", display: "flex", flexDirection: "column", gap: 6 }}>
          {conversations.length === 0 ? (
            <div style={{ padding: 12, fontSize: 12.5, color: "var(--color-text-muted)" }}>
              Aucune conversation enregistrée. Posez votre première question !
            </div>
          ) : (
            conversations.map((c) => {
              const isSelected = c.id === activeConvId;
              return (
                <div
                  key={c.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => selectConversation(c.id)}
                  onKeyDown={(e) => e.key === "Enter" && selectConversation(c.id)}
                  style={{
                    padding: "10px 12px",
                    borderRadius: 8,
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 8,
                    background: isSelected ? "var(--color-accent-soft)" : "transparent",
                    border: isSelected ? "1px solid var(--color-accent-border)" : "1px solid transparent",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 13,
                        fontWeight: 600,
                        color: isSelected ? "var(--color-burgundy)" : "var(--color-text)",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {c.title}
                    </div>
                    <div style={{ fontSize: 11, color: "var(--color-text-muted)" }}>
                      {c.message_count} messages
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label="Supprimer"
                    onClick={(e) => handleDeleteConversation(e, c.id)}
                    style={{
                      background: "transparent",
                      border: "none",
                      color: "var(--color-text-muted)",
                      cursor: "pointer",
                      padding: 4,
                    }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div style={{ padding: 12, borderTop: "1px solid var(--color-gray-light)", fontSize: 11.5, color: "var(--color-text-muted)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 600, color: "var(--color-text)" }}>
            <Database size={13} color="#7B1E2B" />
            <span>Accès lecture seule</span>
          </div>
          <div style={{ marginTop: 4 }}>{status?.llm?.provider_label}</div>
        </div>
      </aside>

      {/* Main chat area */}
      <section className="chat-main-panel">
        <div
          style={{
            padding: "14px 20px",
            borderBottom: "1px solid var(--color-gray-light)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="kpi-icon-box" style={{ width: 34, height: 34 }}>
              <Bot size={18} />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: 14.5 }}>Assistant IA – OPDI</div>
              <div style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
                Réponses vérifiées sur DuckDB & Machine Learning (requêtes contrôlées)
              </div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span className={`badge ${status?.llm?.external_llm_configured ? "badge-success" : "badge-accent"}`}>
              <Sparkles size={12} />
              <span>
                {status?.llm?.external_llm_configured
                  ? `LLM externe : ${status.llm.provider_label}`
                  : "Mode local : DuckDB & ML"}
              </span>
            </span>
          </div>
        </div>

        <div className="chat-messages">
          {messages.length === 0 && (
            <div className="card" style={{ margin: "auto 0" }}>
              <h3 className="card-title" style={{ marginBottom: 6 }}>
                Interrogez vos données aéronautiques en français
              </h3>
              <p className="card-subtitle" style={{ marginBottom: 16 }}>
                Toutes les réponses s'appuient sur le Data Warehouse DuckDB et les résultats du
                Machine Learning. Cliquez sur une suggestion ci-dessous pour démarrer :
              </p>

              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {(status?.suggestions || []).map((s) => (
                  <button
                    key={s}
                    type="button"
                    className="btn btn-outline"
                    style={{ fontSize: 12.5, padding: "7px 12px" }}
                    onClick={() => sendQuestion(s)}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, idx) => {
            const isUser = m.role === "user";
            return (
              <div key={idx} className={`msg-bubble ${isUser ? "msg-user" : "msg-assistant"}`}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    marginBottom: 6,
                    fontSize: 11.5,
                    fontWeight: 700,
                    opacity: isUser ? 0.9 : 0.75,
                  }}
                >
                  {isUser ? <User size={13} /> : <Bot size={13} color="#7B1E2B" />}
                  <span>{isUser ? "Vous" : "Assistant OPDI"}</span>
                </div>

                {isUser ? (
                  <div>{m.content}</div>
                ) : (
                  <div>
                    <div>{formatAssistantText(m.content)}</div>

                    {m.table && m.table.rows?.length > 0 && (
                      <div style={{ marginTop: 14 }}>
                        <div style={{ fontSize: 12.5, fontWeight: 700, marginBottom: 6, color: "var(--color-burgundy)" }}>
                          {m.table.title}
                        </div>
                        <div className="table-wrap" style={{ border: "1px solid var(--color-gray-light)", borderRadius: 8 }}>
                          <table className="data-table">
                            <thead>
                              <tr>
                                {m.table.columns.map((col) => (
                                  <th key={col}>{col}</th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {m.table.rows.map((row, rIdx) => (
                                <tr key={rIdx}>
                                  {row.map((cell, cIdx) => (
                                    <td key={cIdx}>
                                      {typeof cell === "number" && Math.abs(cell) >= 100
                                        ? formatNumber(cell)
                                        : cell ?? "—"}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {(m.sources?.length > 0 || m.engine) && (
                      <div style={{ marginTop: 10, display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {m.engine && (
                          <span className={`badge ${m.mode === "external_llm" ? "badge-success" : "badge-accent"}`}>
                            {m.mode === "external_llm"
                              ? `LLM externe (${m.engine})`
                              : m.mode === "local_fallback"
                              ? "Mode local (secours)"
                              : "Mode local (DuckDB & ML)"}
                          </span>
                        )}
                        {m.fallback_reason && (
                          <span className="badge badge-warn">{m.fallback_reason}</span>
                        )}
                        {(m.sources || []).map((src) => (
                          <span key={src} className="badge badge-neutral">
                            Source : {src}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {sending && (
            <div className="msg-bubble msg-assistant">
              <span style={{ color: "var(--color-text-muted)" }}>
                Analyse des données DuckDB et préparation de la réponse...
              </span>
            </div>
          )}

          {error && (
            <div className="notice-banner">
              <span>{error}</span>
            </div>
          )}

          <div ref={endRef} />
        </div>

        {/* Suggestions strip when chat has messages */}
        {messages.length > 0 && (
          <div
            style={{
              padding: "8px 16px",
              borderTop: "1px solid var(--color-gray-light)",
              display: "flex",
              gap: 8,
              overflowX: "auto",
              background: "var(--color-bg)",
            }}
          >
            {(status?.suggestions || []).slice(0, 4).map((s) => (
              <button
                key={s}
                type="button"
                className="btn btn-outline"
                style={{ fontSize: 11.5, padding: "4px 10px", whiteSpace: "nowrap" }}
                onClick={() => sendQuestion(s)}
              >
                {s}
              </button>
            ))}
          </div>
        )}

        <form
          className="chat-composer"
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion();
          }}
        >
          <input
            type="text"
            className="input"
            style={{ flex: 1 }}
            placeholder="Posez une question sur les vols, aéroports, opérateurs ou anomalies..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={sending}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !question.trim()}>
            <Send size={15} />
            <span>Envoyer</span>
          </button>
        </form>
      </section>
    </div>
  );
}
