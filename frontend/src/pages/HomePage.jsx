import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  BotMessageSquare,
  Building2,
  Cpu,
  LogIn,
  Plane,
  PlaneTakeoff,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, formatNumber } from "../api/client";
import OpdiLogo from "../components/OpdiLogo";

export default function HomePage({ onNavigate, currentUser }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    api
      .overview()
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
          Chargement des indicateurs depuis DuckDB...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="notice-banner">
        <AlertTriangle size={20} color="#7B1E2B" />
        <div>
          <strong>Impossible de charger les indicateurs</strong>
          <div style={{ color: "var(--color-text-muted)", marginTop: 4 }}>{error}</div>
        </div>
      </div>
    );
  }

  return (
    <div className="stack-20">
      {/* Hero section */}
      <section className="hero-card">
        <div>
          <div className="hero-eyebrow">
            <Plane size={14} />
            <span>OPDI – Aviation Intelligence</span>
          </div>
          <h2 className="hero-title">
            Analyse du trafic et des performances aéronautiques
          </h2>
          <p className="hero-desc">
            Bienvenue sur la plateforme décisionnelle OPDI. Explorez les performances des vols et
            des aéroports issues du Data Warehouse DuckDB, examinez les résultats du Machine
            Learning (détection d'anomalies et prévision du trafic) et interrogez vos données en
            langage naturel grâce à l'assistant IA.
          </p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 18 }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onNavigate("analyse-bi")}
            >
              <BarChart3 size={16} />
              <span>Analyse BI</span>
            </button>
            <button
              type="button"
              className="btn btn-outline"
              onClick={() => onNavigate("anticipation-perturbations")}
            >
              <Cpu size={16} />
              <span>Anticipation des perturbations</span>
            </button>
            <button
              type="button"
              className="btn btn-outline"
              onClick={() => onNavigate("assistant-ia")}
            >
              <BotMessageSquare size={16} />
              <span>Assistant IA</span>
            </button>
            {currentUser?.role === "responsable_aeroport" && (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => onNavigate("espace-aeroport")}
              >
                <Building2 size={16} />
                <span>Mon espace ({currentUser.airport_code})</span>
              </button>
            )}
            {currentUser?.role === "responsable_compagnie" && (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => onNavigate("espace-compagnie")}
              >
                <Plane size={16} />
                <span>Mon espace ({currentUser.operator_code})</span>
              </button>
            )}
          </div>
        </div>

        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
            padding: "18px 22px",
            background: "var(--color-bg)",
            border: "1px solid var(--color-gray-light)",
            borderRadius: "12px",
            minWidth: 210,
          }}
        >
          <OpdiLogo size={56} />
          <div style={{ textAlign: "center" }}>
            <div style={{ fontWeight: 700, fontSize: 14 }}>OPDI v0.0.2</div>
            <div style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
              Période : {data?.date_range?.start} → {data?.date_range?.end}
            </div>
          </div>
        </div>
      </section>

      {/* Main KPI Cards */}
      <section className="grid-4">
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Nombre total de vols</span>
            <div className="kpi-icon-box">
              <PlaneTakeoff size={18} />
            </div>
          </div>
          <div className="kpi-value">{formatNumber(data?.total_flights)}</div>
          <div className="kpi-meta">
            Dont {formatNumber(data?.valid_flights)} vols valides (hors fragments/outliers)
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Nombre d'aéroports</span>
            <div className="kpi-icon-box">
              <Building2 size={18} />
            </div>
          </div>
          <div className="kpi-value">{formatNumber(data?.total_airports)}</div>
          <div className="kpi-meta">
            {formatNumber(data?.departure_airports_active)} aéroports actifs au départ
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Nombre d'opérateurs</span>
            <div className="kpi-icon-box">
              <Activity size={18} />
            </div>
          </div>
          <div className="kpi-value">{formatNumber(data?.total_operators)}</div>
          <div className="kpi-meta">
            {formatNumber(data?.total_aircraft)} aéronefs référencés dans dim_aircraft
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Anomalies détectées</span>
            <div className="kpi-icon-box">
              <AlertTriangle size={18} />
            </div>
          </div>
          <div className="kpi-value">
            {data?.anomalies_detected !== null && data?.anomalies_detected !== undefined
              ? formatNumber(data.anomalies_detected)
              : "Non généré"}
          </div>
          <div className="kpi-meta">
            Modèle Isolation Forest (5,0 % sur 76 918 vols analysés)
          </div>
        </div>
      </section>

      {/* Daily Traffic Chart + Quick Access */}
      <section className="grid-asym">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Évolution quotidienne du trafic observé</h3>
              <p className="card-subtitle">
                Source : fact_flights & dim_date (septembre 2026) — {formatNumber(data?.total_events)}{" "}
                événements de trajectoire associés
              </p>
            </div>
            <span className="badge badge-accent">Durée moy. : {data?.avg_duration_min} min</span>
          </div>
          <div style={{ width: "100%", height: 280 }}>
            <ResponsiveContainer>
              <AreaChart data={data?.daily_traffic || []} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="opdiArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#7B1E2B" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#7B1E2B" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                <XAxis
                  dataKey="date"
                  tickFormatter={(v) => v?.slice(5)}
                  tick={{ fontSize: 11, fill: "#747B87" }}
                />
                <YAxis tick={{ fontSize: 11, fill: "#747B87" }} />
                <Tooltip
                  formatter={(val) => [formatNumber(val), "Vols"]}
                  labelFormatter={(lbl) => `Date : ${lbl}`}
                />
                <Area
                  type="monotone"
                  dataKey="total_flights"
                  name="Vols totaux"
                  stroke="#7B1E2B"
                  strokeWidth={2.2}
                  fill="url(#opdiArea)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 14 }}>
          <div>
            <h3 className="card-title">Accès rapide aux modules</h3>
            <p className="card-subtitle" style={{ marginBottom: 16 }}>
              Navigation directe vers les analyses BI, les modèles ML et l'assistant IA.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <button
                type="button"
                className="btn btn-outline"
                style={{ justifyContent: "space-between", padding: "14px 16px" }}
                onClick={() => onNavigate("analyse-bi")}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <BarChart3 size={18} color="#7B1E2B" />
                  <span>Analyse BI (5 pages Power BI / DuckDB)</span>
                </span>
                <ArrowRight size={16} />
              </button>

              <button
                type="button"
                className="btn btn-outline"
                style={{ justifyContent: "space-between", padding: "14px 16px" }}
                onClick={() => onNavigate("anticipation-perturbations")}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <Cpu size={18} color="#7B1E2B" />
                  <span>Anticipation des perturbations (ML)</span>
                </span>
                <ArrowRight size={16} />
              </button>

              <button
                type="button"
                className="btn btn-primary"
                style={{ justifyContent: "space-between", padding: "14px 16px" }}
                onClick={() => onNavigate("assistant-ia")}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <BotMessageSquare size={18} />
                  <span>Assistant IA conversationnel</span>
                </span>
                <ArrowRight size={16} />
              </button>

              {!currentUser && (
                <button
                  type="button"
                  className="btn btn-outline"
                  style={{ justifyContent: "space-between", padding: "12px 16px" }}
                  onClick={() => onNavigate("connexion")}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <LogIn size={17} color="#7B1E2B" />
                    <span>Espaces protégés (Connexion)</span>
                  </span>
                  <ArrowRight size={16} />
                </button>
              )}
            </div>
          </div>

          <div
            style={{
              padding: "12px 14px",
              background: "var(--color-bg)",
              borderRadius: 8,
              fontSize: 12.5,
              color: "var(--color-text-muted)",
            }}
          >
            Taxi-out médian observé : <strong style={{ color: "var(--color-text)" }}>{data?.median_taxi_out_min} min</strong>
          </div>
        </div>
      </section>
    </div>
  );
}
