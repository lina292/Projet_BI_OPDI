import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  Building2,
  Cpu,
  ExternalLink,
  FileBarChart2,
  Globe,
  Info,
  Layers,
  Plane,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import * as pbi from "powerbi-client";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { api, formatNumber } from "../api/client";

const BI_TABS = [
  { id: "vue-generale", label: "Vue Générale", icon: Layers },
  { id: "aeroports", label: "Aéroports", icon: Building2 },
  { id: "operateurs-avions", label: "Opérateurs & Avions", icon: Plane },
  { id: "evenements", label: "Événements", icon: Activity },
  { id: "machine-learning", label: "Machine Learning", icon: Cpu },
];

// Harmonized palette matching .pbix custom rose/crimson accents + Fluent neutrals
const PBIX_DONUT_PALETTE = [
  "#F29299",
  "#7B1E2B",
  "#922B3E",
  "#C05766",
  "#495057",
  "#868E96",
  "#ADB5BD",
  "#D67B85",
];

export default function BiAnalysisPage({ onNavigate, currentUser }) {
  const [activeTab, setActiveTab] = useState("vue-generale");
  const [pbiStatus, setPbiStatus] = useState(null);
  const [showPbiGuide, setShowPbiGuide] = useState(false);
  const [viewMode, setViewMode] = useState("local"); // "local" | "powerbi"
  const [embedState, setEmbedState] = useState({
    loading: false,
    error: "",
    tokenData: null,
  });
  const embedContainerRef = useRef(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Page 1 filters
  const [vueGen, setVueGen] = useState(null);
  const [dateRange, setDateRange] = useState({ start: "", end: "" });

  // Page 2 filters
  const [aeroports, setAeroports] = useState(null);
  const [countryFilter, setCountryFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");

  // Page 3 filters (Pays + Code opérateur + Type d'avion matching PBIX)
  const [opsData, setOpsData] = useState(null);
  const [opsCountryFilter, setOpsCountryFilter] = useState("");
  const [opFilter, setOpFilter] = useState("");
  const [typecodeFilter, setTypecodeFilter] = useState("");

  // Page 4 filters (Pays + Type d'événement)
  const [eventsData, setEventsData] = useState(null);
  const [evCountryFilter, setEvCountryFilter] = useState("");
  const [eventTypeFilter, setEventTypeFilter] = useState("");
  const [mlForecastData, setMlForecastData] = useState(null);
  const [mlAnomaliesData, setMlAnomaliesData] = useState(null);

  const loadPowerBiEmbed = async (statusObj) => {
    if (!statusObj?.embed_configured) return;
    if (statusObj.mode === "powerbi_embedded_api") {
      if (currentUser?.role !== "admin") {
        setEmbedState({
          loading: false,
          error: "La génération de jeton Power BI Embedded nécessite une session Administrateur.",
          tokenData: null,
        });
        return;
      }
      setEmbedState({ loading: true, error: "", tokenData: null });
      try {
        const tokenRes = await api.powerbiEmbedToken();
        if (!tokenRes.configured || tokenRes.success === false) {
          setEmbedState({
            loading: false,
            error: tokenRes.detail || "Échec de génération du jeton Power BI Embedded.",
            tokenData: null,
          });
          return;
        }
        setEmbedState({ loading: false, error: "", tokenData: tokenRes });
      } catch (err) {
        setEmbedState({
          loading: false,
          error: err.message || "Impossible de joindre l'API Power BI Embedded.",
          tokenData: null,
        });
      }
    }
  };

  useEffect(() => {
    api
      .powerbiStatus()
      .then((res) => {
        setPbiStatus(res);
        if (res?.embed_configured) {
          setViewMode("powerbi");
          if (res.mode === "powerbi_embedded_api") {
            loadPowerBiEmbed(res);
          }
        }
      })
      .catch(() => {});
  }, [currentUser?.role]);

  useEffect(() => {
    if (
      viewMode !== "powerbi" ||
      pbiStatus?.mode !== "powerbi_embedded_api" ||
      !embedState.tokenData?.embed_token ||
      !embedContainerRef.current
    ) {
      return;
    }

    const service = new pbi.service.Service(
      pbi.factories.hpmFactory,
      pbi.factories.wpmpFactory,
      pbi.factories.routerFactory
    );

    const config = {
      type: "report",
      id: embedState.tokenData.report_id,
      embedUrl: embedState.tokenData.embed_url,
      accessToken: embedState.tokenData.embed_token,
      tokenType: pbi.models.TokenType.Embed,
      settings: {
        panes: {
          filters: { expanded: false, visible: true },
          pageNavigation: { visible: true },
        },
        background: pbi.models.BackgroundType.Transparent,
      },
    };

    service.reset(embedContainerRef.current);
    const report = service.embed(embedContainerRef.current, config);
    report.on("error", (event) => {
      const msg = event?.detail?.message || "Erreur d'affichage du rapport Power BI Embedded.";
      setEmbedState((prev) => ({ ...prev, error: msg }));
    });

    return () => {
      if (embedContainerRef.current) {
        service.reset(embedContainerRef.current);
      }
    };
  }, [viewMode, pbiStatus?.mode, embedState.tokenData]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");

    const loadTab = async () => {
      try {
        if (activeTab === "vue-generale") {
          const res = await api.biVueGenerale(dateRange.start, dateRange.end);
          if (!cancelled) setVueGen(res);
        } else if (activeTab === "aeroports") {
          const res = await api.biAeroports(countryFilter, typeFilter);
          if (!cancelled) setAeroports(res);
        } else if (activeTab === "operateurs-avions") {
          const res = await api.biOperateursAvions(opFilter, typecodeFilter, opsCountryFilter);
          if (!cancelled) setOpsData(res);
        } else if (activeTab === "evenements") {
          const res = await api.biEvenements(eventTypeFilter, evCountryFilter);
          if (!cancelled) setEventsData(res);
        } else if (activeTab === "machine-learning") {
          const [forecastRes, anomaliesRes] = await Promise.all([
            api.mlForecast(),
            api.mlAnomalies({ limit: 50, offset: 0 }),
          ]);
          if (!cancelled) {
            setMlForecastData(forecastRes);
            setMlAnomaliesData(anomaliesRes);
          }
        }
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    loadTab();

    return () => {
      cancelled = true;
    };
  }, [
    activeTab,
    dateRange,
    countryFilter,
    typeFilter,
    opsCountryFilter,
    opFilter,
    typecodeFilter,
    evCountryFilter,
    eventTypeFilter,
  ]);

  return (
    <div className="stack-20">
      {/* Power BI Integration Header Card */}
      <div className="card">
        <div className="card-header" style={{ marginBottom: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div className="kpi-icon-box">
              <FileBarChart2 size={20} />
            </div>
            <div>
              <h2 className="card-title">OPDI – Plateforme BI aéronautique (5 pages Power BI)</h2>
              <p className="card-subtitle">
                Source inspectée :{" "}
                <code>{pbiStatus?.pbix?.pbix_path_relative || "power_bi/projet_powerbi (1) (1).pbix"}</code>{" "}
                {pbiStatus?.pbix?.pbix_found
                  ? `(${pbiStatus.pbix.pbix_size_mb} Mo • ${pbiStatus.pbix.pages.length} pages conservées sans modification)`
                  : ""}
              </p>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <span className={`badge ${pbiStatus?.embed_configured ? "badge-success" : "badge-accent"}`}>
              <ShieldCheck size={13} />
              {pbiStatus?.mode === "powerbi_embedded_api"
                ? "Power BI Embedded API configuré"
                : pbiStatus?.mode === "powerbi_secure_embed_url"
                ? "Power BI Service URL configurée"
                : "Restitution DuckDB fidèle au .pbix (Power BI Embedded prêt)"}
            </span>

            {pbiStatus?.embed_configured && (
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className={`btn ${viewMode === "powerbi" ? "btn-primary" : "btn-outline"}`}
                  onClick={() => setViewMode("powerbi")}
                >
                  Rapport Power BI intégré
                </button>
                <button
                  type="button"
                  className={`btn ${viewMode === "local" ? "btn-primary" : "btn-outline"}`}
                  onClick={() => setViewMode("local")}
                >
                  Vue analytique DuckDB
                </button>
              </div>
            )}

            <button
              type="button"
              className="btn btn-outline"
              onClick={() => setShowPbiGuide((prev) => !prev)}
            >
              <Info size={15} />
              <span>{showPbiGuide ? "Masquer les détails Power BI" : "Détails Power BI Embedded"}</span>
            </button>
          </div>
        </div>

        {showPbiGuide && (
          <div
            style={{
              marginTop: 14,
              padding: 16,
              borderRadius: 10,
              background: "var(--color-bg)",
              border: "1px solid var(--color-gray-light)",
              fontSize: 13,
            }}
          >
            <div style={{ fontWeight: 700, marginBottom: 8 }}>
              Pages inspectées dans{" "}
              <code>{pbiStatus?.pbix?.pbix_filename || "projet_powerbi (1) (1).pbix"}</code> :
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
              {(pbiStatus?.pbix?.pages || []).map((p) => (
                <span
                  key={p.page_id}
                  className={`badge ${p.status === "incomplete" ? "badge-warn" : "badge-neutral"}`}
                >
                  {p.order}. {p.pbix_display_name || p.label} — {p.data_visuals.length} visuels{" "}
                  {p.status === "incomplete" ? "(incomplète dans le .pbix)" : "(complète)"}
                </span>
              ))}
            </div>

            <div style={{ fontWeight: 700, marginBottom: 6 }}>
              Activation future de Power BI Embedded :
            </div>
            <ul style={{ margin: "0 0 10px 18px", padding: 0, color: "var(--color-text-muted)" }}>
              {(pbiStatus?.setup_steps || []).map((step, i) => (
                <li key={i} style={{ marginBottom: 4 }}>
                  {step}
                </li>
              ))}
            </ul>
            <div style={{ color: "var(--color-burgundy)", fontWeight: 600 }}>
              Sécurité : {pbiStatus?.security_note}
            </div>
          </div>
        )}
      </div>

      {/* Live Power BI Embedded View if configured */}
      {viewMode === "powerbi" && pbiStatus?.embed_configured ? (
        <div className="card" style={{ padding: 14 }}>
          <div className="card-header" style={{ marginBottom: 10 }}>
            <div>
              <h3 className="card-title">Rapport interactif Power BI Service</h3>
              <p className="card-subtitle">
                Navigation entre les 5 pages et segments Power BI natifs actifs ci-dessous.
              </p>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {pbiStatus.mode === "powerbi_embedded_api" && (
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={() => loadPowerBiEmbed(pbiStatus)}
                >
                  <RefreshCw size={15} />
                  <span>Actualiser le jeton</span>
                </button>
              )}
              {(embedState.tokenData?.embed_url || pbiStatus?.embed_url) && (
                <a
                  href={embedState.tokenData?.embed_url || pbiStatus.embed_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-outline"
                >
                  <ExternalLink size={15} />
                  <span>Ouvrir dans Power BI</span>
                </a>
              )}
            </div>
          </div>

          {pbiStatus.mode === "powerbi_embedded_api" ? (
            embedState.loading ? (
              <div style={{ padding: 28, textAlign: "center", color: "var(--color-text-muted)" }}>
                Génération du jeton d'incorporation Power BI Embedded en cours...
              </div>
            ) : embedState.error ? (
              <div className="notice-banner" style={{ marginTop: 8 }}>
                <AlertCircle size={18} color="#7B1E2B" />
                <div>
                  <strong>Connexion à Power BI Service impossible :</strong> {embedState.error}
                  <div style={{ marginTop: 10 }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => setViewMode("local")}
                    >
                      Basculer vers la vue analytique DuckDB
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div
                ref={embedContainerRef}
                style={{
                  width: "100%",
                  height: "74vh",
                  minHeight: 580,
                  border: "1px solid var(--color-gray-light)",
                  borderRadius: 8,
                  overflow: "hidden",
                }}
              />
            )
          ) : (
            <iframe
              title="OPDI Power BI Report"
              src={pbiStatus.embed_url}
              style={{
                width: "100%",
                height: "74vh",
                minHeight: 580,
                border: "1px solid var(--color-gray-light)",
                borderRadius: 8,
              }}
              allowFullScreen
            />
          )}
        </div>
      ) : (
        <>
          {/* 5 Sub-navigation Tabs matching exact 5 PBIX pages */}
          <div className="tabs-bar" role="tablist">
            {BI_TABS.map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === t.id}
                  className={`tab-btn ${activeTab === t.id ? "active" : ""}`}
                  onClick={() => setActiveTab(t.id)}
                >
                  <Icon size={16} />
                  <span>{t.label}</span>
                </button>
              );
            })}
          </div>

          {error && (
            <div className="notice-banner">
              <AlertCircle size={18} color="#7B1E2B" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="card">
              <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
                Exécution des requêtes analytiques DuckDB...
              </p>
            </div>
          ) : (
            <>
              {/* PAGE 1 PBIX : VUE GENERALE */}
              {activeTab === "vue-generale" && vueGen && (
                <div className="stack-20">
                  <div className="card" style={{ padding: "14px 20px" }}>
                    <div className="filter-bar" style={{ marginBottom: 0 }}>
                      <div className="field-group">
                        <label className="field-label">Date début</label>
                        <input
                          type="date"
                          className="input"
                          value={dateRange.start}
                          min="2026-09-01"
                          max="2026-09-30"
                          onChange={(e) => setDateRange((d) => ({ ...d, start: e.target.value }))}
                        />
                      </div>
                      <div className="field-group">
                        <label className="field-label">Date fin</label>
                        <input
                          type="date"
                          className="input"
                          value={dateRange.end}
                          min="2026-09-01"
                          max="2026-09-30"
                          onChange={(e) => setDateRange((d) => ({ ...d, end: e.target.value }))}
                        />
                      </div>
                      {(dateRange.start || dateRange.end) && (
                        <button
                          type="button"
                          className="btn btn-outline"
                          onClick={() => setDateRange({ start: "", end: "" })}
                        >
                          Réinitialiser
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="grid-4">
                    <div className="kpi-card">
                      <span className="kpi-label">Total des vols</span>
                      <div className="kpi-value">{formatNumber(vueGen.cards?.total_flights)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Aéroports (départ)</span>
                      <div className="kpi-value">{formatNumber(vueGen.cards?.airports_dep)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Opérateurs</span>
                      <div className="kpi-value">{formatNumber(vueGen.cards?.operators_count)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Avions</span>
                      <div className="kpi-value">{formatNumber(vueGen.cards?.aircraft_count)}</div>
                    </div>
                  </div>

                  <div className="grid-2">
                    <div className="stack-20">
                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Évolution quotidienne du trafic (septembre 2026)</h3>
                        </div>
                        <div style={{ width: "100%", height: 270 }}>
                          <ResponsiveContainer>
                            <LineChart data={vueGen.daily_traffic}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                              <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                              <YAxis tick={{ fontSize: 11 }} />
                              <Tooltip formatter={(v) => formatNumber(v)} />
                              <Legend />
                              <Line type="monotone" dataKey="total_flights" name="Total Vols" stroke="#7B1E2B" strokeWidth={2.4} dot={false} />
                              <Line type="monotone" dataKey="valid_flights" name="Vols valides" stroke="#747B87" strokeWidth={1.8} dot={false} />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      </div>

                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Répartition par opérateur (Top 5)</h3>
                        </div>
                        <div style={{ width: "100%", height: 270 }}>
                          <ResponsiveContainer>
                            <PieChart>
                              <Pie
                                data={vueGen.top_operators}
                                dataKey="total_flights"
                                nameKey="operator_code"
                                innerRadius={58}
                                outerRadius={96}
                                paddingAngle={3}
                                label={({ operator_code }) => operator_code}
                              >
                                {vueGen.top_operators.map((_, idx) => (
                                  <Cell key={idx} fill={PBIX_DONUT_PALETTE[idx % PBIX_DONUT_PALETTE.length]} />
                                ))}
                              </Pie>
                              <Tooltip formatter={(v) => [formatNumber(v), "Vols"]} />
                              <Legend />
                            </PieChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    </div>

                    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
                      <div className="card-header">
                        <h3 className="card-title">Top 10 aéroports (départs)</h3>
                      </div>
                      <div style={{ width: "100%", flex: 1, minHeight: 560 }}>
                        <ResponsiveContainer>
                          <BarChart
                            data={vueGen.top_airports_departures}
                            layout="vertical"
                            margin={{ left: 20, right: 20 }}
                          >
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis type="number" tick={{ fontSize: 11 }} />
                            <YAxis
                              type="category"
                              dataKey="airport_name"
                              width={170}
                              tick={{ fontSize: 11, fill: "#252A34" }}
                            />
                            <Tooltip
                              formatter={(v) => [formatNumber(v), "Départs"]}
                              labelFormatter={(lbl, payload) =>
                                `${payload?.[0]?.payload?.airport_code || ""} — ${lbl}`
                              }
                            />
                            <Bar dataKey="departures" name="Total Vols" fill="#7B1E2B" radius={[0, 6, 6, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* PAGE 2 PBIX : AEROPORTS */}
              {activeTab === "aeroports" && aeroports && (
                <div className="stack-20">
                  <div className="card" style={{ padding: "14px 20px" }}>
                    <div className="filter-bar" style={{ marginBottom: 0 }}>
                      <div className="field-group">
                        <label className="field-label">Pays</label>
                        <select
                          className="select"
                          value={countryFilter}
                          onChange={(e) => setCountryFilter(e.target.value)}
                        >
                          <option value="">Tous les pays</option>
                          {aeroports.filters?.countries?.map((c) => (
                            <option key={c} value={c}>{c}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field-group">
                        <label className="field-label">Type d'aéroport</label>
                        <select
                          className="select"
                          value={typeFilter}
                          onChange={(e) => setTypeFilter(e.target.value)}
                        >
                          <option value="">Tous les types</option>
                          {aeroports.filters?.airport_types?.map((t) => (
                            <option key={t} value={t}>{t}</option>
                          ))}
                        </select>
                      </div>
                      {(countryFilter || typeFilter) && (
                        <button
                          type="button"
                          className="btn btn-outline"
                          onClick={() => {
                            setCountryFilter("");
                            setTypeFilter("");
                          }}
                        >
                          Réinitialiser
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="grid-3">
                    <div className="kpi-card">
                      <span className="kpi-label">Total des vols</span>
                      <div className="kpi-value">{formatNumber(aeroports.cards?.total_flights)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Total des aéroports</span>
                      <div className="kpi-value">{formatNumber(aeroports.cards?.total_airports)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Durée moyenne (min)</span>
                      <div className="kpi-value">{aeroports.cards?.avg_duration_min ?? "—"} min</div>
                    </div>
                  </div>

                  <div className="grid-2">
                    <div className="stack-20">
                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Top 10 des aéroports</h3>
                        </div>
                        <div style={{ width: "100%", height: 320 }}>
                          <ResponsiveContainer>
                            <BarChart data={aeroports.top_10_airports} layout="vertical" margin={{ left: 20 }}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                              <XAxis type="number" tick={{ fontSize: 11 }} />
                              <YAxis type="category" dataKey="airport_name" width={165} tick={{ fontSize: 11 }} />
                              <Tooltip
                                formatter={(v) => [formatNumber(v), "Total Vols"]}
                                labelFormatter={(lbl, payload) =>
                                  `${payload?.[0]?.payload?.airport_code || ""} — ${lbl}`
                                }
                              />
                              <Bar dataKey="total_vols" name="Total Vols" fill="#922B3E" radius={[0, 6, 6, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>

                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Tableau détaillé des aéroports</h3>
                          <span className="badge badge-neutral">Top {Math.min(25, aeroports.airports_table?.length || 0)}</span>
                        </div>
                        <div className="table-wrap">
                          <table className="data-table">
                            <thead>
                              <tr>
                                <th>Aéroport</th>
                                <th>Pays</th>
                                <th>Code OACI</th>
                                <th>Total Vols</th>
                                <th>Pct du Total</th>
                                <th>Durée Moyenne (min)</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(aeroports.airports_table || []).slice(0, 25).map((r) => (
                                <tr key={r.airport_code}>
                                  <td>{r.airport_name}</td>
                                  <td>{r.country}</td>
                                  <td><strong>{r.airport_code}</strong></td>
                                  <td><strong>{formatNumber(r.total_vols)}</strong></td>
                                  <td>{r.pct_total ?? 0} %</td>
                                  <td>{r.avg_duration_min ?? "—"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>

                    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
                      <div className="card-header">
                        <div>
                          <h3 className="card-title">Carte du trafic par aéroport</h3>
                          <p className="card-subtitle">Coordonnées OurAirports (longitude / latitude, taille = Total Vols)</p>
                        </div>
                        <Globe size={18} color="#7B1E2B" />
                      </div>
                      <div style={{ width: "100%", flex: 1, minHeight: 560 }}>
                        <ResponsiveContainer>
                          <ScatterChart margin={{ top: 10, right: 12, bottom: 10, left: 0 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis type="number" dataKey="longitude" name="Longitude" tick={{ fontSize: 11 }} />
                            <YAxis type="number" dataKey="latitude" name="Latitude" tick={{ fontSize: 11 }} />
                            <ZAxis type="number" dataKey="total_vols" range={[40, 460]} name="Total Vols" />
                            <Tooltip
                              cursor={{ strokeDasharray: "3 3" }}
                              formatter={(value, name) => [name === "Total Vols" ? formatNumber(value) : value, name]}
                              labelFormatter={(_, payload) => {
                                const p = payload?.[0]?.payload;
                                return p ? `${p.airport_code} — ${p.airport_name}` : "";
                              }}
                            />
                            <Scatter data={aeroports.map_points} fill="#7B1E2B" fillOpacity={0.72} />
                          </ScatterChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* PAGE 3 PBIX : OPERATEURS ET AVIONS */}
              {activeTab === "operateurs-avions" && opsData && (
                <div className="stack-20">
                  <div className="card" style={{ padding: "14px 20px" }}>
                    <div className="filter-bar" style={{ marginBottom: 0 }}>
                      <div className="field-group">
                        <label className="field-label">Pays</label>
                        <select
                          className="select"
                          value={opsCountryFilter}
                          onChange={(e) => setOpsCountryFilter(e.target.value)}
                        >
                          <option value="">Tous les pays</option>
                          {opsData.filters?.countries?.map((c) => (
                            <option key={c} value={c}>{c}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field-group">
                        <label className="field-label">Code opérateur</label>
                        <select
                          className="select"
                          value={opFilter}
                          onChange={(e) => setOpFilter(e.target.value)}
                        >
                          <option value="">Tous les opérateurs</option>
                          {opsData.filters?.operators?.map((o) => (
                            <option key={o} value={o}>{o}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field-group">
                        <label className="field-label">Type d'avion</label>
                        <select
                          className="select"
                          value={typecodeFilter}
                          onChange={(e) => setTypecodeFilter(e.target.value)}
                        >
                          <option value="">Tous les types</option>
                          {opsData.filters?.typecodes?.map((t) => (
                            <option key={t} value={t}>{t}</option>
                          ))}
                        </select>
                      </div>
                      {(opsCountryFilter || opFilter || typecodeFilter) && (
                        <button
                          type="button"
                          className="btn btn-outline"
                          onClick={() => {
                            setOpsCountryFilter("");
                            setOpFilter("");
                            setTypecodeFilter("");
                          }}
                        >
                          Réinitialiser
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="grid-3">
                    <div className="kpi-card">
                      <span className="kpi-label">Opérateurs identifiés</span>
                      <div className="kpi-value">{formatNumber(opsData.cards?.identified_operators)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Avions identifiés</span>
                      <div className="kpi-value">{formatNumber(opsData.cards?.identified_aircraft)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Vols valides analysés</span>
                      <div className="kpi-value">{formatNumber(opsData.cards?.valid_flights)}</div>
                    </div>
                  </div>

                  <div className="grid-2">
                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Top 10 des opérateurs</h3>
                      </div>
                      <div style={{ width: "100%", height: 360 }}>
                        <ResponsiveContainer>
                          <BarChart data={opsData.top_operators} layout="vertical" margin={{ left: 10 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis type="number" tick={{ fontSize: 11 }} />
                            <YAxis type="category" dataKey="operator_code" width={60} tick={{ fontSize: 12, fontWeight: 600 }} />
                            <Tooltip formatter={(v) => [formatNumber(v), "Total Vols"]} />
                            <Bar dataKey="flights" name="Total Vols" fill="#7B1E2B" radius={[0, 6, 6, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Répartition par type d'avion</h3>
                      </div>
                      <div style={{ width: "100%", height: 360 }}>
                        <ResponsiveContainer>
                          <PieChart>
                            <Pie
                              data={opsData.top_aircraft_types}
                              dataKey="flights"
                              nameKey="typecode"
                              innerRadius={70}
                              outerRadius={120}
                              paddingAngle={2}
                              label={({ typecode }) => typecode}
                            >
                              {opsData.top_aircraft_types.map((_, idx) => (
                                <Cell key={idx} fill={PBIX_DONUT_PALETTE[idx % PBIX_DONUT_PALETTE.length]} />
                              ))}
                            </Pie>
                            <Tooltip formatter={(v) => [formatNumber(v), "Vols"]} />
                            <Legend />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* PAGE 4 PBIX : EVENEMENTS AERONAUTIQUES */}
              {activeTab === "evenements" && eventsData && (
                <div className="stack-20">
                  <div className="card" style={{ padding: "14px 20px" }}>
                    <div className="filter-bar" style={{ marginBottom: 0 }}>
                      <div className="field-group">
                        <label className="field-label">Pays (départ)</label>
                        <select
                          className="select"
                          value={evCountryFilter}
                          onChange={(e) => setEvCountryFilter(e.target.value)}
                        >
                          <option value="">Tous les pays</option>
                          {eventsData.filters?.countries?.map((c) => (
                            <option key={c} value={c}>{c}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field-group" style={{ minWidth: 240 }}>
                        <label className="field-label">Type d'événement</label>
                        <select
                          className="select"
                          value={eventTypeFilter}
                          onChange={(e) => setEventTypeFilter(e.target.value)}
                        >
                          <option value="">Tous les types (30 types OPDI)</option>
                          {eventsData.filters?.event_types?.map((ev) => (
                            <option key={ev} value={ev}>{ev}</option>
                          ))}
                        </select>
                      </div>
                      {(evCountryFilter || eventTypeFilter) && (
                        <button
                          type="button"
                          className="btn btn-outline"
                          onClick={() => {
                            setEvCountryFilter("");
                            setEventTypeFilter("");
                          }}
                        >
                          Réinitialiser
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="grid-4">
                    <div className="kpi-card">
                      <span className="kpi-label">Total des événements</span>
                      <div className="kpi-value">{formatNumber(eventsData.cards?.total_events)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Décollages</span>
                      <div className="kpi-value">{formatNumber(eventsData.cards?.takeoffs)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Atterrissages</span>
                      <div className="kpi-value">{formatNumber(eventsData.cards?.landings)}</div>
                    </div>
                    <div className="kpi-card">
                      <span className="kpi-label">Vols distincts couverts</span>
                      <div className="kpi-value">{formatNumber(eventsData.cards?.flights_with_events)}</div>
                    </div>
                  </div>

                  <div className="grid-2">
                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Top 10 des aéroports (atterrissages)</h3>
                      </div>
                      <div style={{ width: "100%", height: 300 }}>
                        <ResponsiveContainer>
                          <BarChart data={eventsData.top_landing_airports} layout="vertical" margin={{ left: 20 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis type="number" tick={{ fontSize: 11 }} />
                            <YAxis type="category" dataKey="airport_name" width={165} tick={{ fontSize: 11 }} />
                            <Tooltip
                              formatter={(v) => [formatNumber(v), "Nb Atterrissages"]}
                              labelFormatter={(lbl, payload) =>
                                `${payload?.[0]?.payload?.airport_code || ""} — ${lbl}`
                              }
                            />
                            <Bar dataKey="landings" name="Atterrissages" fill="#922B3E" radius={[0, 6, 6, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Top 10 des aéroports (décollages)</h3>
                      </div>
                      <div style={{ width: "100%", height: 300 }}>
                        <ResponsiveContainer>
                          <BarChart data={eventsData.top_takeoff_airports} layout="vertical" margin={{ left: 20 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis type="number" tick={{ fontSize: 11 }} />
                            <YAxis type="category" dataKey="airport_name" width={165} tick={{ fontSize: 11 }} />
                            <Tooltip
                              formatter={(v) => [formatNumber(v), "Nb Décollages"]}
                              labelFormatter={(lbl, payload) =>
                                `${payload?.[0]?.payload?.airport_code || ""} — ${lbl}`
                              }
                            />
                            <Bar dataKey="takeoffs" name="Décollages" fill="#7B1E2B" radius={[0, 6, 6, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  <div className="grid-asym">
                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Détails des vols et événements</h3>
                        <span className="badge badge-neutral">Top 30 par volume d'événements</span>
                      </div>
                      <div className="table-wrap" style={{ maxHeight: 290, overflowY: "auto" }}>
                        <table className="data-table">
                          <thead>
                            <tr>
                              <th>Indicatif</th>
                              <th>Décollage</th>
                              <th>Atterrissage</th>
                              <th>Durée (min)</th>
                              <th>Événements</th>
                              <th>Départ</th>
                              <th>Arrivée</th>
                            </tr>
                          </thead>
                          <tbody>
                            {(eventsData.flights_events_table || []).map((row, idx) => (
                              <tr key={`${row.callsign}-${idx}`}>
                                <td><strong>{row.callsign}</strong></td>
                                <td>{row.takeoff_time || "—"}</td>
                                <td>{row.landing_time || "—"}</td>
                                <td>{row.observed_duration_min ?? "—"}</td>
                                <td><strong>{formatNumber(row.total_events)}</strong></td>
                                <td>{row.departure_airport_name || "—"}</td>
                                <td>{row.arrival_airport_name || "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    <div className="card">
                      <div className="card-header">
                        <h3 className="card-title">Évolution quotidienne des événements</h3>
                      </div>
                      <div style={{ width: "100%", height: 270 }}>
                        <ResponsiveContainer>
                          <LineChart data={eventsData.daily_events}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                            <YAxis tick={{ fontSize: 11 }} />
                            <Tooltip formatter={(v) => [formatNumber(v), "Événements"]} />
                            <Line type="monotone" dataKey="event_count" name="Nb Événements" stroke="#7B1E2B" strokeWidth={2.2} dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* PAGE 5 PBIX : PREVISIONS ET ANOMALIES */}
              {activeTab === "machine-learning" && (
                <div className="stack-20">
                  <div className="card" style={{ padding: "14px 20px" }}>
                    <h2 className="card-title" style={{ fontSize: 17 }}>
                      OPDI – Plateforme BI aéronautique | Prévisions et détections des anomalies
                    </h2>
                  </div>

                  <div className="card">
                    <div className="card-header">
                      <h3 className="card-title">Trafic quotidien et moyenne mobile sur 7 jours</h3>
                    </div>
                    {mlForecastData?.available ? (
                      <div style={{ width: "100%", height: 330 }}>
                        <ResponsiveContainer>
                          <LineChart data={mlForecastData.series || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                            <XAxis dataKey="date" tickFormatter={(value) => String(value).slice(5)} tick={{ fontSize: 11 }} />
                            <YAxis tickFormatter={formatNumber} tick={{ fontSize: 11 }} />
                            <Tooltip formatter={(value, name) => [formatNumber(value), name]} />
                            <Legend />
                            <Line
                              type="monotone"
                              dataKey="total_flights"
                              name="Trafic quotidien"
                              stroke="#7B1E2B"
                              strokeWidth={2.2}
                              dot={false}
                            />
                            <Line
                              type="monotone"
                              dataKey="rolling_7d_mean"
                              name="Moyenne mobile sur 7 jours"
                              stroke="#C05766"
                              strokeWidth={2}
                              dot={false}
                            />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    ) : (
                      <div className="notice-banner">
                        <AlertCircle size={18} color="#7B1E2B" />
                        <span>
                          {mlForecastData?.message || "Les données réelles de prévision de trafic ne sont pas disponibles."}
                        </span>
                      </div>
                    )}
                  </div>

                  {mlAnomaliesData?.available ? (
                    <div className="pbix-ml-grid">
                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Nb Anomalies</h3>
                        </div>
                        <div style={{ width: "100%", height: 330 }}>
                          <ResponsiveContainer>
                            <BarChart data={mlAnomaliesData.aggregations?.by_day || []}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                              <XAxis dataKey="date" tickFormatter={(value) => String(value).slice(5)} tick={{ fontSize: 11 }} />
                              <YAxis tickFormatter={formatNumber} tick={{ fontSize: 11 }} />
                              <Tooltip formatter={(value) => [formatNumber(value), "Anomalies"]} />
                              <Bar dataKey="anomalies" name="Nb Anomalies" fill="#922B3E" radius={[5, 5, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>

                      <div className="card">
                        <div className="card-header">
                          <h3 className="card-title">Détail des vols atypiques (Isolation Forest)</h3>
                        </div>
                        <div className="table-wrap" style={{ maxHeight: 330, overflowY: "auto" }}>
                          <table className="data-table">
                            <thead>
                              <tr>
                                <th>Vol</th>
                                <th>Départ</th>
                                <th>Arrivée</th>
                                <th>Durée observée (min)</th>
                                <th>Segments de niveau</th>
                                <th>Score d’anomalie</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(mlAnomaliesData.flights?.items || []).map((flight) => (
                                <tr key={`${flight.flight_id}-${flight.dof}`}>
                                  <td>{flight.flight_id ?? "—"}</td>
                                  <td>{flight.adep || "—"}</td>
                                  <td>{flight.ades || "—"}</td>
                                  <td>{formatNumber(flight.observed_duration_min)}</td>
                                  <td>{formatNumber(flight.level_segment_count)}</td>
                                  <td>
                                    {flight.anomaly_score !== null &&
                                    flight.anomaly_score !== undefined &&
                                    Number.isFinite(Number(flight.anomaly_score))
                                      ? Number(flight.anomaly_score).toFixed(4)
                                      : "—"}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                          {mlAnomaliesData.flights?.items?.length === 0 && (
                            <p style={{ color: "var(--color-text-muted)", margin: 12 }}>
                              Aucun vol atypique disponible.
                            </p>
                          )}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="notice-banner">
                      <AlertCircle size={18} color="#7B1E2B" />
                      <span>
                        {mlAnomaliesData?.message || "Les résultats réels de détection d’anomalies ne sont pas disponibles."}
                      </span>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
