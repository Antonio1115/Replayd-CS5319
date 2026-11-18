import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "@/App.jsx";
import { AuthProvider } from "@/auth.jsx";
import { PlayerProvider } from "@/player.jsx";
import { applyTheme } from "@/theme.js";
import "@/index.css";

applyTheme(); // before the first render, so dark mode doesn't flash light

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <PlayerProvider>
          <App />
        </PlayerProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
