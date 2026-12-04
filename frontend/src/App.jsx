import React, { useEffect, useState } from "react";
import { Lock } from "lucide-react";
import {
  api,
  getAuthToken,
  setAuthToken,
  setUnauthorizedHandler,
} from "./api/client";
import Layout, { getAllowedPageIds } from "./components/Layout";
import AboutPage from "./pages/AboutPage";
import AdminPage from "./pages/AdminPage";
import AssistantPage from "./pages/AssistantPage";
import BiAnalysisPage from "./pages/BiAnalysisPage";
import HomePage from "./pages/HomePage";
import LoginPage from "./pages/LoginPage";
import MachineLearningPage from "./pages/MachineLearningPage";
import RoleSpacePage from "./pages/RoleSpacePage";

export default function App() {
  const [activePage, setActivePage] = useState("accueil");
  const [health, setHealth] = useState(null);
  const [currentUser, setCurrentUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setAuthToken("");
      setCurrentUser(null);
      setActivePage("connexion");
    });

    api.health().then(setHealth).catch(() => setHealth({ duckdb_exists: false }));

    if (getAuthToken()) {
      api
        .me()
        .then((res) => {
          setCurrentUser(res?.authenticated ? res.user : null);
          if (!res?.authenticated) setAuthToken("");
        })
        .catch(() => {
          setAuthToken("");
          setCurrentUser(null);
        })
        .finally(() => setAuthReady(true));
    } else {
      setAuthReady(true);
    }
  }, []);

  const handleAuthenticated = (authPayload) => {
    setAuthToken(authPayload.access_token);
    setCurrentUser(authPayload.user);
    const role = authPayload.user?.role;
    if (role === "responsable_aeroport") {
      setActivePage("espace-aeroport");
    } else if (role === "responsable_compagnie") {
      setActivePage("espace-compagnie");
    } else {
      setActivePage("accueil");
    }
  };

  const handleLogout = () => {
    setAuthToken("");
    setCurrentUser(null);
    setActivePage("accueil");
  };

  const allowedPages = getAllowedPageIds(currentUser);
  const isAllowed = allowedPages.includes(activePage);

  const renderPage = () => {
    if (!authReady) {
      return (
        <div className="card">
          <p style={{ margin: 0, color: "var(--color-text-muted)" }}>
            Vérification de session...
          </p>
        </div>
      );
    }

    if (!isAllowed) {
      return (
        <div className="card" style={{ maxWidth: 620, margin: "20px auto" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
            <Lock size={20} color="#7B1E2B" />
            <h2 className="card-title">Accès réservé</h2>
          </div>
          <p style={{ color: "var(--color-text-muted)", fontSize: 14 }}>
            Votre session actuelle ne dispose pas des droits requis pour consulter cet espace.
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            {!currentUser && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setActivePage("connexion")}
              >
                Se connecter
              </button>
            )}
            <button
              type="button"
              className="btn btn-outline"
              onClick={() => setActivePage("accueil")}
            >
              Retour à l'accueil
            </button>
          </div>
        </div>
      );
    }

    switch (activePage) {
      case "accueil":
        return <HomePage onNavigate={setActivePage} currentUser={currentUser} />;
      case "analyse-bi":
        return <BiAnalysisPage onNavigate={setActivePage} currentUser={currentUser} />;
      case "anticipation-perturbations":
        return <MachineLearningPage />;
      case "espace-aeroport":
        return <RoleSpacePage mode="airport" currentUser={currentUser} />;
      case "espace-compagnie":
        return <RoleSpacePage mode="airline" currentUser={currentUser} />;
      case "assistant-ia":
        return <AssistantPage />;
      case "admin":
        return <AdminPage currentUser={currentUser} />;
      case "a-propos":
        return <AboutPage />;
      case "connexion":
        return <LoginPage onAuthenticated={handleAuthenticated} />;
      default:
        return <HomePage onNavigate={setActivePage} currentUser={currentUser} />;
    }
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      health={health}
      currentUser={currentUser}
      onLogout={handleLogout}
    >
      {renderPage()}
    </Layout>
  );
}
