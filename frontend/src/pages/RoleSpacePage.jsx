import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Building2,
  Clock,
  Info,
  Plane,
  Route,
  ShieldCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, formatNumber } from "../api/client";

export default function RoleSpacePage({ mode, currentUser }) {
  // mode: "airport" | "airline"
  const isAdmin = currentUser?.role === "admin";
  const [scopes, setScopes] = useState({ airports: [], operators: [] });
  const [selectedCode, setSelectedCode] = useState(
    mode === "airport"
      ? currentUser?.airport_code || "EGLL"
      : currentUser?.operator_code || "RYR"
  );
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setSelectedCode(
      mode === "airport"
        ? currentUser?.airport_code || "EGLL"
        : currentUser?.operator_code || "RYR"
    );
  }, [mode, currentUser?.airport_code, currentUser?.operator_code]);

  useEffect(() => {
    if (isAdmin) {
      api.adminScopes().then(setScopes).catch(() => {});
    }
  }, [isAdmin]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");

    const loader =
      mode === "airport"
        ? api.spaceAirport(isAdmin ? selectedCode : undefined)
        : api.spaceAirline(isAdmin ? selectedCode : undefined);

    loader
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
  }, [mode, selectedCode, isAdmin]);

  if (loading) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
          Chargement de l'espace dédié...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="notice-banner">
        <AlertTriangle size={18} color="#7B1E2B" />
        <span>{error}</span>
      </div>
    );
  }

  if (!data) return null;

  if (mode === "airport") {
    const ap = data.airport || {};
    const kp = data.kpis || {};
    return (
      <div className="stack-20">
        <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div className="kpi-icon-box"><Building2 size={20} /></div>
            <div>
              <h2 className="card-title" style={{ fontSize: 18 }}>
                {ap.airport_code} — {ap.airport_name}
              </h2>
              <p className="card-subtitle">
                Pays : {ap.country} • Type : {ap.airport_type}
              </p>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span className="badge badge-success">
              <ShieldCheck size={13} />
              <span>Données isolées : {ap.airport_code}</span>
            </span>
            {isAdmin && scopes.airports?.length > 0 && (
              <select
                className="select"
                value={selectedCode}
                onChange={(e) => setSelectedCode(e.target.value)}
              >
                {scopes.airports.map((a) => (
                  <option key={a.code} value={a.code}>{a.label}</option>
                ))}
              </select>
            )}
          </div>
        </div>

        <div className="grid-4">
          <div className="kpi-card">
            <span className="kpi-label">Mouvements totaux</span>
            <div className="kpi-value">{formatNumber(kp.total_movements)}</div>
            <div className="kpi-meta">
              {formatNumber(kp.total_departures)} départs / {formatNumber(kp.total_arrivals)} arrivées
            </div>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Taxi-out moyen</span>
            <div className="kpi-value">{kp.avg_taxi_out_min ?? "—"} min</div>
            <div className="kpi-meta">Roulage au départ</div>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Taxi-in moyen</span>
            <div className="kpi-value">{kp.avg_taxi_in_min ?? "—"} min</div>
            <div className="kpi-meta">Occupation piste : {kp.avg_runway_occupancy_s ?? "—"} s</div>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Anomalies détectées</span>
            <div className="kpi-value">{formatNumber(kp.anomalies_detected)}</div>
            <div className="kpi-meta">Vols liés à {ap.airport_code}</div>
          </div>
        </div>

        <div className="notice-banner">
          <Info size={18} color="#7B1E2B" />
          <div>{data.limitations_note}</div>
        </div>

        <div className="grid-2">
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Mouvements quotidiens ({ap.airport_code})</h3>
            </div>
            <div style={{ width: "100%", height: 280 }}>
              <ResponsiveContainer>
                <LineChart data={data.daily_movements || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                  <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v) => formatNumber(v)} />
                  <Line type="monotone" dataKey="departures_count" name="Départs" stroke="#7B1E2B" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="arrivals_count" name="Arrivées" stroke="#747B87" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Événements enregistrés sur l'aéroport</h3>
            </div>
            <div className="table-wrap" style={{ maxHeight: 280, overflowY: "auto" }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Type d'événement</th>
                    <th>Occurrences</th>
                    <th>Vols distincts</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.events_on_airport || []).map((ev) => (
                    <tr key={ev.event_type}>
                      <td><strong>{ev.event_type}</strong></td>
                      <td>{formatNumber(ev.event_count)}</td>
                      <td>{formatNumber(ev.distinct_flights)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Anomalies ML liées à {ap.airport_code} ({formatNumber(data.anomalies?.total)})</h3>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Flight ID</th>
                  <th>Date</th>
                  <th>ADEP → ADES</th>
                  <th>Opérateur</th>
                  <th>Avion</th>
                  <th>Durée (min)</th>
                  <th>Taxi-out (min)</th>
                  <th>Score</th>
                </tr>
              </thead>
              <tbody>
                {(data.anomalies?.items || []).map((a) => (
                  <tr key={`${a.flight_id}-${a.dof}`}>
                    <td><code>{a.flight_id}</code></td>
                    <td>{a.dof}</td>
                    <td><strong>{a.adep || "—"}</strong> → <strong>{a.ades || "—"}</strong></td>
                    <td>{a.icao_operator || "—"}</td>
                    <td>{a.typecode || "—"}</td>
                    <td>{a.observed_duration_min}</td>
                    <td>{a.taxi_out_min}</td>
                    <td><span className="badge badge-accent">{a.anomaly_score}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  // mode === "airline"
  const kp = data.kpis || {};
  return (
    <div className="stack-20">
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div className="kpi-icon-box"><Plane size={20} /></div>
          <div>
            <h2 className="card-title" style={{ fontSize: 18 }}>
              Espace Compagnie — Opérateur {data.operator_code}
            </h2>
            <p className="card-subtitle">
              Performances opérationnelles et anomalies isolées sur le code OACI {data.operator_code}
            </p>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <span className="badge badge-success">
            <ShieldCheck size={13} />
            <span>Données isolées : {data.operator_code}</span>
          </span>
          {isAdmin && scopes.operators?.length > 0 && (
            <select
              className="select"
              value={selectedCode}
              onChange={(e) => setSelectedCode(e.target.value)}
            >
              {scopes.operators.map((o) => (
                <option key={o.code} value={o.code}>{o.label}</option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="grid-4">
        <div className="kpi-card">
          <span className="kpi-label">Vols totaux</span>
          <div className="kpi-value">{formatNumber(kp.total_flights)}</div>
          <div className="kpi-meta">{formatNumber(kp.valid_flights)} vols valides</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Appareils distincts</span>
          <div className="kpi-value">{formatNumber(kp.distinct_aircraft)}</div>
          <div className="kpi-meta">Flotte identifiée</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Durée / Roulage moy.</span>
          <div className="kpi-value">{kp.avg_duration_min ?? "—"} min</div>
          <div className="kpi-meta">Taxi-out : {kp.avg_taxi_out_min ?? "—"} min</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Anomalies détectées</span>
          <div className="kpi-value">{formatNumber(kp.anomalies_detected)}</div>
          <div className="kpi-meta">Vols anormaux de {data.operator_code}</div>
        </div>
      </div>

      <div className="notice-banner">
        <Info size={18} color="#7B1E2B" />
        <div>{data.limitations_note}</div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Trafic quotidien ({data.operator_code})</h3>
          </div>
          <div style={{ width: "100%", height: 280 }}>
            <ResponsiveContainer>
              <LineChart data={data.daily_traffic || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => formatNumber(v)} />
                <Line type="monotone" dataKey="total_flights" name="Vols totaux" stroke="#7B1E2B" strokeWidth={2.2} dot={false} />
                <Line type="monotone" dataKey="valid_flights" name="Vols valides" stroke="#747B87" strokeWidth={1.8} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Répartition par type d'aéronef</h3>
          </div>
          <div style={{ width: "100%", height: 280 }}>
            <ResponsiveContainer>
              <BarChart data={(data.fleet_types || []).slice(0, 10)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E9ECEF" />
                <XAxis dataKey="typecode" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => [formatNumber(v), "Vols"]} />
                <Bar dataKey="flights" fill="#922B3E" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Principales routes O-D ({data.operator_code})</h3>
            <Route size={18} color="#7B1E2B" />
          </div>
          <div className="table-wrap" style={{ maxHeight: 300, overflowY: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Départ</th>
                  <th>Arrivée</th>
                  <th>Vols</th>
                  <th>Durée moy (min)</th>
                  <th>Distance moy (NM)</th>
                </tr>
              </thead>
              <tbody>
                {(data.top_routes || []).map((r) => (
                  <tr key={`${r.departure_airport}-${r.arrival_airport}`}>
                    <td><strong>{r.departure_airport}</strong></td>
                    <td><strong>{r.arrival_airport}</strong></td>
                    <td>{formatNumber(r.flights)}</td>
                    <td>{r.avg_airborne_v2_min ?? "—"}</td>
                    <td>{formatNumber(r.avg_distance_nm)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Anomalies ML ({formatNumber(data.anomalies?.total)})</h3>
            <Clock size={18} color="#7B1E2B" />
          </div>
          <div className="table-wrap" style={{ maxHeight: 300, overflowY: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Flight ID</th>
                  <th>Date</th>
                  <th>Route</th>
                  <th>Durée (min)</th>
                  <th>Taxi-out</th>
                  <th>Score</th>
                </tr>
              </thead>
              <tbody>
                {(data.anomalies?.items || []).map((a) => (
                  <tr key={`${a.flight_id}-${a.dof}`}>
                    <td><code>{a.flight_id}</code></td>
                    <td>{a.dof}</td>
                    <td>{a.adep || "—"} → {a.ades || "—"}</td>
                    <td>{a.observed_duration_min}</td>
                    <td>{a.taxi_out_min}</td>
                    <td><span className="badge badge-accent">{a.anomaly_score}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
