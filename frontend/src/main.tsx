import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {/* BrowserRouter keeps page and filters in the URL, so refresh and back work. */}
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
