import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
import "./index.css";
import { startTelegram } from "./lib/telegram";

startTelegram();
createRoot(document.getElementById("root") as HTMLElement).render(<StrictMode><App /></StrictMode>);
