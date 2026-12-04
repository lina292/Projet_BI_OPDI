import React, { useEffect, useState } from "react";
import { AlertCircle, KeyRound, Lock, ShieldCheck, UserPlus } from "lucide-react";
import { api } from "../api/client";
import OpdiLogo from "../components/OpdiLogo";

export default function LoginPage({ onAuthenticated }) {
  const [bootstrapInfo, setBootstrapInfo] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(true);

  // Login form state
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");

  // Bootstrap admin form state
  const [adminForm, setAdminForm] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    confirmPassword: "",
  });

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .bootstrapStatus()
      .then(setBootstrapInfo)
      .catch(() => setBootstrapInfo({ needs_bootstrap: false }))
      .finally(() => setLoadingStatus(false));
  }, []);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.login(identifier, password);
      onAuthenticated(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleBootstrap = async (e) => {
    e.preventDefault();
    setError("");
    if (adminForm.password !== adminForm.confirmPassword) {
      setError("Les mots de passe ne correspondent pas.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.bootstrapAdmin({
        username: adminForm.username,
        email: adminForm.email,
        full_name: adminForm.full_name,
        password: adminForm.password,
      });
      onAuthenticated(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (loadingStatus) {
    return (
      <div className="card" style={{ maxWidth: 520, margin: "24px auto" }}>
        <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
          Vérification de l'état d'initialisation sécurisée...
        </p>
      </div>
    );
  }

  const needsBootstrap = bootstrapInfo?.needs_bootstrap;

  return (
    <div style={{ maxWidth: 920, margin: "12px auto" }} className="grid-2">
      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
          <OpdiLogo size={44} />
          <div>
            <h2 className="card-title" style={{ fontSize: 18 }}>
              {needsBootstrap ? "Initialisation du premier administrateur" : "Connexion à la plateforme"}
            </h2>
            <p className="card-subtitle">
              AirAnalytics / OPDI – Aviation Intelligence
            </p>
          </div>
        </div>

        {error && (
          <div className="notice-banner" style={{ marginBottom: 16 }}>
            <AlertCircle size={18} color="#7B1E2B" />
            <span>{error}</span>
          </div>
        )}

        {needsBootstrap ? (
          <form onSubmit={handleBootstrap} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="notice-banner">
              <ShieldCheck size={18} color="#7B1E2B" />
              <div style={{ fontSize: 12.5 }}>
                Aucun compte n'existe encore dans la base d'authentification. Créez le premier compte{" "}
                <strong>Administrateur</strong> (ce formulaire sera verrouillé automatiquement ensuite).
              </div>
            </div>

            <div className="field-group">
              <label className="field-label">Nom d'utilisateur</label>
              <input
                type="text"
                className="input"
                required
                minLength={2}
                placeholder="ex: admin.opdi"
                value={adminForm.username}
                onChange={(e) => setAdminForm((f) => ({ ...f, username: e.target.value }))}
              />
            </div>

            <div className="field-group">
              <label className="field-label">Email</label>
              <input
                type="email"
                className="input"
                required
                placeholder="admin@exemple.com"
                value={adminForm.email}
                onChange={(e) => setAdminForm((f) => ({ ...f, email: e.target.value }))}
              />
            </div>

            <div className="field-group">
              <label className="field-label">Nom complet</label>
              <input
                type="text"
                className="input"
                required
                placeholder="Prénom Nom"
                value={adminForm.full_name}
                onChange={(e) => setAdminForm((f) => ({ ...f, full_name: e.target.value }))}
              />
            </div>

            <div className="field-group">
              <label className="field-label">Mot de passe (minimum 8 caractères)</label>
              <input
                type="password"
                className="input"
                required
                minLength={8}
                value={adminForm.password}
                onChange={(e) => setAdminForm((f) => ({ ...f, password: e.target.value }))}
              />
            </div>

            <div className="field-group">
              <label className="field-label">Confirmer le mot de passe</label>
              <input
                type="password"
                className="input"
                required
                minLength={8}
                value={adminForm.confirmPassword}
                onChange={(e) => setAdminForm((f) => ({ ...f, confirmPassword: e.target.value }))}
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <UserPlus size={16} />
              <span>{submitting ? "Création..." : "Créer l'administrateur et se connecter"}</span>
            </button>
          </form>
        ) : (
          <form onSubmit={handleLogin} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="field-group">
              <label className="field-label">Identifiant ou email</label>
              <input
                type="text"
                className="input"
                required
                placeholder="Nom d'utilisateur ou adresse email"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
            </div>

            <div className="field-group">
              <label className="field-label">Mot de passe</label>
              <input
                type="password"
                className="input"
                required
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting} style={{ marginTop: 4 }}>
              <KeyRound size={16} />
              <span>{submitting ? "Connexion..." : "Se connecter"}</span>
            </button>
          </form>
        )}
      </div>

      {/* Role documentation card */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Lock size={18} color="#7B1E2B" />
          <h3 className="card-title">Gestion sécurisée des rôles</h3>
        </div>
        <p style={{ margin: 0, fontSize: 13.5, color: "var(--color-text-muted)" }}>
          L'accès aux tableaux analytiques, espaces métier et à l'assistant IA est contrôlé par
          jeton JWT signé et vérifié côté serveur FastAPI.
        </p>

        <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: 13 }}>
          <div style={{ padding: 10, background: "var(--color-bg)", borderRadius: 8, border: "1px solid var(--color-gray-light)" }}>
            <strong>1. Visiteur :</strong> statistiques publiques générales (Accueil, À propos).
          </div>
          <div style={{ padding: 10, background: "var(--color-bg)", borderRadius: 8, border: "1px solid var(--color-gray-light)" }}>
            <strong>2. Administrateur :</strong> gestion des comptes/rôles, supervision, BI globale, Power BI, ML et Assistant IA.
          </div>
          <div style={{ padding: 10, background: "var(--color-bg)", borderRadius: 8, border: "1px solid var(--color-gray-light)" }}>
            <strong>3. Responsable d'aéroport :</strong> espace isolé sur son aéroport (KPI, mouvements, événements, anomalies).
          </div>
          <div style={{ padding: 10, background: "var(--color-bg)", borderRadius: 8, border: "1px solid var(--color-gray-light)" }}>
            <strong>4. Responsable de compagnie aérienne :</strong> espace isolé sur son opérateur (flotte, routes, KPI, anomalies).
          </div>
        </div>
      </div>
    </div>
  );
}
