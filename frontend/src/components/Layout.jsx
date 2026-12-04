import React, { useState } from "react";
import {
  Activity,
  BarChart3,
  BotMessageSquare,
  Building2,
  Home,
  Info,
  LogIn,
  LogOut,
  Menu,
  Plane,
  Shield,
  X,
} from "lucide-react";
import OpdiLogo from "./OpdiLogo";

const ALL_NAV_ITEMS = [
  {
    id: "accueil",
    label: "Accueil",
    icon: Home,
    subtitle: "Vue d'ensemble & indicateurs clés",
    roles: ["public", "visiteur", "admin", "responsable_aeroport", "responsable_compagnie"],
  },
  {
    id: "analyse-bi",
    label: "Analyse BI",
    icon: BarChart3,
    subtitle: "Rapport Power BI & analyses DuckDB (5 pages)",
    roles: ["public", "visiteur", "admin", "responsable_aeroport", "responsable_compagnie"],
  },
  {
    id: "assistant-ia",
    label: "Assistant IA",
    icon: BotMessageSquare,
    subtitle: "Analyse conversationnelle fondée sur vos données",
    roles: ["public", "visiteur", "admin", "responsable_aeroport", "responsable_compagnie"],
  },
  {
    id: "anticipation-perturbations",
    label: "Anticipation des perturbations",
    icon: Activity,
    subtitle: "Indicateurs de perturbation, Isolation Forest & Ridge",
    roles: ["public", "visiteur", "admin", "responsable_aeroport", "responsable_compagnie"],
  },
  {
    id: "espace-aeroport",
    label: "Espace Aéroport",
    icon: Building2,
    subtitle: "Indicateurs, événements & anomalies isolés par aéroport",
    roles: ["admin", "responsable_aeroport"],
  },
  {
    id: "espace-compagnie",
    label: "Espace Compagnie",
    icon: Plane,
    subtitle: "Indicateurs, flotte & anomalies isolés par opérateur",
    roles: ["admin", "responsable_compagnie"],
  },
  {
    id: "admin",
    label: "Administration",
    icon: Shield,
    subtitle: "Gestion des utilisateurs, rôles & supervision",
    roles: ["admin"],
  },
  {
    id: "a-propos",
    label: "À propos",
    icon: Info,
    subtitle: "Architecture, sources OPDI & technologies",
    roles: ["public", "visiteur", "admin", "responsable_aeroport", "responsable_compagnie"],
  },
  {
    id: "connexion",
    label: "Connexion",
    icon: LogIn,
    subtitle: "Espaces protégés par rôle (JWT)",
    roles: ["public"],
  },
];

const ROLE_DISPLAY = {
  admin: "Administrateur",
  responsable_aeroport: "Responsable aéroport",
  responsable_compagnie: "Responsable compagnie",
  visiteur: "Visiteur",
};

export function getAllowedPageIds(user) {
  const roleKey = user ? user.role : "public";
  return ALL_NAV_ITEMS.filter((item) => item.roles.includes(roleKey)).map((item) => item.id);
}

export default function Layout({
  activePage,
  onNavigate,
  health,
  currentUser,
  onLogout,
  children,
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const roleKey = currentUser ? currentUser.role : "public";
  const visibleItems = ALL_NAV_ITEMS.filter((item) => item.roles.includes(roleKey));
  const current =
    ALL_NAV_ITEMS.find((n) => n.id === activePage) || visibleItems[0] || ALL_NAV_ITEMS[0];

  const handleSelect = (id) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  return (
    <div className="app-shell">
      <div
        className={`sidebar-backdrop ${mobileOpen ? "open" : ""}`}
        onClick={() => setMobileOpen(false)}
      />

      <aside className={`sidebar ${mobileOpen ? "open" : ""}`}>
        <div className="sidebar-brand">
          <OpdiLogo size={38} />
          <div>
            <div className="brand-title">OPDI</div>
            <div className="brand-subtitle">Aviation Intelligence</div>
          </div>
          {mobileOpen && (
            <button
              type="button"
              className="mobile-menu-btn"
              style={{ marginLeft: "auto" }}
              onClick={() => setMobileOpen(false)}
              aria-label="Fermer le menu"
            >
              <X size={18} />
            </button>
          )}
        </div>

        <nav className="sidebar-nav" aria-label="Navigation principale">
          <div className="nav-section-label">Plateforme BI & IA</div>
          {visibleItems.map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleSelect(item.id)}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="status-pill" style={{ marginBottom: 8 }}>
            <span className={`status-dot ${health?.duckdb_exists ? "" : "warn"}`} />
            <span>{health?.duckdb_exists ? "DuckDB connecté" : "DuckDB hors ligne"}</span>
          </div>
          {currentUser ? (
            <div style={{ fontSize: 12, marginTop: 4 }}>
              <strong style={{ color: "var(--color-text)" }}>{currentUser.full_name}</strong>
              <div>
                {ROLE_DISPLAY[currentUser.role] || currentUser.role}
                {currentUser.airport_code ? ` (${currentUser.airport_code})` : ""}
                {currentUser.operator_code ? ` (${currentUser.operator_code})` : ""}
              </div>
            </div>
          ) : (
            <div>OPDI v0.0.2 • Sept. 2026</div>
          )}
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Ouvrir le menu"
            >
              <Menu size={18} />
            </button>
            <div>
              <h1 className="topbar-title">{current.label}</h1>
              <div className="topbar-subtitle">{current.subtitle}</div>
            </div>
          </div>

          <div className="topbar-right">
            {activePage !== "assistant-ia" && (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => handleSelect("assistant-ia")}
              >
                <BotMessageSquare size={16} />
                <span>Assistant IA</span>
              </button>
            )}
            {currentUser ? (
              <>
                <span className="badge badge-accent">
                  {ROLE_DISPLAY[currentUser.role] || currentUser.role}
                </span>
                <button type="button" className="btn btn-primary" onClick={onLogout}>
                  <LogOut size={15} />
                  <span>Déconnexion</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => handleSelect("connexion")}
              >
                <LogIn size={15} />
                <span>Connexion</span>
              </button>
            )}
          </div>
        </header>

        <main className="page-content">{children}</main>
      </div>
    </div>
  );
}
