import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Clock,
  Cpu,
  Info,
  Search,
  Timer,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, formatNumber } from "../api/client";

export default function MachineLearningPage() {
  const [subTab, setSubTab] = useState("perturbations");
  const [perturbData, setPerturbData] = useState(null);
  const [anomaliesData, setAnomaliesData] = useState(null);
  const [forecastData, setForecastData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Filters for anomaly table
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [airport, setAirport] = useState("");
  const [operator, setOperator] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 25;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    Promise.all([
      perturbData ? Promise.resolve(perturbData) : api.mlPerturbations(),
      api.mlAnomalies({ search, airport, operator, limit, offset }),
      forecastData ? Promise.resolve(forecastData) : api.mlForecast(),
    ])
      .then(([pertRes, anomRes, fcRes]) => {
        if (!cancelled) {
          setPerturbData(pertRes);
          setAnomaliesData(anomRes);
          setForecastData(fcRes);
        }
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
  }, [search, airport, operator, offset]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setOffset(0);
    setSearch(searchInput);
  };

  const pertInd = perturbData?.indicators || {};
  const stats = anomaliesData?.stats || {};
  const agg = anomaliesData?.aggregations || {};
  const summary = agg.summary_metrics || {};
  const flightsPage = anomaliesData?.flights || { total: 0, items: [] };
  const fcStats = forecastData?.stats || {};

  return (
    <div className="stack-20">
      {/* Real Perturbation KPIs Header (fact_flights) */}
      <div className="card">
        <div className="card-header" style={{ marginBottom: 14 }}>
          <div>
            <h2 className="card-title" style={{ fontSize: 17 }}>
              Anticipation des perturbations & Machine Learning
            </h2>
            <p className="card-subtitle">
              Indicateurs opérationnels calculés sur les {formatNumber(pertInd.total_flights)} vols de{" "}
              <code>fact_flights</code> et résultats réels des modèles Isolation Forest et Ridge Regression
            </p>
          </div>
          <span className="badge badge-accent">Données OPDI Septembre 2026</span>
        </div>

        <div className="grid-4">
          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Fragments courts</span>
              <div className="kpi-icon-box"><Activity size={18} /></div>
            </div>
            <div className="kpi-value">{formatNumber(pertInd.short_fragments)}</div>
            <div className="kpi-meta">
              {pertInd.pct_short_fragments ?? "—"} % des vols (<code>is_short_fragment</code>)
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Vols &gt; 24 heures</span>
              <div className="kpi-icon-box"><Clock size={18} /></div>
            </div>
            <div className="kpi-value">{formatNumber(pertInd.long_outliers_24h)}</div>
            <div className="kpi-meta">
              <code>is_long_outlier</code> (max : {formatNumber(pertInd.max_outlier_duration_min)} min)
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Taxi-out &gt; 30 minutes</span>
              <div className="kpi-icon-box"><Timer size={18} /></div>
            </div>
            <div className="kpi-value">{formatNumber(pertInd.taxi_out_over_30_min)}</div>
            <div className="kpi-meta">
              Congestion départ (max : {pertInd.max_taxi_out_min ?? "—"} min)
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-top">
              <span className="kpi-label">Taxi-in &gt; 20 minutes</span>
              <div className="kpi-icon-box"><AlertTriangle size={18} /></div>
            </div>
            <div className="kpi-value">{formatNumber(pertInd.taxi_in_over_20_min)}</div>
            <div className="kpi-meta">Roulage prolongé à l'arrivée</div>
          </div>
        </div>
      </div>

      {/* Sub-tabs */}
      <div className="tabs-bar">
        <button
          type="button"
          className={`tab-btn ${subTab === "perturbations" ? "active" : ""}`}
          onClick={() => setSubTab("perturbations")}
        >
          <Activity size={16} />
          <span>Indicateurs de perturbation</span>
        </button>
        <button
          type="button"
          className={`tab-btn ${subTab === "anomalies" ? "active" : ""}`}
          onClick={() => setSubTab("anomalies")}
        >
          <AlertTriangle size={16} />
          <span>Détection des anomalies (Isolation Forest)</span>
        </button>
        <button
          type="button"
          className={`tab-btn ${subTab === "forecast" ? "active" : ""}`}
          onClick={() => setSubTab("forecast")}
        >
          <TrendingUp size={16} />
          <span>Prévision du trafic (Ridge Regression)</span>
        </button>
      </div>

      {error && (
        <div className="notice-banner">
          <AlertTriangle size={18} color="#7B1E2B" />
          <span>{error}</span>
        </div>
      )}

      {loading && !perturbData ? (
        <div className="card">
          <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
            Chargement des indicateurs et résultats Machine Learning...
          </p>
        </div>
      ) : subTab === "perturbations" && perturbData ? (
        <div className="stack-20">
          <div className="notice-banner">
            <Info size={18} color="#7B1E2B" />
            <div>
              <strong>Signification des indicateurs :</strong> les <em>fragments courts</em> ({formatNumber(pertInd.short_fragments)}) et{" "}
              <em>vols &gt; 24 heures</em> ({formatNumber(pertInd.long_outliers_24h)}) mesurent les anomalies de trajectoire ADS-B
              filtrées avant modélisation, tandis que les roulages prolongés (<strong>{formatNumber(pertInd.taxi_out_over_30_min)}</strong>{" "}
              <code>taxi-out &gt; 30 min</code> et <strong>{formatNumber(pertInd.taxi_in_over_20_min)}</strong>{" "}
              <code>taxi-in &gt; 20 min</code>) reflètent directement des signaux de congestion au sol.
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Congestion au sol quotidienne (taxi-out &gt; 30 min & taxi-in &gt; 20 min)</h3>
              </div>
              <div style={{ width: "100%", height: 280 }}>
                <ResponsiveContainer>
                  <BarChart data={perturbData.by_day || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                    <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="taxi_out_over_30_min" name="Taxi-out > 30 min" fill="#7B1E2B" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="taxi_in_over_20_min" name="Taxi-in > 20 min" fill="#F29299" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Fragments courts et vols &gt; 24 h par jour</h3>
              </div>
              <div style={{ width: "100%", height: 280 }}>
                <ResponsiveContainer>
                  <LineChart data={perturbData.by_day || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                    <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => formatNumber(v)} />
                    <Legend />
                    <Line type="monotone" dataKey="short_fragments" name="Fragments courts" stroke="#7B1E2B" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="long_outliers_24h" name="Vols > 24 h" stroke="#747B87" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Aéroports les plus concernés par taxi-out &gt; 30 min</h3>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Aéroport</th>
                      <th>Pays</th>
                      <th>Vols &gt; 30 min</th>
                      <th>Moyenne (min)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(perturbData.top_taxi_out_airports || []).map((a) => (
                      <tr key={a.airport_code}>
                        <td><strong>{a.airport_code}</strong></td>
                        <td>{a.airport_name}</td>
                        <td>{a.country}</td>
                        <td><strong>{formatNumber(a.long_taxi_out_count)}</strong></td>
                        <td>{a.avg_long_taxi_out_min}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Top vols atypiques &gt; 24 heures (is_long_outlier)</h3>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Flight ID</th>
                      <th>Indicatif</th>
                      <th>ADEP → ADES</th>
                      <th>Durée (h)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(perturbData.top_long_flights || []).map((f) => (
                      <tr key={f.flight_id}>
                        <td><code>{f.flight_id}</code></td>
                        <td>{f.callsign}</td>
                        <td>{f.depart || "—"} → {f.arrivee || "—"}</td>
                        <td><strong>{f.observed_duration_hours} h</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      ) : subTab === "anomalies" ? (
        anomaliesData?.available ? (
          <div className="stack-20">
            <div className="grid-4">
              <div className="kpi-card">
                <div className="kpi-top">
                  <span className="kpi-label">Anomalies détectées</span>
                  <div className="kpi-icon-box"><AlertTriangle size={18} /></div>
                </div>
                <div className="kpi-value">{formatNumber(stats.anomalies_detected)}</div>
                <div className="kpi-meta">
                  {stats.anomaly_rate_pct}% sur {formatNumber(stats.total_flights_analyzed)} vols analysés
                </div>
              </div>

              <div className="kpi-card">
                <div className="kpi-top">
                  <span className="kpi-label">Taxi-out &gt; 30 min (ML)</span>
                  <div className="kpi-icon-box"><Clock size={18} /></div>
                </div>
                <div className="kpi-value">{formatNumber(summary.taxi_out_over_30m)}</div>
                <div className="kpi-meta">Moyenne anomalies : {summary.avg_taxi_out_min} min</div>
              </div>

              <div className="kpi-card">
                <div className="kpi-top">
                  <span className="kpi-label">Durée observée &gt; 6 h</span>
                  <div className="kpi-icon-box"><Activity size={18} /></div>
                </div>
                <div className="kpi-value">{formatNumber(summary.duration_over_6h)}</div>
                <div className="kpi-meta">Durée moy. anomalies : {summary.avg_observed_duration_min} min</div>
              </div>

              <div className="kpi-card">
                <div className="kpi-top">
                  <span className="kpi-label">Modèle Isolation Forest</span>
                  <div className="kpi-icon-box"><Cpu size={18} /></div>
                </div>
                <div className="kpi-value">{stats.n_estimators} arbres</div>
                <div className="kpi-meta">
                  Score min : {Number(stats.anomaly_score_min).toFixed(4)}
                </div>
              </div>
            </div>

            <div className="notice-banner">
              <Info size={18} color="#7B1E2B" />
              <div>
                <strong>Explication du modèle Isolation Forest :</strong> entraîné avec{" "}
                <code>n_estimators=200</code> et <code>contamination=0.05</code> sur 7 variables opérationnelles
                (taxi-out, taxi-in, durée airborne V2, durée observée, segments de niveau, occupation piste, distance).
                Plus le score est négatif, plus le profil du vol s'écarte du comportement nominal.
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Répartition par niveau de sévérité (score)</h3>
                    <p className="card-subtitle">Plus le score est négatif, plus le vol est atypique</p>
                  </div>
                </div>
                <div style={{ width: "100%", height: 270 }}>
                  <ResponsiveContainer>
                    <BarChart data={agg.score_histogram || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                      <XAxis dataKey="severity_band" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => [formatNumber(v), "Vols"]} />
                      <Bar dataKey="count" fill="#7B1E2B" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Anomalies détectées par jour (dof)</h3>
                    <p className="card-subtitle">Répartition temporelle sur la période disponible</p>
                  </div>
                </div>
                <div style={{ width: "100%", height: 270 }}>
                  <ResponsiveContainer>
                    <BarChart data={agg.by_day || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                      <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => [formatNumber(v), "Anomalies"]} />
                      <Bar dataKey="anomalies" fill="#922B3E" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">Top 10 aéroports de départ concernés</h3>
                </div>
                <div style={{ width: "100%", height: 280 }}>
                  <ResponsiveContainer>
                    <BarChart data={agg.by_airport || []} layout="vertical" margin={{ left: 12 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="airport_code" width={65} tick={{ fontSize: 12, fontWeight: 600 }} />
                      <Tooltip formatter={(v) => [formatNumber(v), "Anomalies"]} />
                      <Bar dataKey="anomalies" fill="#7B1E2B" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">Top 10 opérateurs parmi les anomalies</h3>
                </div>
                <div style={{ width: "100%", height: 280 }}>
                  <ResponsiveContainer>
                    <BarChart data={agg.by_operator || []} layout="vertical" margin={{ left: 12 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="operator_code" width={65} tick={{ fontSize: 12, fontWeight: 600 }} />
                      <Tooltip formatter={(v) => [formatNumber(v), "Anomalies"]} />
                      <Bar dataKey="anomalies" fill="#922B3E" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Liste des vols classés anomalies</h3>
                  <p className="card-subtitle">
                    Triés du score le plus critique au moins sévère ({formatNumber(flightsPage.total)} résultats)
                  </p>
                </div>
              </div>

              <form onSubmit={handleSearchSubmit} className="filter-bar">
                <div className="field-group" style={{ flex: 1, minWidth: 220 }}>
                  <label className="field-label">Recherche (ID vol, ADEP, ADES, opérateur, avion)</label>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input
                      type="text"
                      className="input"
                      style={{ flex: 1 }}
                      placeholder="Ex: EGLL, RYR, A400..."
                      value={searchInput}
                      onChange={(e) => setSearchInput(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary">
                      <Search size={15} />
                      <span>Filtrer</span>
                    </button>
                  </div>
                </div>

                <div className="field-group">
                  <label className="field-label">Aéroport</label>
                  <select
                    className="select"
                    value={airport}
                    onChange={(e) => {
                      setOffset(0);
                      setAirport(e.target.value);
                    }}
                  >
                    <option value="">Tous</option>
                    {(agg.filter_options?.airports || []).map((a) => (
                      <option key={a} value={a}>{a}</option>
                    ))}
                  </select>
                </div>

                <div className="field-group">
                  <label className="field-label">Opérateur</label>
                  <select
                    className="select"
                    value={operator}
                    onChange={(e) => {
                      setOffset(0);
                      setOperator(e.target.value);
                    }}
                  >
                    <option value="">Tous</option>
                    {(agg.filter_options?.operators || []).map((o) => (
                      <option key={o} value={o}>{o}</option>
                    ))}
                  </select>
                </div>

                {(search || airport || operator) && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => {
                      setSearch("");
                      setSearchInput("");
                      setAirport("");
                      setOperator("");
                      setOffset(0);
                    }}
                  >
                    Réinitialiser
                  </button>
                )}
              </form>

              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Flight ID</th>
                      <th>Date</th>
                      <th>Route (ADEP → ADES)</th>
                      <th>Opérateur</th>
                      <th>Type avion</th>
                      <th>Durée obs. (min)</th>
                      <th>Taxi-out (min)</th>
                      <th>Taxi-in (min)</th>
                      <th>Distance (NM)</th>
                      <th>Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {flightsPage.items.map((f) => (
                      <tr key={`${f.flight_id}-${f.dof}`}>
                        <td><code>{f.flight_id}</code></td>
                        <td>{f.dof}</td>
                        <td><strong>{f.adep || "—"}</strong> → <strong>{f.ades || "—"}</strong></td>
                        <td>{f.icao_operator || "—"}</td>
                        <td>{f.typecode || "—"}</td>
                        <td>{f.observed_duration_min}</td>
                        <td>{f.taxi_out_min}</td>
                        <td>{f.taxi_in_min}</td>
                        <td>{formatNumber(f.distance_nm)}</td>
                        <td><span className="badge badge-accent">{f.anomaly_score}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginTop: 16,
                }}
              >
                <span style={{ fontSize: 12.5, color: "var(--color-text-muted)" }}>
                  Affichage {flightsPage.total === 0 ? 0 : offset + 1} –{" "}
                  {Math.min(offset + limit, flightsPage.total)} sur {formatNumber(flightsPage.total)}
                </span>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-outline"
                    disabled={offset === 0}
                    onClick={() => setOffset((o) => Math.max(0, o - limit))}
                  >
                    <ChevronLeft size={15} />
                    <span>Précédent</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline"
                    disabled={offset + limit >= flightsPage.total}
                    onClick={() => setOffset((o) => o + limit)}
                  >
                    <span>Suivant</span>
                    <ChevronRight size={15} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="card">{anomaliesData?.message}</div>
        )
      ) : forecastData?.available ? (
        <div className="stack-20">
          <div className="grid-4">
            <div className="kpi-card">
              <span className="kpi-label">Modèle utilisé</span>
              <div className="kpi-value" style={{ fontSize: 20 }}>{fcStats.model}</div>
              <div className="kpi-meta">
                Split temporel : {fcStats.train_days} j entraînement / {fcStats.test_days} j test
              </div>
            </div>

            <div className="kpi-card">
              <span className="kpi-label">MAE (Erreur absolue moy.)</span>
              <div className="kpi-value">{formatNumber(fcStats.mae_flights)}</div>
              <div className="kpi-meta">vols / jour sur la fenêtre de test</div>
            </div>

            <div className="kpi-card">
              <span className="kpi-label">MAPE (Erreur relative)</span>
              <div className="kpi-value">{fcStats.mape_pct} %</div>
              <div className="kpi-meta">RMSE : {formatNumber(fcStats.rmse_flights)} vols</div>
            </div>

            <div className="kpi-card">
              <span className="kpi-label">Score R²</span>
              <div className="kpi-value">{fcStats.r2_score}</div>
              <div className="kpi-meta">Moyenne test : {formatNumber(fcStats.y_test_mean)} vols/j</div>
            </div>
          </div>

          <div className="notice-banner">
            <Info size={18} color="#7B1E2B" />
            <div>{forecastData.limitations_note}</div>
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Évolution du trafic réel vs prévisions Ridge</h3>
                <p className="card-subtitle">
                  Trafic quotidien observé, moyenne mobile 7 jours et prédictions réelles sur la fenêtre de test
                </p>
              </div>
            </div>
            <div style={{ width: "100%", height: 320 }}>
              <ResponsiveContainer>
                <LineChart data={forecastData.series || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                  <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v) => (v !== null && v !== undefined ? formatNumber(v) : "—")} />
                  <Legend />
                  <Line type="monotone" dataKey="total_flights" name="Trafic réel" stroke="#252A34" strokeWidth={2.2} dot={{ r: 2 }} />
                  <Line type="monotone" dataKey="rolling_7d_mean" name="Moyenne mobile 7j" stroke="#747B87" strokeWidth={1.8} strokeDasharray="4 4" dot={false} />
                  <Line type="monotone" dataKey="predicted_flights" name="Trafic prédit (test)" stroke="#7B1E2B" strokeWidth={3} dot={{ r: 5, fill: "#7B1E2B" }} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Comparaison réel vs prédit (fenêtre de test)</h3>
              </div>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={forecastData.test_comparison || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                    <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                    <YAxis domain={[40000, "auto"]} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => formatNumber(v)} />
                    <Legend />
                    <Bar dataKey="actual_flights" name="Trafic réel" fill="#252A34" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="predicted_flights" name="Trafic prédit" fill="#7B1E2B" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Saisonnalité hebdomadaire moyenne</h3>
              </div>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={forecastData.by_day_of_week || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                    <XAxis dataKey="day_name" tick={{ fontSize: 11 }} />
                    <YAxis domain={[40000, "auto"]} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => [formatNumber(v), "Vols moyens"]} />
                    <Bar dataKey="avg_flights" name="Moyenne vols" fill="#922B3E" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Détail des prédictions sur la période de test</h3>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Trafic réel</th>
                      <th>Trafic prédit</th>
                      <th>Écart (réel - prédit)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(forecastData.test_comparison || []).map((row) => (
                      <tr key={row.date}>
                        <td><strong>{row.date}</strong></td>
                        <td>{formatNumber(row.actual_flights)}</td>
                        <td>{formatNumber(row.predicted_flights)}</td>
                        <td>{row.error > 0 ? `+${formatNumber(row.error)}` : formatNumber(row.error)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Jours de plus forte activité observée</h3>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Période</th>
                      <th>Vols valides</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(forecastData.peak_days || []).map((d) => (
                      <tr key={d.date}>
                        <td><strong>{d.date}</strong></td>
                        <td>
                          <span className="badge badge-neutral">
                            {d.is_weekend === 1 ? "Week-end" : "Semaine"}
                          </span>
                        </td>
                        <td><strong>{formatNumber(d.total_flights)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="card">{forecastData?.message}</div>
      )}
    </div>
  );
}
