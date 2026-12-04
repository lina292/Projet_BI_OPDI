import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Database,
  Shield,
  UserCheck,
  UserPlus,
  Users,
  UserX,
} from "lucide-react";
import { api } from "../api/client";

const ROLE_LABELS = {
  admin: "Administrateur",
  responsable_aeroport: "Responsable d'aéroport",
  responsable_compagnie: "Responsable de compagnie",
  visiteur: "Visiteur",
};

export default function AdminPage({ currentUser }) {
  const [users, setUsers] = useState([]);
  const [scopes, setScopes] = useState({ airports: [], operators: [], roles: [] });
  const [sysStatus, setSysStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const [form, setForm] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    role: "responsable_aeroport",
    airport_code: "",
    operator_code: "",
  });

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [uList, sc, st] = await Promise.all([
        api.adminUsers(),
        api.adminScopes(),
        api.adminSystemStatus(),
      ]);
      setUsers(uList);
      setScopes(sc);
      setSysStatus(st);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setError("");
    setSuccessMsg("");
    try {
      const created = await api.adminCreateUser({
        username: form.username,
        email: form.email,
        full_name: form.full_name,
        password: form.password,
        role: form.role,
        airport_code: form.role === "responsable_aeroport" ? form.airport_code : null,
        operator_code: form.role === "responsable_compagnie" ? form.operator_code : null,
      });
      setSuccessMsg(`Compte '${created.username}' créé (${ROLE_LABELS[created.role] || created.role}).`);
      setForm({
        username: "",
        email: "",
        full_name: "",
        password: "",
        role: "responsable_aeroport",
        airport_code: "",
        operator_code: "",
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleToggleActive = async (user) => {
    setError("");
    setSuccessMsg("");
    try {
      await api.adminUpdateUser(user.id, { is_active: !user.is_active });
      setSuccessMsg(
        `Compte '${user.username}' ${!user.is_active ? "activé" : "désactivé"}.`
      );
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRoleChange = async (user, nextRole) => {
    setError("");
    setSuccessMsg("");
    try {
      let ap = user.airport_code;
      let op = user.operator_code;
      if (nextRole === "responsable_aeroport" && !ap) {
        ap = scopes.airports?.[0]?.code || "EGLL";
      }
      if (nextRole === "responsable_compagnie" && !op) {
        op = scopes.operators?.[0]?.code || "RYR";
      }
      await api.adminUpdateUser(user.id, {
        role: nextRole,
        airport_code: nextRole === "responsable_aeroport" ? ap : null,
        operator_code: nextRole === "responsable_compagnie" ? op : null,
      });
      setSuccessMsg(`Rôle de '${user.username}' mis à jour.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading && !sysStatus) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
          Chargement du panneau d'administration...
        </p>
      </div>
    );
  }

  return (
    <div className="stack-20">
      {error && (
        <div className="notice-banner">
          <AlertCircle size={18} color="#7B1E2B" />
          <span>{error}</span>
        </div>
      )}
      {successMsg && (
        <div className="notice-banner" style={{ borderLeftColor: "var(--color-success)" }}>
          <CheckCircle2 size={18} color="#1F7A4D" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Supervision Plateforme */}
      {sysStatus && (
        <div className="grid-4">
          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Data Warehouse DuckDB</span>
              <div className="kpi-icon-box"><Database size={18} /></div>
            </div>
            <div className="kpi-value" style={{ fontSize: 19 }}>
              {sysStatus.health?.duckdb_exists ? "En ligne" : "Indisponible"}
            </div>
            <div className="kpi-meta">
              PBIX : {sysStatus.health?.pbix_exists ? "Détecté" : "Absent"}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Artefacts ML</span>
              <div className="kpi-icon-box"><Activity size={18} /></div>
            </div>
            <div className="kpi-value" style={{ fontSize: 19 }}>
              {sysStatus.health?.ml_anomalies_exists && sysStatus.health?.ml_forecast_exists
                ? "Prêts"
                : "Incomplets"}
            </div>
            <div className="kpi-meta">Isolation Forest + Ridge</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Intégrations</span>
              <div className="kpi-icon-box"><Shield size={18} /></div>
            </div>
            <div className="kpi-value" style={{ fontSize: 17 }}>
              {sysStatus.powerbi?.embed_configured ? "Power BI Actif" : "Miroir DuckDB"}
            </div>
            <div className="kpi-meta">
              IA : {sysStatus.llm?.external_llm_configured ? sysStatus.llm.provider_label : "Mode local"}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Utilisateurs enregistrés</span>
              <div className="kpi-icon-box"><Users size={18} /></div>
            </div>
            <div className="kpi-value">{sysStatus.users_summary?.total_users ?? users.length}</div>
            <div className="kpi-meta">
              {sysStatus.users_summary?.active_admins ?? 0} administrateur(s) actif(s)
            </div>
          </div>
        </div>
      )}

      {/* Create User Form */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Créer un nouveau compte utilisateur</h3>
            <p className="card-subtitle">
              Attribuez un rôle et, si nécessaire, l'aéroport ou la compagnie autorisée.
            </p>
          </div>
          <UserPlus size={18} color="#7B1E2B" />
        </div>

        <form onSubmit={handleCreateUser} className="filter-bar" style={{ marginBottom: 0 }}>
          <div className="field-group">
            <label className="field-label">Identifiant</label>
            <input
              type="text"
              className="input"
              required
              minLength={2}
              value={form.username}
              onChange={(e) => setForm((f) => ({ ...f, username: e.target.value }))}
            />
          </div>

          <div className="field-group">
            <label className="field-label">Email</label>
            <input
              type="email"
              className="input"
              required
              value={form.email}
              onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
            />
          </div>

          <div className="field-group">
            <label className="field-label">Nom complet</label>
            <input
              type="text"
              className="input"
              required
              value={form.full_name}
              onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
            />
          </div>

          <div className="field-group">
            <label className="field-label">Mot de passe (≥ 8 car.)</label>
            <input
              type="password"
              className="input"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
            />
          </div>

          <div className="field-group">
            <label className="field-label">Rôle</label>
            <select
              className="select"
              value={form.role}
              onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}
            >
              {(scopes.roles || []).map((r) => (
                <option key={r.code} value={r.code}>{r.label}</option>
              ))}
            </select>
          </div>

          {form.role === "responsable_aeroport" && (
            <div className="field-group" style={{ minWidth: 230 }}>
              <label className="field-label">Aéroport assigné (code OACI)</label>
              <select
                className="select"
                required
                value={form.airport_code}
                onChange={(e) => setForm((f) => ({ ...f, airport_code: e.target.value }))}
              >
                <option value="">Sélectionner un aéroport...</option>
                {(scopes.airports || []).map((a) => (
                  <option key={a.code} value={a.code}>{a.label}</option>
                ))}
              </select>
            </div>
          )}

          {form.role === "responsable_compagnie" && (
            <div className="field-group" style={{ minWidth: 220 }}>
              <label className="field-label">Compagnie assignée (code OACI)</label>
              <select
                className="select"
                required
                value={form.operator_code}
                onChange={(e) => setForm((f) => ({ ...f, operator_code: e.target.value }))}
              >
                <option value="">Sélectionner une compagnie...</option>
                {(scopes.operators || []).map((o) => (
                  <option key={o.code} value={o.code}>{o.label}</option>
                ))}
              </select>
            </div>
          )}

          <button type="submit" className="btn btn-primary">
            <UserPlus size={15} />
            <span>Créer</span>
          </button>
        </form>
      </div>

      {/* Users table */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Comptes utilisateurs ({users.length})</h3>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Identifiant</th>
                <th>Nom complet</th>
                <th>Email</th>
                <th>Rôle</th>
                <th>Périmètre</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const isSelf = currentUser?.id === u.id;
                return (
                  <tr key={u.id}>
                    <td>{u.id}</td>
                    <td><strong>{u.username}</strong></td>
                    <td>{u.full_name}</td>
                    <td>{u.email}</td>
                    <td>
                      <select
                        className="select"
                        style={{ padding: "5px 8px", fontSize: 12.5 }}
                        disabled={isSelf}
                        value={u.role}
                        onChange={(e) => handleRoleChange(u, e.target.value)}
                      >
                        <option value="admin">Administrateur</option>
                        <option value="responsable_aeroport">Responsable d'aéroport</option>
                        <option value="responsable_compagnie">Responsable de compagnie</option>
                        <option value="visiteur">Visiteur</option>
                      </select>
                    </td>
                    <td>
                      {u.airport_code ? (
                        <span className="badge badge-accent">Aéroport : {u.airport_code}</span>
                      ) : u.operator_code ? (
                        <span className="badge badge-accent">Compagnie : {u.operator_code}</span>
                      ) : (
                        <span className="badge badge-neutral">Global</span>
                      )}
                    </td>
                    <td>
                      <span className={`badge ${u.is_active ? "badge-success" : "badge-warn"}`}>
                        {u.is_active ? "Actif" : "Désactivé"}
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-outline"
                        style={{ padding: "5px 10px", fontSize: 12 }}
                        disabled={isSelf}
                        onClick={() => handleToggleActive(u)}
                      >
                        {u.is_active ? <UserX size={13} /> : <UserCheck size={13} />}
                        <span>{u.is_active ? "Désactiver" : "Activer"}</span>
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
