import React, { useEffect, useState } from "react";
import { Cpu, Database, Layers, Server, ShieldCheck } from "lucide-react";
import { api } from "../api/client";

export default function AboutPage() {
  const [about, setAbout] = useState(null);

  useEffect(() => {
    api.about().then(setAbout).catch(() => {});
  }, []);

  if (!about) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
          Chargement des informations du projet...
        </p>
      </div>
    );
  }

  return (
    <div className="stack-20">
      <div className="card">
        <span className="badge badge-accent" style={{ marginBottom: 10 }}>
          À propos du projet
        </span>
        <h2 style={{ margin: "0 0 10px", fontSize: 22 }}>{about.platform_name}</h2>
        <p style={{ margin: 0, color: "var(--color-text-muted)", fontSize: 14.5 }}>
          {about.title}
        </p>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Sources de données</h3>
            <Database size={18} color="#7B1E2B" />
          </div>
          <div className="stack-20">
            {about.data_sources.map((ds) => (
              <div
                key={ds.name}
                style={{
                  padding: 14,
                  borderRadius: 8,
                  background: "var(--color-bg)",
                  border: "1px solid var(--color-gray-light)",
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 14 }}>{ds.name}</div>
                <div style={{ fontSize: 13, color: "var(--color-text-muted)", marginTop: 4 }}>
                  {ds.description}
                </div>
                <div style={{ fontSize: 12, color: "var(--color-burgundy)", fontWeight: 600, marginTop: 6 }}>
                  Périmètre : {ds.sample_period}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Architecture générale de la solution</h3>
            <Layers size={18} color="#7B1E2B" />
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {about.architecture_layers.map((layer) => (
              <div
                key={layer.step}
                style={{
                  padding: "10px 14px",
                  borderRadius: 8,
                  border: "1px solid var(--color-gray-light)",
                  borderLeft: "3px solid var(--color-burgundy)",
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13.5 }}>{layer.step}</div>
                <div style={{ fontSize: 12.5, color: "var(--color-text-muted)", marginTop: 2 }}>
                  {layer.detail}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Technologies & fonctionnalités principales</h3>
          <Server size={18} color="#7B1E2B" />
        </div>
        <div className="grid-3">
          {about.technologies.map((tech) => (
            <div
              key={tech.name}
              style={{
                padding: 14,
                borderRadius: 8,
                background: "var(--color-bg)",
                border: "1px solid var(--color-gray-light)",
              }}
            >
              <div style={{ fontWeight: 700, fontSize: 14, color: "var(--color-burgundy)" }}>
                {tech.name}
              </div>
              <div style={{ fontSize: 12.5, color: "var(--color-text-muted)", marginTop: 4 }}>
                {tech.role}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="notice-banner">
        <ShieldCheck size={20} color="#7B1E2B" />
        <div>
          <strong>Gouvernance & sécurité des données :</strong> toutes les requêtes analytiques
          s'exécutent en lecture seule sur le Data Warehouse DuckDB via des endpoints FastAPI
          paramétrés. Aucune exécution SQL libre n'est autorisée depuis l'interface ou l'assistant IA.
        </div>
      </div>
    </div>
  );
}
